"""Rate games with empty seats too, guessing who sat in them (kqtrueskill/partial.py), and see whether
that predicts games better. Writes results/partial_logins.{md,json}.

The stream (stream.py) runs with every HiveMind game outside it that has `--min-logins` to 9 seats
logged in, in time order, through MixtureWengLin at the production settings, in these variants:

  production          the partial games are predicted (known players only, empty seats an untrained
                      anonymous rating at 0) but never learned from: what the published ratings do
  anonymous seats     learned from, every empty seat a per-cabinet anonymous rating (one per role)
  presence guess      learned from, every empty seat a mixture over who was at the cabinet (SeatGuesser):
                      the prediction looks only at the session's earlier games, the update at all of them

Each variant's settings (guesser and alpha, the candidates' update share, and the anonymous prior) are
chosen by log loss over all games of the tuning year, then scored on everything after it, separately on
the stream's logged-in games, its inferred tournament games, and the partial games; paired differences
against production come with 95% intervals from a bootstrap over cabinet-day sessions. Hidden-seat
checks of the guesser (hide a logged-in seat and guess it) are reported too.

    KQ_DATA_ROOT=.. KQ_HM=slim python scripts/partial_logins.py
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.grids import PRODUCTION  # noqa: E402
from kqtrueskill.harness import block_bootstrap_diff, log_loss  # noqa: E402
from kqtrueskill.data import slim_manifest, slim_mode  # noqa: E402
from kqtrueskill.partial import (BatchSetWengLin, MixtureWengLin, Presence, SeatGuesser, _logins, cabinet_scenes,  # noqa: E402
                                 from_game, from_partial, hidden_seat_eval, load_partial_games, run_batched,
                                 run_mix)
from kqtrueskill.sets import fill_from_sets, fill_p, infer_sets, play_sessions  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TUNE = (pd.Timestamp("2023-01-01", tz="UTC"), pd.Timestamp("2024-01-01", tz="UTC"))

# guesser settings tried (prediction: one-sided; update: the same, two-sided)
GUESSERS = {
    "session + regulars": dict(w_cab=0.01, session_tau_min=20, w_other=0.5),
    "session + regulars, more else": dict(w_cab=0.01, session_tau_min=20, w_other=2.0),
}
# the guesser's candidates' share of the update (fills and the anonymous ratings take theirs in full). 0: the
# guess only sets the empty seat's strength (mean and spread), so the logged-in players' updates are fair,
# and nobody guessed is rated from the game
ALPHAS = [0.0, 1.0]
# variant -> (guesser labels to try, set fills, one unknown player per seat and set, occupancy: bots and
# nobody from the events); production is separate
VARIANTS = {
    "anonymous seats": ([None], False, False, False),
    "+ set fills": ([None], True, False, False),
    "+ set fills, set unknowns": ([None], True, True, False),
    "presence guess": (list(GUESSERS), False, False, False),
    "presence guess, set fills, set unknowns": (list(GUESSERS), True, True, False),
    "anonymous seats, occupancy": ([None], False, False, True),
    "+ set fills, occupancy": ([None], True, False, True),
    "presence guess, set fills, set unknowns, occupancy": (list(GUESSERS), True, True, True),
}

# batched per set (BatchSetWengLin, step 3 of docs/partial_logins_plan.md): variant -> (set fills, occupancy),
# always with set unknowns and no guesser; the unknown players' spread around the cabinet's mean is tuned
BATCHED = {
    "+ set fills, set unknowns, batched": (True, False),
    "+ set fills, set unknowns, batched, occupancy": (True, True),
}
POP_SIGMAS = [0.25, 0.5, 1.0]

_G: dict = {}
_FORK = multiprocessing.get_context("fork")  # workers read _G (Python 3.14's default start method is forkserver)


def _build(key) -> tuple:
    label, fills, set_anon, occ = key
    pred = upd = None
    if label:
        kw = GUESSERS[label]
        pred, upd = SeatGuesser(_G["pres"], two_sided=False, **kw), SeatGuesser(_G["pres"], two_sided=True, **kw)
    return key, [from_partial(g, pred, upd, fills=fills, set_anon=set_anon, occupancy=occ) for g in _G["partial"]]


def _run(job) -> np.ndarray:
    stream_key, params, learn_partial = job
    games = _G["streams"][stream_key]
    if "pop_sigma" in params:
        return run_batched(BatchSetWengLin(**{**PRODUCTION, **params}), games)
    learn = None if learn_partial else np.array([g.source != "partial" for g in games])
    return run_mix(MixtureWengLin(**{**PRODUCTION, **params}), games, learn)


def set_checks(stream) -> dict:
    """How well sets are inferred and filled, on tournament games with their match ids hidden: set starts
    against match changes, and filled seats against the inferred tournament lineups (by fill kind)."""
    g, ug = _logins()
    g = g.drop_duplicates("id").assign(start_time=lambda d: d.t,
                                       end_time=lambda d: pd.to_datetime(d.end_time, utc=True, format="mixed"))
    seats = {gid: dict(zip(d.position_id, d.user_id)) for gid, d in ug.groupby("game_id")}
    order = g.sort_values(["t", "id"]).id.tolist()
    # every game of a cabinet, so its sequence is complete: all of them in full mode, after the snapshot in fast mode
    api = g[g.id > slim_manifest()["last_game_id"]] if slim_mode() else g
    tg = api[api.tournament_match_id.notna()].sort_values(["cabinet_name", "t", "id"])
    truth, cab = dict(zip(tg.id, tg.tournament_match_id)), dict(zip(tg.id, tg.cabinet_name))
    out = {"boundaries": {}, "boundary_games": int(len(tg))}
    sess = play_sessions()
    for gap in (1.5, 2.0, 3.0, 5.0, "2.0 + sign-ins", "3.0 + sign-ins"):
        g_min = float(str(gap).split()[0])
        pred = infer_sets(api, seats, max_gap_min=g_min, use_tournament=False,
                          sessions=sess if isinstance(gap, str) else None)
        ids = tg.id.tolist()
        pairs = [(a, b) for a, b in zip(ids, ids[1:]) if cab[a] == cab[b]]
        tp = sum(truth[a] != truth[b] and pred[a] != pred[b] for a, b in pairs)
        fp = sum(truth[a] == truth[b] and pred[a] != pred[b] for a, b in pairs)
        fn = sum(truth[a] != truth[b] and pred[a] == pred[b] for a, b in pairs)
        out["boundaries"][gap] = {"precision": tp / max(tp + fp, 1), "recall": tp / max(tp + fn, 1)}
    lineup = {x.id: {**{u: "blue" for u, _ in x.blue.members()}, **{u: "gold" for u, _ in x.gold.members()}}
              for x in stream if x.source == "tournament"}
    fills = fill_from_sets(infer_sets(g, seats, use_tournament=False), seats, order)
    acc: dict = {}
    for gid, f in fills.items():
        if gid in lineup:
            for p, (u, kind, d, _) in f.items():
                k = f"{kind}, {min(d, 3)}{'+' if d >= 3 else ''} away"
                n, ok = acc.get(k, (0, 0))
                acc[k] = (n + 1, ok + (lineup[gid].get(u) == ("gold" if p % 2 else "blue")))
    out["fill_check"] = {k: {"seats": n, "right": ok / n, "fill_p": fill_p(k.split(",")[0], int(k.split(", ")[1][0]))}
                         for k, (n, ok) in sorted(acc.items())}
    prod_fills = fill_from_sets(infer_sets(g, seats), seats, order)
    out["filled_seats"] = sum(len(f) for f in prod_fills.values())
    out["filled_games"] = len(prod_fills)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-logins", type=int, default=5)
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--hidden-games", type=int, default=0,
                    help="games sampled for the hidden-seat check of the guesser's identities (0: skip)")
    ap.add_argument("--count-bots", action="store_true",
                    help="seats the events show were a bot or nobody count toward --min-logins")
    ap.add_argument("--tag", default="", help="write results/partial_logins_<tag>.{md,json} (side runs)")
    args = ap.parse_args()
    t0 = time.time()

    stream, _ = load_stream(partial=False)  # the partial games are what these variants add
    partial = load_partial_games(stream, args.min_logins, count_bots=args.count_bots)
    pres = Presence.build(stream, cabinet_scenes())
    _G.update(pres=pres, partial=partial)
    print(f"{len(stream)} stream games, {len(partial)} partial games ({time.time() - t0:.0f}s)", file=sys.stderr)
    checks = set_checks(stream)
    print(f"set checks done ({time.time() - t0:.0f}s)", file=sys.stderr)

    hidden = {}
    if args.hidden_games:
        for label, kw in GUESSERS.items():
            for sided in (False, True):
                g = SeatGuesser(pres, two_sided=sided, **kw)
                hidden[f"{label}, {'two' if sided else 'one'}-sided"] = {
                    "seat": hidden_seat_eval(partial, g, args.hidden_games),
                    "night": hidden_seat_eval(partial, g, args.hidden_games, night=True)}
        print(f"hidden-seat checks done ({time.time() - t0:.0f}s)", file=sys.stderr)

    base = [from_game(g) for g in stream]
    order = lambda gs: sorted(gs, key=lambda g: (g.start, g.id))  # noqa: E731
    keys = sorted({(lab, f, sa, oc) for labs, f, sa, oc in VARIANTS.values() for lab in labs}
                  | {(None, f, True, oc) for f, oc in BATCHED.values()}, key=str)
    streams = {}
    with ProcessPoolExecutor(min(args.workers, len(keys)), mp_context=_FORK) as ex:
        for key, mixed in ex.map(_build, keys):
            streams[key] = order(base + mixed)
    _G["streams"] = streams
    print(f"guessed ({time.time() - t0:.0f}s)", file=sys.stderr)

    # (variant, guesser, params, stream key, learn from partial games)
    plain = (None, False, False, False)
    jobs = [("production", None, {}, plain, False)]
    for variant, (labs, f, sa, oc) in VARIANTS.items():
        for lab in labs:
            for a in (ALPHAS if lab else [1.0]):
                jobs.append((variant, lab, {"alpha": a} if lab else {}, (lab, f, sa, oc), True))
    for variant, (f, oc) in BATCHED.items():
        for ps in POP_SIGMAS:
            jobs.append((variant, None, {"pop_sigma": ps}, (None, f, True, oc), True))
    with ProcessPoolExecutor(args.workers, mp_context=_FORK) as ex:
        preds = list(ex.map(_run, [(k, p, lp) for _, _, p, k, lp in jobs]))
    print(f"rated ({time.time() - t0:.0f}s)", file=sys.stderr)

    ref = streams[plain]  # every stream has the same games in the same order
    assert all([g.id for g in s] == [g.id for g in ref] for s in streams.values())
    y = np.array([g.blue_won for g in ref], float)
    t = pd.DatetimeIndex([g.start for g in ref])
    src = np.array([g.source for g in ref])
    sess = np.array([g.session for g in ref])
    pg = {g.id: g for g in partial}
    nlog = np.array([pg[g.id].n_logins if g.id in pg else 10 for g in ref])
    nfill = np.array([len(pg[g.id].fills) if g.id in pg else 0 for g in ref])
    era = src != "legacy"
    tune = era & (t >= TUNE[0]) & (t < TUNE[1])
    test = era & (t >= TUNE[1])
    losses = [log_loss(p, y) for p in preds]

    chosen = {}
    for k, (variant, *_rest) in enumerate(jobs):
        score = losses[k][tune].mean()
        if variant not in chosen or score < chosen[variant][1]:
            chosen[variant] = (k, score)
    part = test & (src == "partial")
    sets = {"logged-in (stream)": test & (src == "hm"), "tournament (stream)": test & (src == "tournament"),
            "stream, all": test & (src != "partial"), "partial games": part,
            "partial, some seats set-filled": part & (nfill > 0), "partial, no set fills": part & (nfill == 0),
            f"partial, under {args.min_logins} logins (in by fills or bots)": part & (nlog < args.min_logins)}
    for n in range(args.min_logins, 10):
        sets[f"partial, {n} logins"] = part & (nlog == n)
    k0, ka = chosen["production"][0], chosen["anonymous seats"][0]
    nocc = np.array([len(pg[g.id].occupancy) if g.id in pg else 0 for g in ref])
    sets["partial, a bot or nobody seat"] = part & (nocc > 0)
    sets["partial, people only"] = part & (nocc == 0)
    out = {"min_logins": args.min_logins, "count_bots": args.count_bots, "fast_mode": slim_mode(),
           "partial_with_occupancy": sum(bool(g.occupancy) for g in partial), "stream_games": len(stream), "partial_games": len(partial),
           "partial_with_fills": sum(bool(g.fills) for g in partial),
           "partial_under_min": sum(g.n_logins < args.min_logins for g in partial),
           "tune": [str(TUNE[0].date()), str(TUNE[1].date())], "set_checks": checks, "hidden_seat": hidden,
           "variants": {}}
    for variant, (k, _) in chosen.items():
        _, lab, params, _, _ = jobs[k]
        v = {"guesser": lab, "params": params, "sets": {}}
        for name, m in sets.items():
            if not m.any():
                continue
            x = {"games": int(m.sum()), "ll": float(losses[k][m].mean())}
            if k != k0:
                x["vs_production"] = block_bootstrap_diff(losses[k][m], losses[k0][m], sess[m])
            if k not in (k0, ka):
                x["vs_anonymous"] = block_bootstrap_diff(losses[k][m], losses[ka][m], sess[m])
            v["sets"][name] = x
        out["variants"][variant] = v
    out["all_configs"] = [{"variant": jobs[k][0], "guesser": jobs[k][1], "params": jobs[k][2],
                           "tune_ll": float(losses[k][tune].mean()),
                           "test_ll": {name: float(losses[k][m].mean()) for name, m in sets.items() if m.any()}}
                          for k in range(len(jobs))]
    stem = ROOT / f"results/partial_logins{'_' + args.tag if args.tag else ''}"
    stem.with_suffix(".json").write_text(json.dumps(out, indent=1) + "\n")
    stem.with_suffix(".md").write_text(report(out))
    print(report(out))
    print(f"done ({time.time() - t0:.0f}s)", file=sys.stderr)


def report(out: dict) -> str:
    f = lambda d: f"{d[0]:+.4f} [{d[1]:+.4f}, {d[2]:+.4f}]"  # noqa: E731
    sc = out["set_checks"]
    L = ["# Games with empty seats: estimating the missing players", "",
         "The aim is not to recover who sat in an empty seat but to estimate how strong they were (a mean and a "
         "spread), so that the logged-in players in the game get a fair update. The measure that matters is "
         "therefore the first column: log loss on the stream's fully known games, which are predicted from the "
         "logged-in players' ratings. The partial games' own log loss is a second check.", "",
         f"Generated by `scripts/partial_logins.py` (code in `kqtrueskill/partial.py`, `kqtrueskill/sets.py`). "
         f"{out['stream_games']:,} stream games plus {out['partial_games']:,} HiveMind games outside it with at "
         f"least {out['min_logins']} seats known, counting seats filled from the set's logins at their probability "
         f"({out['partial_with_fills']:,} have set-filled seats; {out['partial_under_min']:,} are in only thanks to "
         "them" + (", or to seats the events show were a bot or nobody" if out.get("count_bots") else "") + "). "
         f"{out.get('partial_with_occupancy', 0):,} have an empty seat that the game's events show was a bot or "
         "nobody for at least one life (`scripts/seat_occupancy.py`; the events stop with the export, 2026-01-15). "
         "In fast mode the pre-2026 casual games are those with 8+ logins (the slim snapshot); 2026 has every "
         "game. Production Weng-Lin settings; each variant's own settings chosen on "
         f"{out['tune'][0]} to {out['tune'][1]}, scored after. Log loss in bits; differences are variant minus "
         "production (or minus anonymous seats), 95% CI over cabinet-day sessions; negative is better.", "",
         "Variants: *production* predicts the partial games but doesn't learn from them. *Anonymous seats* learns "
         "from them, each empty seat a per-cabinet unknown-player rating. *+ set fills*: an empty seat is "
         "probably the player logged in to it elsewhere in the set. *Set unknowns*: the unknown player in a seat "
         "is one rating for the whole set, starting from the cabinet's. *Presence guess*: the rest of an empty "
         "seat is a mixture over who was at the cabinet that night and its regulars (SeatGuesser). *Occupancy*: an "
         "empty seat that the events show was a bot (newer cabinets fill unjoined drone seats with one) or nobody "
         "takes that share of its lives as one global bot or nobody rating, learned like the unknown players. "
         "*Batched*: a set's games learn together when it ends; each unknown seat gets one strength for the set, "
         "fitted jointly with the set's results, before the logged-in players are updated (BatchSetWengLin).", ""]
    variants = out["variants"]
    main_sets = ["stream, all", "tournament (stream)", "logged-in (stream)", "partial games"]
    L += ["| Variant | " + " | ".join(f"{s} (n={variants['production']['sets'][s]['games']:,})" for s in main_sets)
          + " |", "|---|" + "---|" * len(main_sets)]
    for name, v in variants.items():
        cells = [f"{v['sets'][s]['ll']:.4f}" + (f"<br>{f(v['sets'][s]['vs_production'])}" if "vs_production" in v["sets"][s] else "")
                 for s in main_sets]
        L.append(f"| {name} | " + " | ".join(cells) + " |")
    sub = [s for s in variants["production"]["sets"] if s.startswith("partial,")]
    L += ["", "Partial games by kind, against anonymous seats:", "",
          "| Variant | " + " | ".join(f"{s[9:]} (n={variants['production']['sets'][s]['games']:,})" for s in sub) + " |",
          "|---|" + "---|" * len(sub)]
    for name, v in variants.items():
        if name == "production":
            continue
        cells = [f"{v['sets'][s]['ll']:.4f}" + (f"<br>{f(v['sets'][s]['vs_anonymous'])}" if "vs_anonymous" in v["sets"][s] else "")
                 for s in sub]
        L.append(f"| {name} | " + " | ".join(cells) + " |")
    L += ["", "Chosen settings:", ""]
    for name, v in variants.items():
        L.append(f"- {name}: {v['guesser'] or 'no guesser'}, {v['params'] or 'defaults'}")
    L += ["", "## Sets", "",
          "Sets are inferred per cabinet (`kqtrueskill/sets.py`): a new one starts after a gap over 2 minutes, at a "
          "new tournament match, or when a login disagrees with the set's seats. Checked on tournament games "
          "with their match ids hidden: how many match changes start a set (recall) and how many set starts are "
          "match changes (precision), by the gap; *+ sign-ins* also starts a set when a seat's login comes from a "
          f"new sign-in (HiveMind's play_session; 2026 games only). {sc.get('boundary_games', 0):,} games "
          + ("(fast mode: 2026 only):" if out.get("fast_mode") else "(every year):"), "",
          "| Gap (min) | precision | recall |", "|---|---|---|"]
    for gap, r in sc["boundaries"].items():
        L.append(f"| {gap} | {r['precision']:.1%} | {r['recall']:.1%} |")
    L += ["", f"Within sets, {sc['filled_seats']:,} empty seats in {sc['filled_games']:,} games get the set's login "
          "for that seat. How often that player is on the right team in the inferred tournament lineups (match ids "
          "hidden; the lineups are themselves ~92% right on drones), against the fill probability used:", "",
          "| Set login for the seat | seats | right | fill P |", "|---|---|---|---|"]
    for k, r in sc["fill_check"].items():
        L.append(f"| {k} | {r['seats']:,} | {r['right']:.0%} | {r['fill_p']:.2f} |")
    if out["hidden_seat"]:
        L += ["", "## Hidden-seat check of the guesser", "",
              "Each logged-in seat of a sample of the partial games is hidden and guessed. *Seat*: only that game's "
              "login is hidden; logins carry over between games, so the player is usually still logged in nearby "
              "(optimistic). *Night*: they are hidden from the whole session too, as if they never logged in that "
              "night, leaving the regulars terms. Bits = mean -log2 P(true player), a miss scoring 13.3.", "",
              "| Guesser | seat bits | seat top-1 | seat in list | night bits | night top-1 | night in list |",
              "|---|---|---|---|---|---|---|"]
        for lab, r in out["hidden_seat"].items():
            a, b = r["seat"], r["night"]
            L.append(f"| {lab} | {a['bits']:.2f} | {a['top1']:.1%} | {a['in_list']:.1%} | {b['bits']:.2f} | "
                     f"{b['top1']:.1%} | {b['in_list']:.1%} |")
    L += ["", "## Every configuration", "", "| Variant | Guesser | Settings | tune LL | test: stream | test: partial |",
          "|---|---|---|---|---|---|"]
    for c in out["all_configs"]:
        L.append(f"| {c['variant']} | {c['guesser'] or '-'} | {c['params'] or '-'} | {c['tune_ll']:.4f} | "
                 f"{c['test_ll'].get('stream, all', float('nan')):.4f} | {c['test_ll'].get('partial games', float('nan')):.4f} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
