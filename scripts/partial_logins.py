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
import itertools
import json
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
from kqtrueskill.partial import (MixtureWengLin, Presence, SeatGuesser, cabinet_scenes, from_game,  # noqa: E402
                                 from_partial, hidden_seat_eval, load_partial_games, run_mix)
from kqtrueskill.stream import load_stream  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TUNE = (pd.Timestamp("2023-01-01", tz="UTC"), pd.Timestamp("2024-01-01", tz="UTC"))

# guesser settings tried (prediction: one-sided; update: the same, two-sided)
GUESSERS = {
    "session only": dict(w_cab=0.0, session_tau_min=20, w_other=0.5),
    "session + regulars": dict(w_cab=0.01, session_tau_min=20, w_other=0.5),
    "session + regulars, more else": dict(w_cab=0.01, session_tau_min=20, w_other=2.0),
    "session + regulars, much more else": dict(w_cab=0.01, session_tau_min=20, w_other=5.0),
}
RATER_GRID = {"alpha": [0.0, 0.5, 1.0], "anon_mu0": [0.0, -0.25, -0.5]}

_G: dict = {}


def _build(label: str) -> tuple[str, list]:
    kw = GUESSERS[label]
    pred, upd = SeatGuesser(_G["pres"], two_sided=False, **kw), SeatGuesser(_G["pres"], two_sided=True, **kw)
    return label, [from_partial(g, pred, upd) for g in _G["partial"]]


def _run(job) -> np.ndarray:
    stream_key, params, learn_partial = job
    games = _G["streams"][stream_key]
    learn = None if learn_partial else np.array([g.source != "partial" for g in games])
    return run_mix(MixtureWengLin(**{**PRODUCTION, **params}), games, learn)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-logins", type=int, default=5)
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--hidden-games", type=int, default=3000, help="games sampled for the hidden-seat check")
    args = ap.parse_args()
    t0 = time.time()

    stream, _ = load_stream()
    partial = load_partial_games(stream, args.min_logins)
    pres = Presence.build(stream, cabinet_scenes())
    _G.update(pres=pres, partial=partial)
    print(f"{len(stream)} stream games, {len(partial)} partial games ({time.time() - t0:.0f}s)", file=sys.stderr)

    hidden = {}
    for label, kw in GUESSERS.items():
        for sided in (False, True):
            g = SeatGuesser(pres, two_sided=sided, **kw)
            hidden[f"{label}, {'two' if sided else 'one'}-sided"] = {
                "seat": hidden_seat_eval(partial, g, args.hidden_games),
                "night": hidden_seat_eval(partial, g, args.hidden_games, night=True)}
    print(f"hidden-seat checks done ({time.time() - t0:.0f}s)", file=sys.stderr)

    base = [from_game(g) for g in stream]
    order = lambda gs: sorted(gs, key=lambda g: (g.start, g.id))  # noqa: E731
    streams = {"anon": order(base + [from_partial(g, None) for g in partial])}
    with ProcessPoolExecutor(min(args.workers, len(GUESSERS))) as ex:
        for label, mixed in ex.map(_build, GUESSERS):
            streams[label] = order(base + mixed)
    _G["streams"] = streams
    print(f"guessed ({time.time() - t0:.0f}s)", file=sys.stderr)

    # (variant, guesser, params, stream key, learn from partial games)
    jobs = [("production", None, {}, "anon", False)]
    jobs += [("anonymous seats", None, {"anon_mu0": m}, "anon", True) for m in RATER_GRID["anon_mu0"]]
    jobs += [("presence guess", lab, {"alpha": a, "anon_mu0": m}, lab, True)
             for lab in GUESSERS for a, m in itertools.product(RATER_GRID["alpha"], RATER_GRID["anon_mu0"])]
    with ProcessPoolExecutor(args.workers) as ex:
        preds = list(ex.map(_run, [(k, p, lp) for _, _, p, k, lp in jobs]))
    print(f"rated ({time.time() - t0:.0f}s)", file=sys.stderr)

    ref = streams["anon"]  # every stream has the same games in the same order
    assert all([g.id for g in s] == [g.id for g in ref] for s in streams.values())
    y = np.array([g.blue_won for g in ref], float)
    t = pd.DatetimeIndex([g.start for g in ref])
    src = np.array([g.source for g in ref])
    sess = np.array([g.session for g in ref])
    nguess = np.array([g.n_guessed for g in ref])
    era = src != "legacy"
    tune = era & (t >= TUNE[0]) & (t < TUNE[1])
    test = era & (t >= TUNE[1])
    losses = [log_loss(p, y) for p in preds]

    chosen = {}
    for k, (variant, lab, params, _, _) in enumerate(jobs):
        score = losses[k][tune].mean()
        if variant not in chosen or score < chosen[variant][1]:
            chosen[variant] = (k, score)
    sets = {"logged-in (stream)": test & (src == "hm"), "tournament (stream)": test & (src == "tournament"),
            "stream, all": test & (src != "partial"), "partial games": test & (src == "partial")}
    for n in sorted(set(nguess[test & (src == "partial")])):
        sets[f"partial, {10 - n} logins"] = test & (src == "partial") & (nguess == n)
    k0 = chosen["production"][0]
    rows, out = [], {"min_logins": args.min_logins, "stream_games": len(stream), "partial_games": len(partial),
                     "tune": [str(TUNE[0].date()), str(TUNE[1].date())], "hidden_seat": hidden, "variants": {}}
    for variant, (k, _) in chosen.items():
        _, lab, params, _, _ = jobs[k]
        v = {"guesser": lab, "params": params, "sets": {}}
        for name, m in sets.items():
            ll = float(losses[k][m].mean())
            d = block_bootstrap_diff(losses[k][m], losses[k0][m], sess[m]) if k != k0 else (0.0, 0.0, 0.0)
            v["sets"][name] = {"games": int(m.sum()), "ll": ll, "vs_production": d}
            if variant == "presence guess":
                ka = chosen["anonymous seats"][0]
                v["sets"][name]["vs_anonymous"] = block_bootstrap_diff(losses[k][m], losses[ka][m], sess[m])
        out["variants"][variant] = v
    # every config's test loss, to show how flat the choice is
    out["all_configs"] = [{"variant": jobs[k][0], "guesser": jobs[k][1], "params": jobs[k][2],
                           "tune_ll": float(losses[k][tune].mean()),
                           "test_ll": {name: float(losses[k][m].mean()) for name, m in sets.items() if m.any()}}
                          for k in range(len(jobs))]
    (ROOT / "results/partial_logins.json").write_text(json.dumps(out, indent=1) + "\n")
    (ROOT / "results/partial_logins.md").write_text(report(out))
    print(report(out))
    print(f"done ({time.time() - t0:.0f}s)", file=sys.stderr)


