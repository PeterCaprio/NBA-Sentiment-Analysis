"""Arctic Shift monthly dumps -> data/sentiment.csv, data/top_posts.csv

python fetch_dump.py RC_2026-10.zst RC_2026-11.zst [RS_2026-10.zst RS_2026-11.zst]

Same sampling as fetch_sentiment.py. Pass every month in one run: a day is written only if
the comment files cover all of it.
"""
import csv
import datetime as dt
import json
import os
import re
import sys
from collections import defaultdict

import zstandard

import sentiment
from fetch_sentiment import WINDOWS_H
from teams import SEASON_START, TEAMS

SUBS = {v[1].lower(): k for k, v in TEAMS.items()}
WANTED = re.compile(rb'"subreddit"\s*:\s*"(?:' + "|".join(v[1] for v in TEAMS.values()).encode() + rb')"', re.I)
CREATED = re.compile(rb'"created_utc"\s*:\s*"?(\d+)')
PER_WINDOW = 100
CHUNK = 1 << 24


def day_and_window(ts):
    t = dt.datetime.fromtimestamp(int(ts), dt.timezone.utc) - dt.timedelta(hours=10)
    return t.date().isoformat(), max(i for i, h in enumerate(WINDOWS_H) if t.hour >= h)


def matches(path, span):
    """Yield objects from team subreddits; widen span to the file's first and last timestamp."""
    size, tail, first, seen = os.path.getsize(path), b"", True, 0
    with open(path, "rb") as f:
        r = zstandard.ZstdDecompressor(max_window_size=2 ** 31).stream_reader(f, read_across_frames=True)
        while True:
            chunk = r.read(CHUNK)
            buf = tail + chunk
            cut = buf.rfind(b"\n") + 1 if chunk else len(buf)
            block, tail = buf[:cut], buf[cut:]
            if block:
                m = CREATED.search(block)
                if m and first:
                    span[0], first = min(span[0], int(m[1])), False
                m = CREATED.search(block, block.rstrip().rfind(b"\n") + 1)
                if m:
                    span[1] = max(span[1], int(m[1]))
                pos = 0
                while m := WANTED.search(block, pos):
                    a = block.rfind(b"\n", 0, m.start()) + 1
                    b = block.find(b"\n", m.end())
                    pos = b if b >= 0 else len(block)
                    o = json.loads(block[a:pos])
                    if str(o.get("subreddit", "")).lower() in SUBS:
                        yield o
            seen += 1
            if seen % 200 == 0:
                print(f"{os.path.basename(path)} {f.tell() / size:.0%}", flush=True)
            if not chunk:
                return


def main(paths):
    counts, scores, top, span = defaultdict(int), defaultdict(list), {}, [float("inf"), 0]
    for path in sorted(paths):
        comments = os.path.basename(path).startswith("RC")
        for o in matches(path, span if comments else [float("inf"), 0]):
            team = SUBS[o["subreddit"].lower()]
            day, win = day_and_window(o["created_utc"])
            if day < SEASON_START:
                continue
            if comments:
                if counts[team, day, win] < PER_WINDOW and sentiment.usable(o.get("author"), o.get("body")):
                    counts[team, day, win] += 1
                    scores[team, day].append(sentiment.score(o["body"]))
            elif (o.get("score") or 0) > top.get((team, day), (0,))[0]:
                top[team, day] = (o["score"], o["title"], o["id"])

    def covered(day):
        a = dt.datetime.fromisoformat(day + "T10:00:00+00:00").timestamp()
        return span[0] <= a and a + 86400 <= span[1] + 60

    with open("data/sentiment.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["team", "date", "n", "mean"])
        rows = [(t, d, len(s), f"{sum(s) / len(s):.4f}") for (t, d), s in sorted(scores.items()) if covered(d)]
        w.writerows(rows)
    if top:
        with open("data/top_posts.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["team", "date", "score", "title", "id"])
            w.writerows((t, d, *p) for (t, d), p in sorted(top.items()) if covered(d))
    print(len(rows), "team-days")


if __name__ == "__main__":
    main(sys.argv[1:])
