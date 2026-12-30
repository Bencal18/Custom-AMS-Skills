"""Known-answer tests for the metric layer.

The expected values come from the worked examples in docs/calculations.md of
the Custom AMS Skills repository. Run from the dashboards folder:

    python3 -m pytest pipeline/tests
"""

import sys
from math import sqrt
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import build_metrics as bm  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent.parent


def test_rolling_coupled_acwr_matches_worked_example():
    weeks = [
        [450, 600, 300, 550, 250, 0, 0],
        [500, 620, 320, 560, 280, 0, 0],
        [480, 650, 300, 600, 260, 0, 0],
        [520, 640, 350, 580, 300, 0, 0],
        [700, 800, 500, 750, 600, 400, 0],
    ]
    loads = [x for w in weeks for x in w]
    daily = pd.DataFrame({
        "athlete_id": "A0001",
        "date": pd.date_range("2026-08-03", periods=35, freq="D"),
        "srpe_load_au": np.array(loads, dtype=float),
    })
    out = bm.rolling_acwr(daily).set_index("date")
    day35 = out.loc[pd.Timestamp("2026-09-06")]
    assert day35.acute_load_au == pytest.approx(535.71, abs=0.01)
    assert day35.chronic_load_au == pytest.approx(382.50, abs=0.01)
    assert round(day35.acwr_coupled, 2) == 1.40
    # No ratio before the chronic window is full.
    assert out.loc[pd.Timestamp("2026-08-29")].acwr_coupled != out.loc[pd.Timestamp("2026-08-29")].acwr_coupled


def test_missing_day_blanks_the_ratio_for_28_days():
    loads = [300.0] * 60
    loads[30] = np.nan
    daily = pd.DataFrame({"athlete_id": "A0001",
                          "date": pd.date_range("2026-08-01", periods=60, freq="D"),
                          "srpe_load_au": loads})
    out = bm.rolling_acwr(daily).reset_index(drop=True)
    assert out.acwr_coupled.iloc[29] == pytest.approx(1.0)
    assert out.acwr_coupled.iloc[30:58].isna().all()
    assert out.acwr_coupled.iloc[58] == pytest.approx(1.0)


def test_wellness_z_matches_worked_example():
    base = {
        "sleep_quality": [4, 4, 3, 5, 4, 4, 3, 4, 5, 4, 4, 3, 4, 4],
        "soreness": [3, 4, 4, 3, 4, 3, 3, 4, 3, 4, 4, 3, 3, 4],
        "fatigue": [4, 3, 4, 4, 3, 4, 4, 3, 4, 4, 3, 4, 4, 3],
        "stress": [4, 4, 4, 3, 4, 4, 4, 4, 3, 4, 4, 4, 4, 4],
        "mood": [4, 4, 4, 4, 5, 4, 4, 4, 4, 5, 4, 4, 4, 4],
    }
    today = {"sleep_quality": 2, "soreness": 3, "fatigue": 4, "stress": 4, "mood": 4}
    days = pd.date_range("2026-09-01", periods=15, freq="D")
    rows = []
    for item, vals in base.items():
        for d, v in zip(days, vals + [today[item]]):
            rows.append({"athlete_id": "A0001", "measure_date": d.strftime("%Y-%m-%d"),
                         "measure_name": item, "value": str(v), "status": "ok"})
    measures = pd.DataFrame(rows)
    w = bm.wellness_scores(measures, window_days=28, min_answers=14)
    last = w[w.date == days[-1]].set_index("item")
    assert round(last.loc["sleep_quality", "z"], 2) == -3.13
    assert round(last.loc["total", "z"], 2) == -2.84
    assert last.loc["total", "answer"] == 17
    # The day before has only 13 earlier answers, so no z-score.
    assert (w[w.date == days[-2]].status == "baseline too short").all()


def test_noise_band_for_a_single_baseline_test_is_multiplier_times_root_2_te():
    values = make_tests()
    settings = dict(SETTINGS, cmj_min_baseline_tests="1")
    out, rel = bm.test_results(values, settings)
    a3 = out[(out.athlete_id == "A3") & (out.date == pd.Timestamp("2026-08-04"))].iloc[0]
    assert a3.baseline_n == 1
    assert a3.noise_band == pytest.approx(rel.multiplier.iloc[0] * rel.te.iloc[0] * sqrt(2))