def report(out: dict) -> str:
    f = lambda d: f"{d[0]:+.4f} [{d[1]:+.4f}, {d[2]:+.4f}]"  # noqa: E731
    L = ["# Games with empty seats: guessing who sat there", "",
         f"Generated by `scripts/partial_logins.py` (code in `kqtrueskill/partial.py`). {out['stream_games']:,} stream "
         f"games plus {out['partial_games']:,} HiveMind games outside it with {out['min_logins']}-9 seats logged in "
         "(in fast mode: 2022-25 casual games with 8-9 logins from the slim snapshot, tournament games that "
         "lineup inference left out, and every 2026 game from the API). Production Weng-Lin settings; each "
         f"variant's own settings chosen on {out['tune'][0]} to {out['tune'][1]}, scored after. Log loss in bits; "
         "differences are variant minus production, 95% CI over cabinet-day sessions (negative is better).", ""]
    variants = out["variants"]
    names = list(next(iter(variants.values()))["sets"])
    L += ["| Games | n | " + " | ".join(variants) + " |", "|---|---|" + "---|" * len(variants)]
    for s in names:
        cells = []
        for v in variants.values():
            x = v["sets"][s]
            cells.append(f"{x['ll']:.4f}" + ("" if v is variants["production"] else f"<br>{f(x['vs_production'])}")
                         + (f"<br>vs anonymous {f(x['vs_anonymous'])}" if "vs_anonymous" in x else ""))
        L.append(f"| {s} | {variants['production']['sets'][s]['games']:,} | " + " | ".join(cells) + " |")
    L += ["", "Chosen settings:", ""]
    for name, v in variants.items():
        L.append(f"- {name}: {v['guesser'] or 'no guesser'}, {v['params'] or 'defaults'}")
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
