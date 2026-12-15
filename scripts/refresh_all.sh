#!/bin/bash
# Rebuild every result the dashboard shows, in four stages. Then upload dashboard/data/*.json.
#
#   scripts/refresh_all.sh            fetch, prep, fit, reports
#   scripts/refresh_all.sh fetch prep new HiveMind data, then data prep
#   scripts/refresh_all.sh fetch      network fetch only    (standard library; writes the sheets cache)
#   scripts/refresh_all.sh prep       data prep only        (numpy + pandas; HiveMind export or snapshot + sheets)
#   scripts/refresh_all.sh fit        model fitting only    (+ the Rust kernel kqfast; reads prep's outputs)
#   scripts/refresh_all.sh reports    reports + dashboard   (reads fit's outputs)
#
# fetch (scripts/fetch.py, kqtrueskill/fetch/) pulls what HiveMind added since the last run into
# $KQ_DATA_ROOT/kq_tournament_sheets: new games, the tournament list, recent rosters, tournament
# matches and the Challonge brackets they link, then rebuilds the hivemind/ and challonge/ CSVs.
# Leave it out (scripts/refresh_all.sh prep fit reports) to refresh offline from the cache.
# prep turns HiveMind, the API cache, the tournament sheets and the old spreadsheets into the
# rating stream and ends by writing data/corpus/; it fits nothing. fit grid-searches the raters
# (scripts/progressive.py, in the Rust kernel) and runs the fixed production Weng-Lin once for the exported
# ratings and histories. scipy/sklearn are only needed by the benchmark-only RollingLogistic.
#
# Fast mode (KQ_HM=slim, or the HiveMind export not on disk): prep reads the slim snapshot
# data/hivemind_slim/ (kqtrueskill/hivemind.py) instead of the export. A full-mode prep rewrites
# the snapshot from the export (scripts/scan_hivemind.py).
#
# PY picks the interpreter (default: .venv/bin/python, else ~/envs/pytorch/bin/python, else python3).
# KQ_DATA_ROOT (default ~/projects) holds the data checkouts (kqtrueskill/paths.py). Set KQ_ALLOW_SLOW=1 to fit
# without kqfast (Python raters, ~100x slower grids).
# Each step's wall time goes to stderr and results/refresh_times.log.
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -z "${PY:-}" ]; then  # .venv if present, then this machine's research env, then python3
    for p in .venv/bin/python ~/envs/pytorch/bin/python; do [ -x "$p" ] && PY=$p && break; done
    PY=${PY:-python3}
fi
DATA_ROOT=${KQ_DATA_ROOT:-~/projects}
STAGES=${*:-fetch prep fit reports}
step() {  # step NAME CMD...: run CMD and log its wall time
    local name=$1 t0=$SECONDS
    shift
    "$@"
    printf '%s\t%d\n' "$name" $((SECONDS - t0)) | tee -a results/refresh_times.log >&2
}

fetch() {
    step fetch $PY scripts/fetch.py   # HiveMind games/tournaments/rosters/matches + Challonge -> the sheets cache
}

prep() {
    rm -rf results/cache  # loaders cache games here (kqtrueskill/cache.py); start each refresh empty
    step pytest_prep $PY -m pytest -q tests/test_tournament.py tests/test_legacy.py tests/test_hivemind.py
    if [ "$($PY -c 'from kqtrueskill.data import slim_mode; print(int(slim_mode()))')" = 1 ]; then
        echo "fast mode: reading the slim HiveMind snapshot data/hivemind_slim/" >&2
    else
        [ -f results/seat_roles.parquet ] || step seat_roles $PY scripts/seat_roles.py   # a loader input: before anything is cached
        step scan_hivemind $PY scripts/scan_hivemind.py   # the slim snapshot, for fast mode
    fi
    step build_api_games $PY scripts/build_api_games.py  # 2026+ tournament games from the HiveMind API cache
    step export_aliases $PY scripts/export_aliases.py   # names per player; legacy_import links old names with them
    step legacy_import $PY scripts/legacy_import.py   # old 2016-2020 spreadsheets (old/) linked to HiveMind accounts; feeds the rating stream
    step legacy_queens $PY scripts/legacy_queens.py > /dev/null   # who queened each old team -> data/legacy_queens.csv
    step validate_inference $PY scripts/validate_inference.py > /dev/null
    step warmup_check $PY scripts/warmup_check.py > /dev/null   # warmups, forfeits, exhibitions -> data/excluded_games.csv, left out of the stream
    step export_corpus $PY scripts/export_corpus.py   # data/corpus: the stream as a checked-in file, to fit/evaluate without HiveMind data
}