def test_change_states_for_a_drop():
    swc = 0.6
    assert bm.change_state(-1.0, 2.0, swc, "drop") == "No flag"
    assert bm.change_state(-2.3, 2.0, swc, "drop") == "Noted"   # Beyond band, change + band = -0.3, not below -SWC
    assert bm.change_state(-2.7, 2.0, swc, "drop") == "Flagged"  # change + band = -0.7, below -0.6
    assert bm.change_state(3.0, 2.0, swc, "drop") == "Noted"    # A rise is reported, never flagged
    assert bm.change_state(np.nan, 2.0, swc, "drop") == "No data"


def test_typical_error_from_two_retests():
    values = pd.DataFrame({
        "athlete_id": ["A1", "A2", "A3", "A1", "A2", "A3"],
        "date": pd.to_datetime(["2026-07-07"] * 3 + ["2026-07-09"] * 3),
        "value": [30.0, 35.0, 40.0, 31.0, 34.0, 42.0],
    })
    te, df, mult, n = bm.typical_error(values, "2026-07-07", "2026-07-09")
    diffs = np.array([1.0, -1.0, 2.0])
    assert te == pytest.approx(diffs.std(ddof=1) / sqrt(2))
    assert df == 2 and n == 3
    assert mult == pytest.approx(4.303, abs=0.001)  # t(0.975, 2)


def test_session_with_no_rating_gives_missing_day_and_rest_day_gives_zero():
    measures = pd.DataFrame([
        {"athlete_id": "A1", "measure_date": "2026-09-01", "session_id": "S1", "measure_name": "session_rpe_cr10", "value": "6", "status": "ok"},
        {"athlete_id": "A1", "measure_date": "2026-09-01", "session_id": "S1", "measure_name": "session_duration", "value": "90", "status": "ok"},
        {"athlete_id": "A1", "measure_date": "2026-09-02", "session_id": "S2", "measure_name": "session_duration", "value": "60", "status": "ok"},
    ])
    roster = pd.DataFrame({"athlete_id": "A1", "date": pd.date_range("2026-09-01", periods=3, freq="D")})
    avail = pd.DataFrame({"athlete_id": "A1", "date": ["2026-09-01", "2026-09-02", "2026-09-03"],
                          "availability": "full"})
    d = bm.daily_load(roster, bm.session_loads(measures), avail).set_index("date")
    assert d.loc[pd.Timestamp("2026-09-01"), "srpe_load_au"] == 540
    assert np.isnan(d.loc[pd.Timestamp("2026-09-02"), "srpe_load_au"])
    assert d.loc[pd.Timestamp("2026-09-03"), "srpe_load_au"] == 0


def test_sample_outputs_have_unique_keys_and_no_missing_keys():
    a = pd.read_csv(ROOT / "data" / "metrics" / "athlete_day.csv", dtype=str, keep_default_na=False)
    assert not a.duplicated(["athlete_id", "date"]).any()
    assert (a.athlete_id != "").all() and (a.date != "").all()
    m = pd.read_csv(ROOT / "data" / "sample" / "measures.csv", dtype=str, keep_default_na=False)
    keys = ["athlete_id", "measure_date", "session_id", "measure_name", "side", "trial_number", "source"]
    assert not m.duplicated(keys).any()
    assert not (m[keys] == "NA").any().any()


def test_first_rolling_ratio_on_day_28():
    loads = [450, 600, 300, 550, 250, 0, 0, 500, 620, 320, 560, 280, 0, 0,
             480, 650, 300, 600, 260, 0, 0, 520, 640, 350, 580, 300, 0, 0]
    daily = pd.DataFrame({"athlete_id": "A0001", "date": pd.date_range("2026-08-03", periods=28, freq="D"),
                          "srpe_load_au": np.array(loads, dtype=float)})
    out = bm.rolling_acwr(daily).set_index("date")
    assert np.isnan(out.loc[pd.Timestamp("2026-08-29")].acwr_coupled)
    assert round(out.loc[pd.Timestamp("2026-08-30")].acwr_coupled, 2) == 1.05


def test_change_states_for_a_rise_missing_swc_and_band_edge():
    assert bm.change_state(2.7, 2.0, 0.6, "rise") == "Flagged"
    assert bm.change_state(2.3, 2.0, 0.6, "rise") == "Noted"
    assert bm.change_state(-2.0, 2.0, 0.6, "drop") == "No flag"  # Exactly on the band edge
    assert bm.change_state(-5.0, 1.0, np.nan, "drop") == "No data"


