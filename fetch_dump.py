"""Arctic Shift monthly dumps -> data/sentiment.csv, data/top_posts.csv

python fetch_dump.py RC_2026-10.zst RC_2026-11.zst [RS_2026-10.zst RS_2026-11.zst]

Same sampling as fetch_sentiment.py. The sampled comments are kept in data/cache/, so a dump can
be deleted once read, months can be added one at a time, and running with no files re-scores.
"""
import csv
import datetime as dt
import glob
import gzip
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
CACHE = "data/cache"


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


def extract(path):
    """Keep only the sampled team-subreddit rows of one dump, in data/cache/."""
    counts, rows, top, span = defaultdict(int), [], {}, [float("inf"), 0]
    comments = os.path.basename(path).startswith("RC")
    for o in matches(path, span):
        team = SUBS[o["subreddit"].lower()]
        day, win = day_and_window(o["created_utc"])
        if day < SEASON_START:
            continue
        if comments:
            if counts[team, day, win] < PER_WINDOW and sentiment.usable(o.get("author"), o.get("body")):
                counts[team, day, win] += 1
                rows.append([team, day, o["body"]])
        elif (o.get("score") or 0) > top.get((team, day), (0,))[0]:
            top[team, day] = (o["score"], o["title"], o["id"])
    os.makedirs(CACHE, exist_ok=True)
    out = os.path.join(CACHE, os.path.basename(path).removesuffix(".zst") + ".jsonl.gz")
    with gzip.open(out + ".tmp", "wt", encoding="utf-8") as f:
        for r in [span, *(rows if comments else ([t, d, *p] for (t, d), p in top.items()))]:
            f.write(json.dumps(r) + "\n")
    os.replace(out + ".tmp", out)


def cached(kind):
    for path in sorted(glob.glob(os.path.join(CACHE, kind + "_*.jsonl.gz"))):
        with gzip.open(path, "rt", encoding="utf-8") as f:
            yield json.loads(next(f)), map(json.loads, f)


def main(paths):
    for path in paths:
        extract(path)

    scores, top, spans = defaultdict(list), {}, []
    for span, rows in cached("RC"):
        if spans and span[0] - spans[-1][1] <= 600:
            spans[-1][1] = max(spans[-1][1], span[1])
        else:
            spans.append(span)
        for team, day, body in rows:
            scores[team, day].append(sentiment.score(body))
    for _, rows in cached("RS"):
        for team, day, *post in rows:
            if post[0] > top.get((team, day), (0,))[0]:
                top[team, day] = post

    def covered(day):
        a = dt.datetime.fromisoformat(day + "T10:00:00+00:00").timestamp()
        return any(lo <= a and a + 86400 <= hi + 60 for lo, hi in spans)

    rows = [(t, d, len(s), f"{sum(s) / len(s):.4f}") for (t, d), s in sorted(scores.items()) if covered(d)]
    if not rows:
        raise SystemExit("no complete days found; data/sentiment.csv left as it was")
    with open("data/sentiment.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["team", "date", "n", "mean"])
        w.writerows(rows)
    if top:
        with open("data/top_posts.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["team", "date", "score", "title", "id"])
            w.writerows((t, d, *p) for (t, d), p in sorted(top.items()) if covered(d))
    print(len(rows), "team-days")


if __name__ == "__main__":
    main(sys.argv[1:])
