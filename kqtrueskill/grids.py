"""Hyperparameter grids shared by the benchmark scripts."""

import math

INF = math.inf

# (label, rater class, grid). The first entry is the reference for paired differences.
FULL = [
    ("SideRate (global)", "SideRate", {"prior": [2, 10, 50], "per_map": [False]}),
    ("SideRate (per map)", "SideRate", {"prior": [10], "per_map": [True], "map_prior": [10, 50, 200]}),
    ("Elo, one rating per player", "Elo", {
        "k_drone": [0.02, 0.035, 0.05, 0.075, 0.1], "k_queen": [0.05, 0.1, 0.15, 0.2, 0.4],
        "k_side": [0.0, 0.01, 0.03], "split_roles": [False]}),
    ("Elo, queen/drone split", "Elo", {
        "k_drone": [0.02, 0.035, 0.05, 0.075, 0.1], "k_queen": [0.05, 0.1, 0.15, 0.2, 0.4],
        "k_side": [0.0, 0.01, 0.03], "split_roles": [True]}),
    ("Weng-Lin, one rating per player", "WengLin", {
        "sigma0": [0.25, 0.5, 1], "sigma0_queen": [0.25, 0.5, 1, 2], "tau": [0, 0.02, 0.05],
        "tau_day": [0, 0.01, 0.03], "queen_weight": [1, 2, 3, 4], "k_side": [0.0, 0.01],
        "split_roles": [False]}),
    # pruned 2026-12-01 (results/hparam_profile.md): sigma0 1, sigma0_queen 2, tau 0.05 and tau_day 0.03
    # were never chosen, and all but sigma0_queen 2 are significantly worse when forced; dropping them
    # leaves every half-year's choice unchanged
    ("Weng-Lin, queen/drone split", "WengLin", {
        "sigma0": [0.25, 0.5], "sigma0_queen": [0.25, 0.5, 1], "tau": [0, 0.02],
        "tau_day": [0, 0.01], "queen_weight": [1, 2, 3, 4], "k_side": [0.0, 0.01],
        "split_roles": [True],
        # pre-HiveMind sides: trust the inferred queen always / at P >= 0.8 / never (one rating)
        "legacy_queen_p": [0.0, 0.8, 2.0],
        # skill decay toward average over days without games (scripts/decay_sweep.py)
        "mu_halflife_days": [INF, 2920, 1460]}),
    ("Rolling logistic, queen/drone split", "RollingLogistic", {
        "C": [0.01, 0.03, 0.1, 0.3], "queen_scale": [1, 1.5, 2, 3], "halflife_days": [INF, 365, 120],
        "refit_every": [10]}),
]


# A second tuning stage (scripts/progressive.py): for each half-year, these grids are tried on top
# of the config the first stage chose, so they add a few hundred configs instead of multiplying the grid.
REFINE = {
    # team roles from event-log profiles (scripts/drone_duty.py): warriors who spend time not as
    # warriors predict losses beyond the ratings; the drone's own work and time add nothing to that
    "Weng-Lin, queen/drone split": {"b_wtime": [0, 1, 2, 3, 4]},
}

# The settings the published ratings use. Fixed rather than re-tuned each refresh: the loss surface
# is flat around them, and over 2023+ they score the same as choosing settings per half-year on the
# previous 365 days (results/hparam_profile.md), while the ratings stop shifting between refreshes
# for reasons unrelated to games. Re-check with scripts/progressive.py, which reports this config
# next to the tuned one, and change it only for a gain beyond its confidence interval.
PRODUCTION = {
    "sigma0": 0.5, "sigma0_queen": 0.5, "tau": 0, "tau_day": 0, "queen_weight": 2, "k_side": 0.01,
    "split_roles": True, "legacy_queen_p": 0.8, "mu_halflife_days": INF, "b_wtime": 2,
    "partial_weight": 0.5,  # games with empty seats update at half strength (results/partial_buckets_mono.md)
}
PRODUCTION_LABEL = "Weng-Lin, production (fixed)"


def production_params() -> dict:
    """The production Weng-Lin settings (a copy)."""
    return dict(PRODUCTION)