def test_rated_session_with_failed_duration_is_missing_not_rest():
    measures = pd.DataFrame([
        {"athlete_id": "A1", "measure_date": "2026-09-01", "session_id": "S1", "measure_name": "session_rpe_cr10", "value": "6", "status": "ok"},
        {"athlete_id": "A1", "measure_date": "2026-09-01", "session_id": "S1", "measure_name": "session_duration", "value": "NA", "status": "device_failure"},
    ])
    roster = pd.DataFrame({"athlete_id": "A1", "date": pd.date_range("2026-09-01", periods=1, freq="D")})
    avail = pd.DataFrame({"athlete_id": "A1", "date": ["2026-09-01"], "availability": "full"})
    d = bm.daily_load(roster, bm.session_loads(measures), avail)
    assert d.sessions.iloc[0] == 1
    assert np.isnan(d.srpe_load_au.iloc[0])


def test_two_ok_ratings_for_one_session_stop_the_build():
    measures = pd.DataFrame([
        {"athlete_id": "A1", "measure_date": "2026-09-01", "session_id": "S1", "measure_name": "session_rpe_cr10", "value": v, "status": "ok"}
        for v in ("6", "9")])
    with pytest.raises(ValueError):
        bm.session_loads(measures)


def rows(*values):
    """Measure rows with one athlete, day, and session. Each value is (name, trial, value, status)."""
    return pd.DataFrame([{"athlete_id": "A1", "measure_date": "2026-09-01", "session_id": "S1", "side": "bilateral",
                          "measure_name": n, "trial_number": str(t), "value": v, "status": s} for n, t, v, s in values])


@pytest.mark.parametrize("status", ["device_failure", "excused", "held", "not_measured", "rejected"])
def test_ok_rating_wins_over_a_row_with_any_other_status(status):
    m = rows(("session_rpe_cr10", 1, "NA", status), ("session_rpe_cr10", 1, "6", "ok"), ("session_duration", 1, "90", "ok"))
    assert bm.session_loads(m).srpe_load_au.iloc[0] == 540


def test_repeated_gps_and_jump_rows_stop_the_build():
    roster = pd.DataFrame({"athlete_id": ["A1"], "date": pd.to_datetime(["2026-09-01"])})
    with pytest.raises(ValueError, match="GPS distance"):
        bm.external_daily(rows(("total_distance", 1, "5000", "ok"), ("total_distance", 1, "5000", "ok")), roster)
    with pytest.raises(ValueError, match="jump trials"):
        bm.test_day_values(rows(("cmj_jump_height", 1, "40", "ok"), ("cmj_jump_height", 1, "40", "ok"),
                                ("cmj_jump_height", 2, "43", "ok")))


def test_week_with_no_data_has_no_total():
    daily = pd.DataFrame({"athlete_id": "A1", "date": pd.date_range("2026-09-07", periods=7, freq="D"),
                          "srpe_load_au": np.nan, "distance_m": 0.0, "hsr_m": 0.0, "availability": "full"})
    w = bm.weekly_load(daily).iloc[0]
    assert np.isnan(w.srpe_week_au) and w.week_label == "No data, 0 of 7 days"


