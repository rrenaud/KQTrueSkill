import numpy as np
import pandas as pd

from kqtrueskill import performance as perf


def test_wpa_credits_players_at_the_moment_from_their_side():
    tl = pd.DataFrame([
        (1, 0.0, "winprob", 0, 0, 0.0),
        (1, 1.0, "winprob", 0, 0, 10.0),            # drift, no event: not credited
        (1, 2.0, "{a} killed by {b}", 3, 6, 1.0),   # gold 3 killed by blue 6
        (1, 2.0, "winprob", 0, 0, 60.0),            # blue +50 -> +5 points
        (1, 3.0, "Warrior gate used by {a}", 7, 0, 1.0),
        (1, 3.0, "{a} up", 7, 0, 1.0),              # same player, same moment: credited once
        (1, 3.0, "winprob", 0, 0, 40.0),            # blue -20 -> gold +2
    ], columns=["game_id", "t", "kind", "a", "b", "y"])
    w = perf.wpa(tl).set_index("position").wpa
    assert w[6] == 5.0 and w[3] == -5.0 and w[7] == 2.0
    assert set(w.index) == {3, 6, 7}


def test_rating_at_uses_last_rated_game_before():
    pre = pd.DataFrame({
        "game_id": [1, 2], "start": pd.to_datetime(["2026-01-01", "2026-02-01"], utc=True),
        "user_id": [5, 5], "role": ["drone", "drone"], "mu": [0.0, 0.2], "sigma": [0.5, 0.4], "n": [0, 1],
        "mu_after": [0.2, 0.3], "sigma_after": [0.4, 0.35]})
    users = pd.DataFrame({"user_id": [5, 5, 5, 6], "role": ["drone", "drone", "queen", "drone"],
                          "start_time": ["2025-12-01", "2026-01-15", "2026-01-15", "2026-03-01"]})
    r = perf.rating_at(pre, users)
    assert np.isnan(r.mu.iloc[0]) and r.mu.iloc[1] == 0.2 and r.n.iloc[1] == 1
    assert np.isnan(r.mu.iloc[2]) and np.isnan(r.mu.iloc[3])


def _synthetic(n_games: int, rng) -> pd.DataFrame:
    """Warriors whose kills rise with their rating; everyone else average."""
    rows = []
    for g in range(n_games):
        for pos in range(3, 11):
            mu = rng.normal(0.3, 0.5)
            rate = np.exp(np.log(1.5) + 1.0 * mu)  # kills a minute
            rows.append({"game_id": g, "position": pos, "job": "warrior", "role": "drone", "mu": mu, "sigma": 0.2,
                         "user": float(pos + 100 * (g % 7)), "own_queen": 0.3, "team_drones": 0.3, "opp_queen": 0.3,
                         "opp_drones": 0.3, "map": "map_day", "length_s": 120.0,
                         "start_time": pd.Timestamp("2026-01-01", tz="UTC") + pd.Timedelta(minutes=g),
                         "kills": rng.poisson(rate * 2.0)})
    return pd.DataFrame(rows)


def test_fit_and_invert_recover_the_rating():
    rng = np.random.default_rng(0)
    df = _synthetic(600, rng)
    m = perf.fit(df, stats={"queen": [], "runner": [], "warrior": ["kills"]})
    st = m.stats["warrior"]["kills"]
    assert abs(st.beta[1] - 1.0) < 0.1  # own-rating slope
    res = perf.invert(m, df)
    assert res.perf.corr(df.mu) > 0.6
    # many games of one player: the aggregate is sharper than any one game
    cv = perf.curves(m, df)
    a = perf.aggregate(m, df, cv, ["user", "role"])
    assert (a.perf_sd < res.perf_sd.min()).all()
    assert a.games.sum() == len(df)


def test_form_is_anchored_on_the_rating():
    rng = np.random.default_rng(1)
    df = _synthetic(300, rng)
    m = perf.fit(df, stats={"queen": [], "runner": [], "warrior": ["kills"]})
    m.tau = {"drone": 0.01}
    one = df.iloc[[0]]
    a = perf.aggregate(m, one, perf.curves(m, one), ["user", "role", "game_id"])
    # with almost no form spread, one game can't move the player off their rating
    assert abs(a.form.iloc[0] - one.mu.iloc[0]) < 0.25 and a.form_sd.iloc[0] < 0.25
    tau, table = perf.estimate_tau(m, df, perf.curves(m, df), ["user", "role", "game_id"])
    assert tau["drone"] in perf.TAUS
