"""Find accounts that may hold more than one person, and roster names tied to the wrong account.

Every rated appearance of a player is a *context*: a HiveMind tournament team (teams.json, the
lineups the ratings use), an old-spreadsheet team (results/legacy.json), or a night of logged-in
play at one cabinet (the slim HiveMind snapshot). Players who share a context are linked in a
co-occurrence graph, weighted by how many contexts they share.

One person's contexts hang together: their teammates in one context have played with them, or
with their other teammates, elsewhere. Two people filed under one id don't: their contexts fall
into two groups with few links between them, usually from different scenes, often over the same
years and under different names. And a roster name tied to the wrong account shows up as one
context whose teammates have never played with that account, while another account with a
similar name has played with them.

Signals, per account:
  clash      on two teams of one tournament, or playing in two scenes on one day
  split      its contexts (linked when their teammates share an edge in the graph without this
             account) split into two groups with few links between them; reported with each
             group's scenes, years, names and how its entries were tied to the account
  stray      a context whose teammates are neither this account's teammates elsewhere nor
             their teammates (2 hops), tied by name, alias or legacy name matching
  rival      for a stray context: another account whose name fits the roster name and whose
             neighborhood holds more of the teammates
  names      the names an account is known by that share no part (Alex / Kogan / Hogan)

    KQ_DATA_ROOT=.. KQ_HM=slim python scripts/identity_graph.py

Writes results/identity_graph.md (worklist) and results/identity_graph.csv (one row per
flagged context). Nothing here changes the ratings; fixes go in data/player_aliases.csv,
data/legacy_link_overrides.csv, data/account_merges.csv or the HiveMind roster.
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.hivemind import user_tables  # noqa: E402
from kqtrueskill.paths import HIVEMIND_SLIM_DIR  # noqa: E402
from kqtrueskill.scenes import HOST_SCENE  # noqa: E402
from kqtrueskill.tournament import DEFAULT_SHEETS_DIR, _load_rosters, norm_name  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
DISTINCT = ROOT / "data/distinct_players.csv"   # pairs known to be different people (never each other's rival)
QUEEN_OFTEN, QUEEN_RARELY = 0.3, 0.1   # queen share of tournament games: a queen seat rules out a rival who rarely queens

MIN_CONTEXTS = 4      # split: an account needs this many contexts
MIN_SIDE = 2          # ... and each side of a split this many
MAX_CUT = 0.2         # ... and the share of link weight crossing the split at most this
STRAY_FIT = 0.0       # stray: 2-hop fit of a context's teammates at most this ...
STRAY_MIN_OTHER = 3   # ... for an account with this many other contexts


# ---------------------------------------------------------------- names

def tokens(n: str) -> list[str]:
    return [t for t in norm_name(n).split() if t]


def name_sim(a: str, b: str) -> float:
    """1 for one name being the other's prefix or sharing a 3+ letter word, else a character ratio."""
    a, b = norm_name(a), norm_name(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    ca, cb = a.replace(" ", ""), b.replace(" ", "")
    if min(len(ca), len(cb)) >= 3 and (ca.startswith(cb) or cb.startswith(ca)):
        return 1.0
    ta, tb = set(tokens(a)), set(tokens(b))
    if any(len(t) >= 3 for t in ta & tb):
        return 0.9
    # a word of one is a prefix of a word of the other (Alex / Alexander, Grinder / Griner)
    if any(len(x) >= 3 and len(y) >= 3 and (x.startswith(y) or y.startswith(x)) for x in ta for y in tb):
        return 0.8
    return SequenceMatcher(None, ca, cb).ratio()


def compatible(a: str, b: str) -> bool:
    """Could one person be listed as both? Same first word (or one a 3+ letter prefix of the other),
    and later words, where both have them, agree (Brian / Brian Kang yes, Brian Kang / Brian Aston no)."""
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return False
    x, y = ta[0], tb[0]
    if not (x == y or (min(len(x), len(y)) >= 3 and (x.startswith(y) or y.startswith(x)))):
        return False
    for x, y in zip(ta[1:], tb[1:]):
        if not (x.startswith(y) or y.startswith(x)):
            return False
    return True


def name_groups(names: list[str], thresh: float = 0.75) -> list[list[str]]:
    """Single-linkage groups of names that read alike."""
    groups: list[list[str]] = []
    for n in names:
        hit = [g for g in groups if any(name_sim(n, m) >= thresh for m in g)]
        merged = [n] + [m for g in hit for m in g]
        groups = [g for g in groups if g not in hit] + [merged]
    return groups


# ---------------------------------------------------------------- contexts

def load_contexts():
    """[{key, kind, date, scene, members: {uid: (name, how)}}] and display names."""
    ratings = json.load(open(RES / "ratings.json"))
    display = {p["id"]: p["name"] for p in ratings["players"]}
    acct_scene = {p["id"]: p.get("scene") for p in ratings["players"]}

    rosters = _load_rosters(DEFAULT_SHEETS_DIR)
    # how each (team, user) got tied: the HiveMind entry was linked to the account, or not
    raw = json.load(open(DEFAULT_SHEETS_DIR / "hivemind/raw/player.json"))
    acct_entry = {(int(p["team"]), int(p["user"])) for p in raw if p["team"] is not None and p["user"]}
    entry_scene = {int(p["id"]): p.get("scene") for p in raw}
    additions = pd.read_csv(ROOT / "data/roster_additions.csv")
    added = {(str(r.team).strip().lower(), int(r.tournament_id), int(r.user_id)) for r in additions.itertuples()}
    aliases = pd.read_csv(ROOT / "data/player_aliases.csv")
    alias_ids = set(aliases.user_id.astype(int))

    tours = pd.read_csv(DEFAULT_SHEETS_DIR / "hivemind/tournaments.csv")
    host = {int(r.tournament_id): HOST_SCENE.get(str(r.scene), str(r.scene)) for r in tours.itertuples()}

    ctxs = []
    for t in json.load(open(RES / "teams.json")):
        team, tid = t["team_id"], int(t["tournament_id"])   # no team id: a login-built team
        mem = {}
        for m in t["members"]:
            u = int(m["id"])
            if u < 0:
                continue
            rname = rosters.entry_name.get((team, u)) or norm_name(m["name"])
            if (team, u) in acct_entry:
                how = "account"
            elif (str(t["name"]).strip().lower(), tid, u) in added:
                how = "addition"
            elif (team, u) in rosters.name_linked:
                how = "name"
            elif (team, u) in rosters.entry_name:
                how = "alias" if u in alias_ids else "name?"
            else:
                how = "login"   # added from who logged in for the team
            pid = rosters.entry_pid.get((team, u))
            mem[u] = (rname, how, entry_scene.get(pid) if pid else None)
        ctxs.append(dict(key=f"hm:{t['key']}", kind="hm", label=f"{t['event']} / {t['name']}",
                         tournament=tid, date=t["date"], scene=host.get(tid), members=mem,
                         n_all=len(t["members"]), url=t.get("team_url"),
                         queens={int(m["id"]) for m in t["members"] if m.get("queen", 0) > m.get("drone", 0)},
                         seats={int(m["id"]): (m.get("queen", 0), m.get("drone", 0)) for m in t["members"]}))

    legacy = json.load(open(RES / "legacy.json"))
    links = pd.read_csv(RES / "legacy_links.csv")
    lmeth = {r.old_name: f"legacy:{r.method}" for r in links.itertuples()}
    for tour in legacy["tournaments"]:
        for t in tour["teams"]:
            mem = {int(m["id"]): (norm_name(m["name"]), lmeth.get(m["name"], "legacy"), m.get("scene"))
                   for m in t["members"] if m.get("id") is not None}
            ctxs.append(dict(key=f"old:{tour['code']}:{t['name']}", kind="old",
                             label=f"{tour['name']} / {t['name']}", tournament=tour["code"],
                             date=tour["start"], scene=tour.get("scene"), members=mem,
                             n_all=len(t["members"])))

    # logged-in nights: who played at one cabinet on one (UTC-6) day
    ug = pd.read_parquet(HIVEMIND_SLIM_DIR / "usergame.parquet")
    g = pd.read_parquet(HIVEMIND_SLIM_DIR / "game.parquet")
    g = g[["id", "start_time", "cabinet_name", "tournament_match_id"]].rename(columns={"id": "game_id"})
    x = ug.merge(g, on="game_id")
    x = x[x.tournament_match_id.isna() & x.user_id.notna()]   # tournament games are already in their team's context
    x["day"] = pd.to_datetime(x.start_time, utc=True, format="mixed").dt.tz_convert("America/Chicago").dt.strftime("%Y-%m-%d")
    us = user_tables()["user_scenes"].sort_values("count").drop_duplicates("user_id", keep="last")
    hm_scene = dict(zip(us.user_id.astype(int), us.scene))
    cab_scene = {}
    for cab, s in x.groupby("cabinet_name"):
        v = Counter(s.drop_duplicates(["user_id", "day"]).scene.dropna())
        cab_scene[cab] = v.most_common(1)[0][0] if v else None
    for (cab, day), s in x.groupby(["cabinet_name", "day"]):
        n = s.groupby("user_id").game_id.nunique()
        mem = {int(u): (norm_name(display.get(int(u), "")), "login", None) for u, k in n.items() if k >= 2}
        if len(mem) >= 4:
            ctxs.append(dict(key=f"cab:{cab}:{day}", kind="cab", label=f"{cab} {day}", tournament=None,
                             date=day, scene=cab_scene.get(cab), members=mem, n_all=len(mem)))
    return ctxs, display, acct_scene, rosters, hm_scene


# ---------------------------------------------------------------- graph

def build_graph(ctxs):
    adj: dict[int, Counter] = defaultdict(Counter)
    by_user: dict[int, list[int]] = defaultdict(list)
    for i, c in enumerate(ctxs):
        us = list(c["members"])
        w = 1.0 if c["kind"] != "cab" else 0.5   # a casual night is a weaker tie than a team
        for u in us:
            by_user[u].append(i)
            for v in us:
                if u != v:
                    adj[u][v] += w
    return adj, by_user


def neighbors_without(adj, ctxs, u, skip: set[int]) -> Counter:
    """u's neighbors, not counting the contexts in skip."""
    nb = Counter(adj[u])
    for i in skip:
        w = 1.0 if ctxs[i]["kind"] != "cab" else 0.5
        for v in ctxs[i]["members"]:
            if v != u:
                nb[v] -= w
    return Counter({v: w for v, w in nb.items() if w > 1e-9})


def fit(adj, ctxs, u, i) -> tuple[float, float, list[int]]:
    """Share of context i's other members who played with u elsewhere (1 hop), or with one of those (2 hops)."""
    nb = neighbors_without(adj, ctxs, u, {i})
    mates = [v for v in ctxs[i]["members"] if v != u]
    if not mates:
        return 1.0, 1.0, []
    one = [v for v in mates if v in nb]
    two_set = set(nb)
    for v in list(nb)[:400]:
        two_set |= set(adj[v])
    two = [v for v in mates if v in two_set]
    return len(one) / len(mates), len(two) / len(mates), mates


def split(adj, ctxs, u, idx: list[int]):
    """Two-way spectral split of u's contexts; contexts link through their other members' edges."""
    n = len(idx)
    mates = [set(ctxs[i]["members"]) - {u} for i in idx]
    W = np.zeros((n, n))
    for a in range(n):
        for b in range(a + 1, n):
            shared = len(mates[a] & mates[b])
            # edges between the two teams' members, not through u
            cross = sum(1 for x in mates[a] for y in mates[b] if x != y and adj[x].get(y))
            denom = max(1, len(mates[a]) * len(mates[b]))
            W[a, b] = W[b, a] = 2.0 * shared / max(1, min(len(mates[a]), len(mates[b]))) + cross / denom
    deg = W.sum(1)
    if (deg == 0).any():
        # isolated contexts form their own side
        side = deg == 0
    else:
        L = np.diag(deg) - W
        Dm = np.diag(1 / np.sqrt(deg))
        vals, vecs = np.linalg.eigh(Dm @ L @ Dm)
        f = Dm @ vecs[:, 1]
        # best sweep cut by conductance
        order = np.argsort(f)
        best, side = 9.0, None
        vol = deg.sum()
        for k in range(MIN_SIDE, n - MIN_SIDE + 1):
            s = np.zeros(n, bool)
            s[order[:k]] = True
            cut = W[s][:, ~s].sum()
            cond = cut / max(1e-9, min(deg[s].sum(), vol - deg[s].sum()))
            if cond < best:
                best, side = cond, s
        if side is None:
            return None
    vol_s, vol_t = deg[side].sum(), deg[~side].sum()
    cut = W[side][:, ~side].sum()
    cond = cut / max(1e-9, min(vol_s, vol_t)) if min(vol_s, vol_t) > 0 else 0.0
    return side, cond


# ---------------------------------------------------------------- report

def describe(ctxs, u, idx):
    sc = Counter(ctxs[i]["scene"] for i in idx if ctxs[i]["scene"])
    yrs = sorted(ctxs[i]["date"][:4] for i in idx)
    names = Counter(ctxs[i]["members"][u][0] for i in idx if ctxs[i]["members"][u][0])
    hows = Counter(ctxs[i]["members"][u][1] for i in idx)
    kinds = Counter(ctxs[i]["kind"] for i in idx)
    return dict(scenes=sc, years=(yrs[0], yrs[-1]) if yrs else None, names=names, hows=hows, kinds=kinds, n=len(idx))


def fmt_side(d):
    sc = ", ".join(f"{s} {k}" for s, k in d["scenes"].most_common(3))
    nm = ", ".join(f"{s} ×{k}" for s, k in d["names"].most_common(4))
    hw = ", ".join(f"{s} {k}" for s, k in d["hows"].most_common(3))
    yr = f"{d['years'][0]}–{d['years'][1]}" if d["years"] else "?"
    kd = "/".join(f"{k}{n}" for k, n in sorted(d["kinds"].items()))
    return f"{d['n']} ({kd}) {yr}; {sc}; as {nm}; via {hw}"


def years_overlap(a, b) -> bool:
    return a["years"] and b["years"] and not (a["years"][1] < b["years"][0] or b["years"][1] < a["years"][0])


SITE = "https://rrenaud.github.io/KQTrueSkill/players/"


def write_review(review, pairs, ctxs, adj, by_user, own, qshare, home, name):
    """results/identity_review.json: one card per question for the phone review page (review/identity_review.html).

    Each card says in words why it came up and what the best guess is, and carries each account's
    teams near the card's date, with teammates shared with the card's team(s) marked."""
    pct = lambda x: f"{round(100 * x)}%"  # noqa: E731

    def acct(u):
        teams = [i for i in by_user.get(u, ()) if ctxs[i]["kind"] != "cab"]
        dates = sorted(ctxs[i]["date"] for i in by_user.get(u, ()))   # casual nights count for when they played
        sc = Counter(ctxs[i]["scene"] for i in by_user.get(u, ()) if ctxs[i]["scene"])
        return dict(id=u, name=name(u), home=home.get(u), n=len(by_user.get(u, ())), teams=len(teams),
                    queen=round(qshare[u], 2) if u in qshare else None,
                    names=sorted(n for n in own.get(u, ()) if n)[:6],
                    first=dates[0] if dates else None, last=dates[-1] if dates else None,
                    scenes=[f"{k} {v}" for k, v in sc.most_common(3)], url=SITE + f"{u}.html" if u > 0 else None)

    def history(u, around: str, mark: set, skip: set, k=6):
        """u's teams with players in `mark` (flagged), then those nearest `around`."""
        ii = [i for i in by_user.get(u, ()) if i not in skip]
        # teams with the marked players first (the evidence), then the nearest in time
        ii.sort(key=lambda i: (not (set(ctxs[i]["members"]) & mark),
                               abs((pd.Timestamp(ctxs[i]["date"]) - pd.Timestamp(around)).days)))
        out = []
        for i in sorted(ii[:k], key=lambda i: ctxs[i]["date"]):
            c = ctxs[i]
            out.append(dict(date=c["date"], label=c["label"], scene=c["scene"], url=c.get("url"),
                            role="queen" if u in c.get("queens", ()) else None,
                            mates=[dict(name=name(v), shared=v in mark) for v in c["members"] if v != u]))
        return out

    def team(i, u):
        c = ctxs[i]
        nb = neighbors_without(adj, ctxs, u, {i})
        mates = [dict(id=v, name=name(v), role="Q" if v in c.get("queens", ()) else "",
                      knows=v in nb) for v in c["members"] if v != u]
        rname, how, esc = c["members"][u]
        return dict(key=c["key"], label=c["label"], date=c["date"], scene=c["scene"], as_name=rname, how=how,
                    entry_scene=esc, url=c.get("url"),
                    role="queen" if u in c.get("queens", ()) else "drone" if c.get("seats") else None,
                    mates=mates)

    cards = []
    for kind, sc, d in review:
        if kind == "entry":
            u, i, rivals, f1, stray = d
            c = ctxs[i]
            t = team(i, u)
            mates = {m["id"] for m in t["mates"]}
            known = [m for m in t["mates"] if len(by_user.get(m["id"], ())) > 1]
            a = acct(u)
            src = {"alias": "by a line in data/player_aliases.csv", "addition": "by data/roster_additions.csv",
                   "name": "by name and scene only", "name?": "by name only"}.get(
                t["how"], "by matching the old spreadsheet's name" if t["how"].startswith("legacy") else t["how"])
            why = (f"The roster says “{t['as_name']}”, which was tied to {a['name']} {src}. "
                   f"{a['name']} (home {a['home'] or '?'}) has never been on a team with "
                   + ("any" if f1 == 0 else f"{len(known) - round(f1 * len(known))} of the {len(known)}")
                   + " of these teammates.")
            rv = [dict(acct(v), knows=round(h, 2), history=history(v, c["date"], mates, set()))
                  for h, _, v in rivals[:3]]
            if rv:
                r0 = rv[0]
                why += f" {r0['name']} (home {r0['home'] or '?'}) has played with {pct(r0['knows'])} of them."
                away = c["scene"] and a["home"] == c["scene"] and r0["home"] != c["scene"]
                if r0["knows"] >= 0.67 and r0["knows"] - f1 >= 0.5 and not away:
                    guess, reason = ("rival", r0["id"]), f"{r0['name']} knows most of this team and {a['name']} doesn't."
                else:
                    guess, reason = None, ("Both accounts are plausible." if not away else
                                           f"{r0['name']} knows the team but lives elsewhere; {a['name']} is local.")
            elif t["entry_scene"] and a["home"] and t["entry_scene"] == a["home"]:
                guess, reason = ("right", u), (f"The entry gives {a['home']}, {a['name']}'s home scene: likely "
                                               f"{a['name']} on a mixed team with new people.")
            elif t["entry_scene"] and a["home"] and t["entry_scene"] != a["home"]:
                guess, reason = ("other", None), (f"The entry gives {t['entry_scene']}, not {a['name']}'s {a['home']}, and no "
                                                  f"account with that name knows the team: likely another “{t['as_name']}”.")
            else:
                guess, reason = None, "Nothing settles it: you'll know better from the team."
            if c["kind"] == "old":
                why += " This is an old (2016–2020) spreadsheet team, linked by name matching."
            cards.append(dict(id=f"entry:{u}:{c['key']}", kind="entry", score=round(sc, 2), account=a,
                              team=t, knows=round(f1, 2), why=why, guess=guess, reason=reason,
                              history=history(u, c["date"], mates, {i}), rivals=rv))
        elif kind == "clash":
            u, t_, ii = d
            a = acct(u)
            teams = [team(i, u) for i in ii]
            loose = [x for x in teams if x["how"] not in ("account", "login")]
            firm = [x for x in teams if x["how"] in ("account", "login")]
            why = (f"{a['name']} is on {len(teams)} teams at the same event. "
                   + (f"HiveMind ties them to {', '.join(x['label'].split(' / ')[-1] for x in firm)}; "
                      if firm else "")
                   + f"{', '.join(x['label'].split(' / ')[-1] for x in loose)} only matched the name “{loose[0]['as_name']}”.")
            if firm and len(loose) == 1:
                guess, reason = ("not_on", loose[0]["key"]), "A name-only match on a second team is usually someone else with that name, unless they subbed."
            else:
                guess, reason = None, "Could be one person subbing, or two people with one name."
            cards.append(dict(id=f"clash:{u}:{t_}", kind="clash", score=sc, account=a,
                              event=ctxs[ii[0]]["label"].split(" / ")[0], teams=teams, why=why, guess=guess,
                              reason=reason))
        elif kind == "split":
            u, parts, cond = d
            sides = []
            for flag in (True, False):
                ii = [i for i, x in parts if x == flag]
                sides.append([dict(label=ctxs[i]["label"], date=ctxs[i]["date"], scene=ctxs[i]["scene"],
                                   url=ctxs[i].get("url"), as_name=ctxs[i]["members"][u][0],
                                   how=ctxs[i]["members"][u][1],
                                   mates=[name(v) for v in ctxs[i]["members"] if v != u][:4]) for i in ii])
            a = acct(u)
            why = (f"{a['name']}'s teams fall into two groups whose teammates hardly ever play with each other. "
                   "That can mean two people share the account, or one person who plays in two scenes.")
            cards.append(dict(id=f"split:{u}", kind="split", score=round(sc, 2), account=a, cut=round(cond, 2),
                              sides=sides, why=why, guess=("one", None),
                              reason="Both groups use the same name, so most likely one person who travels."))
    for j, _, a, b in pairs:
        A, B = acct(a), acct(b)
        shared = [name(v) for v in sorted(set(adj[a]) & set(adj[b]), key=lambda v: -adj[a][v] - adj[b][v])][:8]
        mark = set(adj[a]) & set(adj[b])
        overlap_years = A["first"] and B["first"] and not (A["last"] < B["first"] or B["last"] < A["first"])
        why = (f"Two accounts with alike names ({A['name']} / {B['name']}) that were never on one team, "
               f"but {pct(j)} of their teammates are the same. "
               + ("They were active over the same years." if overlap_years else
                  f"One stops ({min(A['last'], B['last'])}) before the other starts ({max(A['first'], B['first'])})."))
        same_name = norm_name(A["name"]) == norm_name(B["name"])
        guess = ("same", None) if same_name or not overlap_years else None
        reason = ("Same name, same crowd, never together: looks like a second account." if guess else
                  "Different names in use at the same time: could be two people.")
        cards.append(dict(id=f"pair:{a}:{b}", kind="pair", score=round(2 * j, 2), a=A, b=B, overlap=round(j, 2),
                          shared=shared, why=why, guess=guess, reason=reason,
                          history_a=history(a, B["last"] or "2026-01-01", mark, set()),
                          history_b=history(b, A["last"] or "2026-01-01", mark, set())))
    cards.sort(key=lambda c: -c["score"])
    (RES / "identity_review.json").write_text(json.dumps(cards, ensure_ascii=False, indent=0))


def main():
    ctxs, display, acct_scene, rosters, hm_scene = load_contexts()
    adj, by_user = build_graph(ctxs)
    names_of = defaultdict(set)
    for u, ns in rosters.names_of.items():
        names_of[u] |= {n for n in ns if n}
    for c in ctxs:
        for u, (n, _, _) in c["members"].items():
            if n:
                names_of[u].add(n)
    for u, n in display.items():
        names_of[u].add(norm_name(n))
    first_index = defaultdict(set)
    for u, ns in names_of.items():
        for n in ns:
            for t in tokens(n):
                if len(t) >= 2:
                    first_index[t[:3]].add(u)
    name = lambda u: display.get(u, f"#{u}")  # noqa: E731

    rows = []      # flagged contexts
    review = []    # (kind, score, data) for the review page
    accounts = defaultdict(lambda: dict(score=0.0, notes=[]))

    # clash: two HiveMind teams in one tournament; two scenes on one day. Leagues and weeklies, where
    # logged-in players often sub for a second team, are left out of the team clash.
    teams_in = defaultdict(lambda: defaultdict(int))
    for c in ctxs:
        if c["kind"] == "hm":
            for u, (_, how, _) in c["members"].items():
                if how in ("account", "login"):
                    teams_in[c["tournament"]][u] += 1
    sub_heavy = {t for t, d in teams_in.items() if sum(1 for k in d.values() if k > 1) >= max(2, 0.03 * len(d))}
    for u, idx in by_user.items():
        by_t = defaultdict(list)
        by_day = defaultdict(set)
        for i in idx:
            c = ctxs[i]
            if c["kind"] == "hm":
                by_t[c["tournament"]].append(i)
            if c["scene"] and c["kind"] != "old":
                by_day[c["date"]].add((c["scene"], i))
        for t, ii in by_t.items():
            loose = [i for i in ii if ctxs[i]["members"][u][1] not in ("account", "login")]
            if len(ii) > 1 and loose and t not in sub_heavy:   # subs log in for several teams; a clash needs a name-made link
                labs = "; ".join(f"{ctxs[i]['label'].split(' / ')[-1]} as {ctxs[i]['members'][u][0]!r} ({ctxs[i]['members'][u][1]})" for i in ii)
                accounts[u]["score"] += 3
                review.append(("clash", 3.0, (u, t, ii)))
                accounts[u]["notes"].append(f"**clash**: two teams at {ctxs[ii[0]]['label'].split(' / ')[0]}: {labs}")
        for d, s in by_day.items():
            scenes = {x for x, _ in s}
            # cabinets and hosts in different scenes on one day (travel days excepted: both must be home play)
            if len(scenes) > 1 and sum(1 for _, i in s if ctxs[i]["kind"] == "cab") >= 2:
                labs = ", ".join(sorted(ctxs[i]["label"] for _, i in s))
                accounts[u]["score"] += 2
                accounts[u]["notes"].append(f"**clash**: {d} in {'/'.join(sorted(scenes))}: {labs}")

    # own names: what an account calls itself (logins, roster entries HiveMind links to it, display name)
    own = defaultdict(set)
    for uid, n in user_tables()["user_names"][["user_id", "name"]].itertuples(index=False):
        own[int(uid)].add(norm_name(n))
    for c in ctxs:
        for u, (n, how, _) in c["members"].items():
            if how == "account" and n:
                own[u].add(n)
    for u, n in display.items():
        own[u].add(norm_name(n))
    owners = defaultdict(set)
    for u, ns in own.items():
        for n in ns:
            if n:
                owners[n].add(u)
    home = {u: Counter(ctxs[i]["scene"] for i in idx if ctxs[i]["scene"]).most_common(1)[0][0]
            for u, idx in by_user.items() if any(ctxs[i]["scene"] for i in idx)}

    # queen share of tournament seats, and pairs the maintainer says are different people
    seats = defaultdict(lambda: [0, 0])
    for c in ctxs:
        for v, (q, d) in c.get("seats", {}).items():
            seats[v][0] += q
            seats[v][1] += d
    qshare = {v: q / (q + d) for v, (q, d) in seats.items() if q + d >= 10}
    distinct = defaultdict(set)
    if DISTINCT.exists():
        for r in pd.read_csv(DISTINCT).itertuples():
            distinct[int(r.user_id_a)].add(int(r.user_id_b))
            distinct[int(r.user_id_b)].add(int(r.user_id_a))

    # stray contexts and rivals: a name-made link whose teammates don't know the account
    for u, idx in by_user.items():
        for i in idx:
            c = ctxs[i]
            rname, how, escene = c["members"][u]
            if how in ("account", "login"):
                continue   # HiveMind itself ties these to the account
            f1, f2, mates = fit(adj, ctxs, u, i)
            known = [v for v in mates if len(by_user[v]) > 1]
            if len(known) < 2:
                continue
            # rivals: other accounts that own this name (or a fuller form of it) and know the teammates
            cands = {v for t in tokens(rname)[:1] for v in first_index.get(t[:3], ())
                     if any(compatible(rname, n) and (len(tokens(n)) > 1 or len(tokens(rname)) == 1)
                            for n in own[v])}   # a surname on the roster needs a fitting one on the rival
            # a full name the account goes by itself is solid unless another account goes by it too
            solid = len(tokens(rname)) > 1 and rname in own[u]
            if solid:
                cands = {v for v in cands if rname in own[v]}
            rivals = []
            if u in c.get("queens", ()):
                # the entry queened: a rival who rarely queens can't have, when the account often does
                cands = {v for v in cands if not (qshare.get(v, 0) < QUEEN_RARELY <= QUEEN_OFTEN <= qshare.get(u, 0))}
            cands -= distinct[u]
            for v in cands - {u} - set(c["members"]):
                nbv = neighbors_without(adj, ctxs, v, set())
                hit = sum(1 for m in known if m in nbv) / len(known)
                if hit > f1:
                    rivals.append((hit, rname in own[v], v))
            rivals.sort(reverse=True)
            other_scene = bool(c["scene"] and home.get(u) and c["scene"] != home[u])
            n_other = len(idx) - 1
            stray = f1 == 0 and n_other >= STRAY_MIN_OTHER and (other_scene or f2 <= 0.5) and not solid \
                and not how.startswith("legacy:full name")   # a full name at a travel event: weak alone
            if not rivals and not stray:
                continue
            sc = (1.0 if stray else 0.3) + (3 * (rivals[0][0] - f1) if rivals else 0) + (0.5 if other_scene else 0)
            if rivals and rivals[0][0] - f1 < 0.34 and not stray:
                continue   # a rival who knows barely more of the team than the account does
            accounts[u]["score"] += sc
            review.append(("entry", sc, (u, i, rivals, f1, stray)))
            riv = "; ".join(f"{name(v)} (#{v}, {home.get(v) or acct_scene.get(v)}{', owns the name' if exact else ''}) "
                            f"knows {h:.0%}" for h, exact, v in rivals[:3])
            accounts[u]["notes"].append(
                f"**{'stray' if stray else 'rival'}** {c['label']} ({c['date']}, {c['scene']}) as {rname!r} via {how}"
                + (f", entry scene {escene}" if escene else "")
                + f": account knows {f1:.0%} of {len(known)} teammates ({f2:.0%} within 2 hops)"
                + (f"; home {home.get(u)}" if other_scene else "")
                + (f"; better fits: {riv}" if riv else ""))
            rows.append(dict(user_id=u, name=name(u), scene=home.get(u), signal="stray" if stray else "rival",
                             context=c["key"], label=c["label"], date=c["date"], context_scene=c["scene"],
                             as_name=rname, how=how, entry_scene=escene, fit1=round(f1, 2), fit2=round(f2, 2),
                             rival=rivals[0][2] if rivals else None,
                             rival_name=name(rivals[0][2]) if rivals else None,
                             rival_fit1=round(rivals[0][0], 2) if rivals else None))

    # splits
    for u, idx in by_user.items():
        # only contexts with 2+ teammates seen elsewhere can link to anything (old travel teams often can't)
        idx = [i for i in idx if sum(1 for v in ctxs[i]["members"] if v != u and len(by_user[v]) > 1) >= 2]
        idx = [i for i in idx if ctxs[i]["kind"] != "cab"] + \
              [i for i in idx if ctxs[i]["kind"] == "cab"][:40]   # cap casual nights
        if len(idx) < MIN_CONTEXTS:
            continue
        r = split(adj, ctxs, u, idx)
        if r is None:
            continue
        side, cond = r
        if side.sum() < MIN_SIDE or (~side).sum() < MIN_SIDE or cond > MAX_CUT:
            continue
        a = describe(ctxs, u, [i for i, s in zip(idx, side) if s])
        b = describe(ctxs, u, [i for i, s in zip(idx, side) if not s])
        sa, sb = set(a["scenes"]), set(b["scenes"])
        diff_scene = bool(sa and sb and a["scenes"].most_common(1)[0][0] != b["scenes"].most_common(1)[0][0])
        overlap = years_overlap(a, b)
        na, nb_ = set(a["names"]), set(b["names"])
        name_gap = bool(na and nb_) and max(name_sim(x, y) for x in na for y in nb_) < 0.75
        tied_loose = sum(v for k, v in (a["hows"] + b["hows"]).items() if k not in ("account", "login"))
        sc = (1 - cond / MAX_CUT) * (1 + diff_scene + overlap + 2 * name_gap) * (1 + min(tied_loose, 4) / 4)
        if not (diff_scene or name_gap):
            continue   # one scene, alike names: a player whose crews didn't mix
        accounts[u]["score"] += sc
        review.append(("split", sc, (u, [(i, bool(x)) for i, x in zip(idx, side)], cond)))
        accounts[u]["notes"].append(
            f"**split** (cut {cond:.2f}{', other scenes' if diff_scene else ''}{', same years' if overlap else ''}"
            f"{', unlike names' if name_gap else ''})<br>A: {fmt_side(a)}<br>B: {fmt_side(b)}")
        for i, s in zip(idx, side):
            c = ctxs[i]
            rows.append(dict(user_id=u, name=name(u), scene=acct_scene.get(u), signal=f"split:{'A' if s else 'B'}",
                             context=c["key"], label=c["label"], date=c["date"], context_scene=c["scene"],
                             as_name=c["members"][u][0], how=c["members"][u][1], entry_scene=c["members"][u][2]))

    # names that share nothing
    for u, idx in by_user.items():
        ns = Counter(ctxs[i]["members"][u][0] for i in idx if ctxs[i]["members"][u][1] != "login")
        ns = [n for n in ns if n]
        if len(ns) < 2:
            continue
        groups = name_groups(ns)
        if len(groups) > 1:
            dn = norm_name(display.get(u, ""))
            # a group alike to the display name is the account's own; the others need a look
            odd = [g for g in groups if not any(name_sim(dn, n) >= 0.75 for n in g)]
            if odd:
                accounts[u]["score"] += 0.1 * len(odd)   # mostly handles vs real names: context only
                accounts[u]["notes"].append("**names**: " + " | ".join(", ".join(sorted(g)) for g in groups))

    # near-duplicate accounts that never share a context but share a neighborhood (one person split in two,
    # or two people whose roster names get swapped)
    pairs = []
    seen = set()
    for key, us in first_index.items():
        us = [u for u in us if u > 0 and u in by_user and any(t.startswith(key) for n in own[u] for t in tokens(n)[:1])]
        for a_ in us:
            for b_ in us:
                if a_ >= b_ or (a_, b_) in seen:
                    continue
                seen.add((a_, b_))
                s = any(compatible(x, y) for x in own[a_] for y in own[b_])
                if not s or b_ in adj[a_] or b_ in distinct[a_]:
                    continue
                na, nb_ = set(adj[a_]), set(adj[b_])
                if len(na) < 4 or len(nb_) < 4:
                    continue
                j = len(na & nb_) / len(na | nb_)
                if j >= 0.25:
                    pairs.append((j, s, a_, b_))
    pairs.sort(reverse=True)

    # ---------------------------------------------------------------- write
    pd.DataFrame(rows).to_csv(RES / "identity_graph.csv", index=False)
    write_review(review, pairs, ctxs, adj, by_user, own, qshare, home, name)
    ranked = sorted(accounts.items(), key=lambda kv: -kv[1]["score"])
    n_ctx = Counter(c["kind"] for c in ctxs)
    out = ["# Identity check: one account, several people?", "",
           "From `scripts/identity_graph.py`. Every rated appearance is a context "
           f"({n_ctx['hm']} HiveMind teams, {n_ctx['old']} old-spreadsheet teams, {n_ctx['cab']} logged-in "
           "nights at a cabinet); players sharing a context are linked. Accounts are ranked by how "
           "badly their contexts hang together:",
           "",
           "- **clash**: on two teams at one tournament, or at home cabinets in two scenes one day.",
           "- **stray**: a context tied by name (not a HiveMind account link) where none of the teammates "
           "has played with the account or its teammates elsewhere; **rivals** are similarly named "
           "accounts who have played with them.",
           "- **split**: the account's contexts fall into two groups with little linking them "
           "(cut = share of link weight crossing), flagged only across scenes or under unlike names.",
           "- **names**: roster names for the account that share no part.",
           "", "Checked on planted errors: an entry moved to another account with the same first name is "
           "flagged (stray or rival) 73% of the time; two real accounts from different scenes merged into one "
           "split with cut <= 0.2 about half the time, against ~4% of real accounts (most of which the "
           "scene filter drops). Two people from one scene merged into one account are nearly invisible "
           "to the graph: only a clash or names would show them.",
           "", "A queen seat is never given to a rival who rarely queens (under 10% of tournament seats) "
           "when the account often does (30%+). Pairs known to be different people go in "
           "`data/distinct_players.csv` and are never each other's rival or look-alike.",
           "", "Tied *via*: `account` HiveMind roster entry linked to the account; `login` logged in; "
           "`name` unlinked roster name matched by name and scene; `alias` data/player_aliases.csv; "
           "`addition` data/roster_additions.csv; `legacy:*` old-spreadsheet name match.", "",
           f"## Accounts to check ({sum(1 for _, v in ranked if v['score'] >= 1)} scored 1+)", ""]
    for u, v in ranked:
        if v["score"] < 1:
            break
        out.append(f"### {name(u)} (#{u}, {acct_scene.get(u)}): {v['score']:.1f}")
        out.append(f"{len(by_user[u])} contexts; known as {', '.join(sorted(names_of[u])[:8])}")
        out.append("")
        for n in v["notes"]:
            out.append(f"- {n}")
        out.append("")
    out += ["## Look-alike accounts that never play together", "",
            "Similar names, no shared context, overlapping teammates (Jaccard of neighbors). "
            "Either one person with two accounts (merge in data/account_merges.csv) or two people "
            "whose roster names are easy to swap.", "",
            "| A | B | neighbor overlap | scenes |", "|---|---|---|---|"]
    for j, s, a_, b_ in pairs[:60]:
        out.append(f"| {name(a_)} (#{a_}, {len(by_user[a_])} ctx) | {name(b_)} (#{b_}, {len(by_user[b_])} ctx) "
                   f"| {j:.2f} | {acct_scene.get(a_)} / {acct_scene.get(b_)} |")
    (RES / "identity_graph.md").write_text("\n".join(out) + "\n")
    print(f"{len(ctxs)} contexts, {len(by_user)} accounts; {sum(1 for _, v in ranked if v['score'] >= 1)} flagged, "
          f"{len(pairs)} look-alike pairs -> results/identity_graph.md")


if __name__ == "__main__":
    main()