def make_games(n_earlier, chosen, earlier=None):
    """Game values for one athlete: earlier games one week apart, then the chosen game. Each value fills every measure."""
    vals = list(earlier or [70.0, 90.0] * (n_earlier // 2) + [80.0] * (n_earlier % 2)) + [chosen]
    v = pd.DataFrame({"athlete_id": "A1", "date": pd.date_range("2026-08-22", periods=len(vals), freq="7D"),
                      "played": "yes", "game_number": range(len(vals))})
    v["session_id"] = [f"S{i}" for i in v.game_number]
    v["game_label"] = v.date.dt.strftime("%Y-%m-%d")
    for key, _, _ in bm.GAME_MEASURES:
        v[key], v[f"{key}_missing"] = vals, ""
    return v


def last_game(values, season_start="2026-08-22"):
    return bm.game_report(values, season_start).sort_values("date").iloc[-1]


def test_usual_game_leaves_out_the_chosen_game_and_matches_the_band_by_hand():
    r = last_game(make_games(10, 100.0))
    # Ten earlier games: five of 70 and five of 90. Mean 80, SD sqrt(1000 / 9) = 10.5409.
    assert r.hsr_m_usual == 80.0 and r.hsr_m_n == 10
    assert r.hsr_m_pct_of_usual == pytest.approx(125.0)
    # t(0.975, 9) = 2.262157, so the band is 2.262157 x 10.5409 x sqrt(1.1) = 25.009.
    assert r.hsr_m_band_low == pytest.approx(54.991, abs=0.001)
    assert r.hsr_m_band_high == pytest.approx(105.009, abs=0.001)
    assert r.hsr_m_state == "Within usual variation" == r.state_label
    assert r.hsr_m_cell == "100 (125% of 80, n 10)"
    assert last_game(make_games(10, 105.1)).hsr_m_state == "Outside usual variation"
    assert last_game(make_games(10, 54.9)).hsr_m_state == "Outside usual variation"


def test_game_band_matches_the_worked_example():
    # The made-up high-intensity distances in docs/calculations.md, "In-game load and game report values".
    earlier = [1390, 1710, 1525, 1560, 1740, 1450, 1615, 1330, 1805, 1475]
    c = bm.compare_with_usual(1890, earlier)
    assert c["usual"] == 1560 and round(c["pct_of_usual"], 1) == 121.2
    assert (round(c["band_low"]), round(c["band_high"])) == (1189, 1931)
    assert c["state"] == "Within usual variation"


def test_nine_earlier_games_give_no_band():
    r = last_game(make_games(9, 500.0))
    assert r.hsr_m_n == 9 and r.hsr_m_usual == 80.0
    assert np.isnan(r.hsr_m_band_low) and np.isnan(r.hsr_m_band_high)
    assert r.hsr_m_state == "Fewer than 10 earlier games"
    assert last_game(make_games(10, 500.0)).hsr_m_state == "Outside usual variation"


def test_missing_earlier_values_and_games_before_the_season_do_not_count():
    r = last_game(make_games(3, 60.0, earlier=[100.0, np.nan, 50.0]))
    assert r.hsr_m_n == 2 and r.hsr_m_usual == 75.0
    r = last_game(make_games(3, 60.0, earlier=[100.0, np.nan, 50.0]), season_start="2026-08-29")
    assert r.hsr_m_n == 1 and r.hsr_m_usual == 50.0
    first = bm.game_report(make_games(3, 60.0), "2026-08-22").iloc[0]
    assert first.hsr_m_n == 0 and np.isnan(first.hsr_m_usual)
    assert first.hsr_m_cell == "70 (no earlier games)"


def test_zero_usual_gives_no_percentage():
    r = last_game(make_games(10, 12.0, earlier=[0.0] * 10))
    assert r.hsr_m_usual == 0 and np.isnan(r.hsr_m_pct_of_usual)
    assert r.hsr_m_cell == "12 (usual is 0, n 10)"


def test_state_label_names_the_exceptions():
    v = make_games(10, 80.0)
    v.loc[10, "top_speed_m_s"] = 200.0
    assert last_game(v).state_label == "Outside usual variation: top speed. Within usual variation: the rest."


GAME_SESSIONS = pd.DataFrame([
    {"session_id": "none", "session_date": "NA", "start_time_local": "NA", "session_type": "none"},
    {"session_id": "S1", "session_date": "2026-09-05", "start_time_local": "19:00", "session_type": "match"},
    {"session_id": "S2", "session_date": "2026-09-06", "start_time_local": "15:30", "session_type": "practice"}])


def one_game(rows_by_athlete):
    """The report for one game. Each athlete maps to a list of (measure, value, status)."""
    measures = pd.DataFrame([
        {"athlete_id": aid, "measure_date": "2026-09-05", "session_id": "S1", "measure_name": n, "value": v, "status": s}
        for aid, items in rows_by_athlete.items() for n, v, s in items],
        columns=["athlete_id", "measure_date", "session_id", "measure_name", "value", "status"])
    roster = pd.DataFrame({"athlete_id": list(rows_by_athlete), "date": pd.Timestamp("2026-09-05")})
    report = bm.game_report(bm.game_values(measures, GAME_SESSIONS, roster), "2026-08-22")
    return report.set_index("athlete_id"), bm.game_summary(report)


FULL_GAME = [("session_duration", "80", "ok"), ("hsr_distance", "800", "ok"), ("top_speed", "8.5", "ok"),
             ("session_rpe_cr10", "7", "ok")]


def test_did_not_play_is_never_zero():
    r, s = one_game({"A1": FULL_GAME, "A2": [], "A3": [("session_duration", "0", "ok"), ("hsr_distance", "150", "ok")]})
    expected = {"A2": ("not in file", "Not in the file"), "A3": ("no", "Did not play")}  # No row at all, and 0 minutes
    assert r.loc["A1", "hsr_m_per_min"] == 10.0 and r.loc["A1", "srpe_load_au"] == 560
    for aid, (played, wording) in expected.items():
        assert r.loc[aid, "played"] == played and r.loc[aid, "state_label"] == wording
        for key, _, _ in bm.GAME_MEASURES:
            assert np.isnan(r.loc[aid, key])
            assert r.loc[aid, f"{key}_cell"] == r.loc[aid, f"{key}_state"] == wording
    assert s.summary_label.iloc[0] == "Game on 2026-09-05. Players with all 5 values: 1 of 1 who played. Players not in the file: 1."


def test_zero_minutes_is_not_a_session():
    m = pd.DataFrame({"athlete_id": ["A1", "A2"], "measure_date": "2026-09-05", "session_id": "S1",
                      "measure_name": "session_duration", "value": ["0", "80"], "status": "ok"})
    loads = bm.session_loads(m)
    assert list(loads.athlete_id) == ["A2"] and np.isnan(loads.srpe_load_au.iloc[0])  # A2 has no rating


def test_summary_counts_results_outside_the_band():
    report = pd.DataFrame({"date": pd.Timestamp("2026-09-05"), "session_id": "S1", "game_label": "2026-09-05",
                           "athlete_id": ["A1", "A2"], "played": "yes"})
    for key, _, _ in bm.GAME_MEASURES:
        report[key], report[f"{key}_state"] = 1.0, "Within usual variation"
    report.loc[0, "hsr_m_state"] = "Outside usual variation"
    s = bm.game_summary(report).iloc[0]
    assert (s.results_with_band, s.results_outside, s.outside_expected_by_chance) == (10, 1, 0.5)
    assert s.summary_label.endswith("Results outside usual variation: 1 of 10, about 0.5 expected by chance.")


def test_device_failure_is_missing_with_the_reason():
    failed = [x if x[0] != "hsr_distance" else ("hsr_distance", "NA", "device_failure") for x in FULL_GAME]
    no_rating = [x for x in FULL_GAME if x[0] != "session_rpe_cr10"]
    r, s = one_game({"A1": failed, "A2": no_rating, "A3": FULL_GAME})
    for key in ("hsr_m", "hsr_m_per_min"):
        assert np.isnan(r.loc["A1", key]) and r.loc["A1", f"{key}_state"] == "No data"
        assert r.loc["A1", f"{key}_cell"] == "No data: device failure"
    assert r.loc["A1", "top_speed_m_s"] == 8.5
    assert r.loc["A2", "srpe_load_au_cell"] == "No data: not recorded"
    assert (s.players_played.iloc[0], s.players_with_data.iloc[0]) == (3, 1)


def test_failed_minutes_are_missing_not_did_not_play():
    r, _ = one_game({"A1": [("session_duration", "NA", "not_recorded")] + FULL_GAME[1:]})
    assert r.loc["A1", "played"] == "yes" and r.loc["A1", "hsr_m"] == 800
    assert r.loc["A1", "hsr_m_per_min_cell"] == "No data: minutes not recorded"


def test_no_games_gives_empty_tables():
    none = GAME_SESSIONS[GAME_SESSIONS.session_type != "match"]
    measures = pd.DataFrame(columns=["athlete_id", "measure_date", "session_id", "measure_name", "value", "status"])
    roster = pd.DataFrame({"athlete_id": ["A1"], "date": pd.to_datetime(["2026-09-05"])})
    report = bm.game_report(bm.game_values(measures, none, roster), "2026-08-22")
    assert report.empty and bm.game_summary(report).empty


def test_sample_game_report_matches_the_sample_measures():
    m = pd.read_csv(ROOT / "data" / "sample" / "measures.csv", dtype=str, keep_default_na=False)
    g = pd.read_csv(ROOT / "data" / "metrics" / "game_report.csv")
    assert not g.duplicated(["athlete_id", "session_id"]).any()
    speed = m[(m.measure_name == "top_speed") & (m.athlete_id == "A0001")].sort_values("measure_date").value.astype(float)
    last = g[g.athlete_id == "A0001"].iloc[-1]
    assert last.top_speed_m_s == speed.iloc[-1]
    assert last.top_speed_m_s_usual == pytest.approx(speed.iloc[:-1].mean(), abs=1e-4)


def make_tests():
    """Three athletes, mean of 1 trial each day for simplicity. Baseline 2026-07-07 to 2026-07-21."""
    rows = []
    vals = {
        "A1": [30.0, 31.0, 30.0, 26.0],   # Baseline 30.33, then a large drop
        "A2": [40.0, 40.5, 39.5, 43.0],   # Baseline 40.0, then a large rise
        "A3": [35.0, None, None, 35.2],   # One baseline test only
    }
    days = pd.to_datetime(["2026-07-07", "2026-07-14", "2026-07-21", "2026-08-04"])
    for aid, series in vals.items():
        for d, v in zip(days, series):
            rows.append({"athlete_id": aid, "date": d, "value": v, "trials_ok": 1, "trials_attempted": 1})
    return pd.DataFrame(rows)


SETTINGS = {"cmj_baseline_start": "2026-07-07", "cmj_baseline_end": "2026-07-21",
            "cmj_min_baseline_tests": "2", "cmj_direction": "drop", "cmj_trial_summary": "mean_of_1",
            "retest_day_1": "2026-07-07", "retest_day_2": "2026-07-14"}


def test_results_states_band_and_swc():
    values = make_tests()
    out, rel = bm.test_results(values, SETTINGS)
    after = out[out.date == pd.Timestamp("2026-08-04")].set_index("athlete_id")
    # TE from the two retest days: differences 1.0, 0.5 (A3 has no second test).
    te = np.std([1.0, 0.5], ddof=1) / sqrt(2)
    assert rel.te.iloc[0] == pytest.approx(te)
    mult = rel.multiplier.iloc[0]
    assert mult == pytest.approx(12.706, abs=0.001)  # t(0.975, 1)
    # SWC: 0.2 x SD of the baseline means of athletes with at least 2 baseline tests.
    swc = 0.2 * np.std([np.mean([30, 31, 30]), np.mean([40, 40.5, 39.5])], ddof=1)
    assert rel.swc.iloc[0] == pytest.approx(swc)
    band = mult * te * sqrt(1 + 1 / 3)
    assert after.loc["A1", "noise_band"] == pytest.approx(band)
    assert after.loc["A1", "change"] == pytest.approx(26.0 - np.mean([30, 31, 30]))
    assert after.loc["A3", "state"] == "No data"           # Baseline too short
    assert (out[out.date < pd.Timestamp("2026-08-04")].state == "Baseline").all()
    assert out[out.state == "Baseline"].change.isna().all()  # A baseline test gets no change


def test_sort_column_puts_the_chosen_direction_first():
    values = make_tests()
    for direction, first in [("drop", "A1"), ("fall", "A1"), ("rise", "A2")]:
        out, _ = bm.test_results(values, {**SETTINGS, "cmj_direction": direction})
        after = out[out.date == pd.Timestamp("2026-08-04")].set_index("athlete_id")
        assert after.change_vs_band_chosen.idxmax() == first
        assert after.loc[first, "change_vs_band_chosen"] == pytest.approx(abs(after.loc[first, "change_vs_band"]))


def test_day_summary_counts_only_the_chosen_direction():
    results = pd.DataFrame({
        "date": pd.to_datetime(["2026-08-04"] * 4),
        "state": ["Flagged", "Noted", "No flag", "No data"],
        "direction": ["drop", "rise", "drop", None],
        "chosen_direction": "drop",
    })
    s = bm.test_day_summary(results).iloc[0]
    assert s.results == 3
    assert s.beyond_band == 1
    assert s.beyond_band_other_direction == 1
    assert s.beyond_band_expected_by_chance == pytest.approx(3 * 0.025)
    assert s.summary_label.startswith("1 drop beyond the noise band, 0.1 expected by chance. 1 rise")
