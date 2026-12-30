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
