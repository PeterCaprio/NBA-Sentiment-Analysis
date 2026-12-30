import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import build
import fetch_games
import sentiment


def sent(team, vals):
    return [{"team": team, "date": f"2026-11-{i + 1:02d}", "n": "50", "mean": str(v)} for i, v in enumerate(vals)]


def test_slang():
    assert sentiment.score("absolutely nasty dunk, he is him") > 0
    assert sentiment.score("refs robbed us") < 0
    assert sentiment.score("this team is ass, fire the coach") < 0
    assert not sentiment.usable("AutoModerator", "hi")
    assert not sentiment.usable("x", "[removed]")


def test_espn_parse_skips_preseason_and_unfinished():
    def ev(type_, done):
        c = [{"homeAway": "home", "score": "110", "team": {"abbreviation": "BOS"}},
             {"homeAway": "away", "score": "99", "team": {"abbreviation": "NY"}}]
        return {"id": "1", "season": {"type": type_}, "status": {"type": {"completed": done}}, "competitions": [{"competitors": c}]}
    rows = fetch_games.parse({"events": [ev(1, True), ev(2, False), ev(2, True)]}, "2026-11-01")
    assert rows == [["2026-11-01", "1", "NY", 99, "BOS", 110]]


def test_swing_uses_event_then_game():
    s = sent("WSH", [0.2] * 10 + [-0.2] * 10) + sent("BOS", [0.1] * 10 + [0.4] * 10) + sent("NY", [0.1] * 20)
    games = [{"date": "2026-11-11", "home": "BOS", "home_pts": "130", "away": "NY", "away_pts": "100"}]
    events = [{"team": "WSH", "date": "2026-11-11", "label": "Coach fired", "source": "u"}]
    d = build.assemble(s, games, events, [])["teams"]
    assert [(x["i"], x["label"]) for x in d["WSH"]["swings"]] == [(10, "Coach fired")]
    assert d["BOS"]["swings"][0]["label"] == "W 130–100 vs NY"
    assert (d["BOS"]["w"], d["NY"]["l"]) == (1, 1)


def test_thin_days_are_gaps():
    s = sent("BOS", [0.1] * 5)
    s[2]["n"] = "3"
    assert build.assemble(s, [], [], [])["teams"]["BOS"]["raw"][2] is None


def test_dump_filters_samples_and_drops_partial_days(tmp_path, monkeypatch):
    import datetime as dt
    import json

    import zstandard

    import fetch_dump
    t0 = int(dt.datetime(2026, 11, 1, tzinfo=dt.timezone.utc).timestamp())
    lines = []
    for m in range(0, 3 * 1440):  # three UTC days, one comment a minute per subreddit
        for sub, body in (("lakers", "great win"), ("aww", "great cat"), ("NBASpurs", "terrible loss")):
            lines.append(json.dumps({"subreddit": sub, "author": "a", "created_utc": t0 + m * 60, "body": body, "id": f"{sub}{m}"}))
    raw = "\n".join(lines).encode()
    p = tmp_path / "RC_2026-11.zst"
    p.write_bytes(zstandard.ZstdCompressor().compress(raw))
    monkeypatch.setattr(fetch_dump, "CHUNK", 1000)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data").mkdir()
    fetch_dump.main([str(p)])
    rows = build.read("data/sentiment.csv")
    assert {(r["team"], r["date"]) for r in rows} == {(t, d) for t in ("LAL", "SA") for d in ("2026-11-01", "2026-11-02")}
    assert all(r["n"] == "800" for r in rows)
    assert all((float(r["mean"]) > 0) == (r["team"] == "LAL") for r in rows)


def test_months_added_separately_after_deleting_dumps(tmp_path, monkeypatch):
    import datetime as dt
    import json

    import zstandard

    import fetch_dump
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data").mkdir()
    for name, start in (("RC_2026-10", (2026, 10, 30)), ("RC_2026-11", (2026, 11, 1))):
        t0 = int(dt.datetime(*start, tzinfo=dt.timezone.utc).timestamp())
        raw = "\n".join(json.dumps({"subreddit": "lakers", "author": "a", "created_utc": t0 + m * 60, "body": "great win"})
                        for m in range(2 * 1440))
        p = tmp_path / f"{name}.zst"
        p.write_bytes(zstandard.ZstdCompressor().compress(raw.encode()))
        fetch_dump.main([str(p)])
        p.unlink()
    days = [r["date"] for r in build.read("data/sentiment.csv")]
    assert days == ["2026-10-30", "2026-10-31", "2026-11-01"]
    fetch_dump.main([])
    assert [r["date"] for r in build.read("data/sentiment.csv")] == days