fit() {
    if ! $PY -c "import kqfast" 2>/dev/null; then
        if [ "${KQ_ALLOW_SLOW:-}" != 1 ]; then
            echo "kqfast (the Rust kernel) isn't built for $PY, so grid search would run in Python (~100x slower)." >&2
            echo "Build it (see kqtrueskill/fast.py) or set KQ_ALLOW_SLOW=1." >&2
            exit 1
        fi
        echo "warning: kqfast isn't built; fitting with the Python raters" >&2
    fi
    step pytest_fit $PY -m pytest -q tests/test_raters.py tests/test_fast.py
    step progressive $PY scripts/progressive.py > results/progressive.log   # grid search -> results/progressive_periods.json
    step export_ratings $PY scripts/export_ratings.py   # production Weng-Lin (fixed settings) over the whole stream -> ratings.json, games.json
    step export_rating_history $PY scripts/export_rating_history.py
    step export_rank_history $PY scripts/export_rank_history.py   # plausible monthly ranks for the Top 5 over time page
    step export_player_history $PY scripts/export_player_history.py
    step export_matchup_history $PY scripts/export_matchup_history.py
}

reports() {
    step rating_diff $PY scripts/rating_diff.py   # this refresh's ratings against the last committed ones -> rating_diff.{json,md}, changes.html
    step export_player_stats $PY scripts/export_player_stats.py
    step export_role_profiles $PY scripts/export_role_profiles.py   # drone profile and its production effect, for player pages
    step export_teams $PY scripts/export_teams.py
    step export_scene_history $PY scripts/export_scene_history.py   # multi-scene players' home play by quarter, for player pages
    step export_tournament_sheets $PY scripts/export_tournament_sheets.py   # tournament -> Google team sheet links for the site
    step kq50_report $PY scripts/kq50_report.py > /dev/null
    step queen_worklist $PY scripts/queen_worklist.py > results/queen_worklist.log
    step missing_games $PY scripts/missing_games.py > results/missing_games.log
    step alias_suspects $PY scripts/alias_suspects.py   # ids that may be one player, for player pages and review
    step export_data_check $PY scripts/export_data_check.py   # site data-check pages; roster_recheck.json for the next fetch
    step missing_players $PY scripts/missing_players.py > results/missing_players.log
    step match_signups $PY scripts/match_signups.py "$DATA_ROOT/kq_tournament_sheets/sheets/2027-sf-draft/Sheet1.csv" > results/sf_draft_match.log
    if [[ " $STAGES " == *" fetch "* ]]; then  # online: HiveMind per-game stats for newly rated games (2 requests/s)
        step fetch_game_stats $PY scripts/fetch_game_stats.py --rated-only --max-games 3000
    fi
    step performance $PY scripts/performance.py > /dev/null   # "played like X": performance.json for the site, performance_rating.md
    step export_dashboard $PY scripts/export_dashboard.py
}

for s in $STAGES; do
    case $s in fetch|prep|fit|reports) ;; *) echo "unknown stage $s (fetch, prep, fit, reports)" >&2; exit 2 ;; esac
done
[[ " $STAGES " == *" fetch "* || " $STAGES " == *" prep "* ]] && : > results/refresh_times.log
for s in $STAGES; do $s; done
echo "refresh done: $STAGES"
