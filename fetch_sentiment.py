"""Sample each team subreddit per day, score it, keep daily aggregates only.

-> data/sentiment.csv (team,date,n,mean) ; data/top_posts.csv (team,date,score,title,permalink)
A "day" runs 10:00 UTC to 10:00 UTC so late games land on their own date. Re-runs resume.
"""
import csv
import datetime as dt
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests

import sentiment
from teams import SEASON_START, TEAMS

API = "https://arctic-shift.photon-reddit.com/api"
WINDOWS_H = [0, 4, 8, 12, 14, 16, 18, 20]  # hours after 10:00 UTC, denser in the evening
UTC = dt.timezone.utc
lock = threading.Lock()
local = threading.local()


def get(path, **params):
    s = getattr(local, "s", None) or requests.Session()
    local.s = s
    for attempt in range(6):
        try:
            r = s.get(f"{API}/{path}", params=params, timeout=60)
            if r.status_code == 200:
                return r.json().get("data") or []
            wait = float(r.headers.get("X-RateLimit-Reset") or 2 ** attempt)
        except requests.RequestException:
            wait = 2 ** attempt
        time.sleep(min(wait, 60))
    raise RuntimeError(f"gave up: {path} {params}")


def fetch_day(team, day):
    sub = TEAMS[team][1]
    start = dt.datetime.combine(day, dt.time(10), UTC)
    end = start + dt.timedelta(days=1)
    seen, scores = set(), []
    for i, h in enumerate(WINDOWS_H):
        a = start + dt.timedelta(hours=h)
        b = start + dt.timedelta(hours=WINDOWS_H[i + 1]) if i + 1 < len(WINDOWS_H) else end
        for c in get("comments/search", subreddit=sub, after=int(a.timestamp()), before=int(b.timestamp()),
                     limit=100, sort="asc", fields="id,author,body"):
            if c["id"] not in seen and sentiment.usable(c.get("author"), c.get("body")):
                seen.add(c["id"])
                scores.append(sentiment.score(c["body"]))
    posts = get("posts/search", subreddit=sub, after=int(start.timestamp()), before=int(end.timestamp()),
                limit=100, sort="desc", fields="id,title,score")
    return scores, max(posts, key=lambda p: p.get("score") or 0, default=None)


def load_done(path):
    if not os.path.exists(path):
        return set()
    with open(path, encoding="utf-8") as f:
        return {(r["team"], r["date"]) for r in csv.DictReader(f)}


def main(end=None):
    last = dt.date.fromisoformat(end) if end else (dt.datetime.now(UTC) - dt.timedelta(hours=34)).date()
    first = dt.date.fromisoformat(SEASON_START)
    days = [first + dt.timedelta(days=i) for i in range((last - first).days + 1)]
    sp, tp = "data/sentiment.csv", "data/top_posts.csv"
    done = load_done(sp)
    jobs = [(t, d) for d in days for t in TEAMS if (t, d.isoformat()) not in done]
    new_s, new_t = not os.path.exists(sp), not os.path.exists(tp)
    with open(sp, "a", newline="", encoding="utf-8") as fs, open(tp, "a", newline="", encoding="utf-8") as ft:
        ws, wt = csv.writer(fs), csv.writer(ft)
        if new_s:
            ws.writerow(["team", "date", "n", "mean"])
        if new_t:
            wt.writerow(["team", "date", "score", "title", "id"])

        def run(job):
            team, day = job
            scores, top = fetch_day(team, day)
            with lock:
                if top:
                    wt.writerow([team, day, top.get("score"), top.get("title"), top["id"]])
                    ft.flush()
                mean = f"{sum(scores) / len(scores):.4f}" if scores else ""
                ws.writerow([team, day, len(scores), mean])
                fs.flush()

        with ThreadPoolExecutor(4) as ex:
            for i, _ in enumerate(ex.map(run, jobs), 1):
                if i % 50 == 0:
                    print(f"{i}/{len(jobs)}", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
