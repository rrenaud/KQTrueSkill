import pandas as pd

from kqtrueskill.roles import utc_days


def test_utc_days_whatever_the_unit():
    for unit in ("ns", "us", "ms", "s"):
        t = pd.Series(pd.to_datetime(["1970-01-02 00:00:01", "2026-01-15 23:59:59"], utc=True)).dt.as_unit(unit)
        assert list(utc_days(t)) == [1, 20468]
