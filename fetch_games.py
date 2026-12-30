"""Regular-season results from ESPN's scoreboard -> data/games.csv"""
import csv
import datetime as dt
import sys
import time

import requests

from teams import SEASON_START, TEAMS

URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"


def parse(payload, day):
    rows = []
    for ev in payload.get("events", []):
        if ev["season"]["type"] != 2 or not ev["status"]["type"]["completed"]:
            continue
        side = {c["homeAway"]: c for c in ev["competitions"][0]["competitors"]}
        h, a = side["home"], side["away"]
        ha, aa = h["team"]["abbreviation"], a["team"]["abbreviation"]
        if ha in TEAMS and aa in TEAMS:
            rows.append([day, ev["id"], aa, int(a["score"]), ha, int(h["score"])])
    return rows


def main(end=None):
    day = dt.date.fromisoformat(SEASON_START)
    end = dt.date.fromisoformat(end) if end else dt.date.today()
    rows = []
    while day <= end:
        r = requests.get(URL, params={"dates": day.strftime("%Y%m%d")}, timeout=30)
        r.raise_for_status()
        rows += parse(r.json(), day.isoformat())
        day += dt.timedelta(days=1)
        time.sleep(0.2)
    with open("data/games.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "id", "away", "away_pts", "home", "home_pts"])
        w.writerows(rows)
    print(len(rows), "games")


if __name__ == "__main__":
    main(*sys.argv[1:])
