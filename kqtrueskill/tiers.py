"""Tournament tiers (local, regional, major) for weighting tournament games (scripts/tier_weights.py).

A tournament's tier comes from its rated field: the scenes of the players in its rated games, each placed
where they lived that quarter (results/scene_history.json's timeline, else results/ratings.json's scene).
A scene counts toward the field when it sent MIN_SCENE_PLAYERS+ rated players (about a team), so a lone
traveller or a pickup sub doesn't make a local event regional.

  major      MAJOR_TEAMS+ teams with rated games and MAJOR_SCENES+ scenes (the site's majors, scripts/build_site.py)
  regional   two or more scenes
  local      one scene (leagues and locals; also an event whose players have no known scene)

The scenes come from the published reports, so a label uses where players were placed by the latest refresh.
That is hindsight about who lived where, not about results, so it can't leak outcomes into predictions.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import replace
from pathlib import Path

from .data import Game
from .tournament import InferenceStats

RESULTS = Path(__file__).resolve().parents[1] / "results"
MIN_SCENE_PLAYERS = 3
MAJOR_TEAMS, MAJOR_SCENES = 8, 5
TIERS = ("local", "regional", "major")


def _scene_lookup(results: Path = RESULTS):
    history = json.loads((results / "scene_history.json").read_text())
    current = {p["id"]: p.get("scene") or "" for p in json.loads((results / "ratings.json").read_text())["players"]}

    def scene_at(user: int, quarter: str) -> str:
        scene = ""
        for start, s in history.get(str(user), {}).get("timeline", []):
            if start <= quarter:
                scene = s
        return scene or current.get(user, "")
    return scene_at


def tournament_tiers(games: list[Game], stats: InferenceStats, results: Path = RESULTS) -> dict[int, dict]:
    """tournament id -> {"tier", "teams", "scenes", "players", "games"} over its games in the stream."""
    scene_at = _scene_lookup(results)
    players: dict[int, set] = {}
    teams: dict[int, set] = {}
    quarter: dict[int, str] = {}
    n: Counter = Counter()
    for g in games:
        tid = stats.tournament_of.get(g.id)
        if tid is None or g.source == "legacy":
            continue
        n[tid] += 1
        quarter.setdefault(tid, f"{g.start.year}Q{(g.start.month - 1) // 3 + 1}")
        players.setdefault(tid, set()).update(u for t in (g.blue, g.gold) for u in (t.queen, *t.drones) if u > 0)
        teams.setdefault(tid, set()).update(stats.teams_of.get(g.id, ()))
    out = {}
    for tid, us in players.items():
        per_scene = Counter(s for s in (scene_at(u, quarter[tid]) for u in us) if s)
        scenes = sum(1 for c in per_scene.values() if c >= MIN_SCENE_PLAYERS)
        n_teams = len(teams[tid])
        tier = "major" if n_teams >= MAJOR_TEAMS and scenes >= MAJOR_SCENES else "regional" if scenes >= 2 else "local"
        out[tid] = {"tier": tier, "teams": n_teams, "scenes": scenes, "players": len(us), "games": n[tid]}
    return out


def with_tiers(games: list[Game], stats: InferenceStats, results: Path = RESULTS) -> list[Game]:
    """`games` with Game.tier set on every game of a tournament (pre-HiveMind games stay untiered)."""
    tiers = tournament_tiers(games, stats, results)
    out = []
    for g in games:
        tid = stats.tournament_of.get(g.id)
        out.append(replace(g, tier=tiers[tid]["tier"]) if tid in tiers else g)
    return out
