"""data/*.csv -> index.html"""
import csv
import datetime as dt
import json
import os
import statistics as st

from teams import TEAMS

MIN_N = 15        # comments needed for a day to count
SWING_SD = 2.0    # league-wide SDs for a swing
MAX_SWINGS = 3
GAP_DAYS = 6


def read(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def smooth(vals, k=1):
    out = []
    for i in range(len(vals)):
        w = [v for v in vals[max(0, i - k):i + k + 1] if v is not None]
        out.append(sum(w) / len(w) if w else None)
    return out


def deltas(vals, k=3):
    """mean of the k days from i on, minus mean of the k days before i"""
    out = [None] * len(vals)
    for i in range(k, len(vals) - 1):
        a = [v for v in vals[i - k:i] if v is not None]
        b = [v for v in vals[i:i + k] if v is not None]
        if len(a) >= 2 and len(b) >= 2:
            out[i] = sum(b) / len(b) - sum(a) / len(a)
    return out


def pick_swings(d, sd):
    picked = []
    for i in sorted((i for i, v in enumerate(d) if v is not None), key=lambda i: -abs(d[i])):
        if abs(d[i]) < SWING_SD * sd or len(picked) == MAX_SWINGS:
            break
        if all(abs(i - j) >= GAP_DAYS for j in picked):
            picked.append(i)
    return sorted(picked)


def game_label(g):
    return f"{g['r']} {g['pf']}–{g['pa']} {'vs' if g['home'] else '@'} {g['opp']}"


def reason(i, delta, dates, games, events):
    """Closest listed event; otherwise the most lopsided game pointing the same way."""
    near = [e for e in events if abs((dt.date.fromisoformat(e["date"]) - dt.date.fromisoformat(dates[i])).days) <= 1]
    if near:
        e = min(near, key=lambda e: abs(dates.index(e["date"]) - i) if e["date"] in dates else 9)
        return e["label"], e["source"]
    want = "W" if delta > 0 else "L"
    gs = [g for g in games if g["r"] == want and -1 <= dates.index(g["d"]) - i <= 1]
    if gs:
        return game_label(max(gs, key=lambda g: abs(g["pf"] - g["pa"]))), None
    return None, None


def assemble(sent, games, events, posts):
    have = sorted({r["date"] for r in sent})
    first = dt.date.fromisoformat(have[0])
    n_days = (dt.date.fromisoformat(have[-1]) - first).days + 1
    dates = [(first + dt.timedelta(days=i)).isoformat() for i in range(n_days)]
    by = {(r["team"], r["date"]): r for r in sent}
    top = {(p["team"], p["date"]): p for p in posts}
    teams, all_d = {}, []
    for t, (name, sub, conf) in TEAMS.items():
        raw = []
        for d in dates:
            r = by.get((t, d))
            raw.append(float(r["mean"]) if r and r["mean"] and int(r["n"]) >= MIN_N else None)
        gl, w, l = [], 0, 0
        for g in games:
            if t in (g["home"], g["away"]):
                home = g["home"] == t
                pf, pa = int(g["home_pts"]), int(g["away_pts"])
                if not home:
                    pf, pa = pa, pf
                w, l = w + (pf > pa), l + (pf < pa)
                if g["date"] not in dates:
                    continue
                gl.append({"d": g["date"], "r": "W" if pf > pa else "L", "pf": pf, "pa": pa,
                           "opp": g["away"] if home else g["home"], "home": home})
        dl = deltas(raw)
        all_d += [v for v in dl if v is not None]
        teams[t] = {"name": name, "sub": sub, "conf": conf, "raw": raw, "line": smooth(raw), "games": gl, "w": w, "l": l, "_d": dl,
                    "n": [int(by[(t, d)]["n"]) if (t, d) in by else 0 for d in dates]}
    sd = st.pstdev(all_d) if len(all_d) > 1 else 1
    for t, T in teams.items():
        dl = T.pop("_d")
        evs = [e for e in events if e["team"] == t]
        T["swings"] = []
        for i in pick_swings(dl, sd):
            label, src = reason(i, dl[i], dates, T["games"], evs)
            p = top.get((t, dates[i]))
            T["swings"].append({"i": i, "delta": round(dl[i], 3), "label": label, "src": src,
                                "post": p and {"title": p["title"], "id": p["id"]}})
        T["raw"] = [v if v is None else round(v, 3) for v in T["raw"]]
        T["line"] = [v if v is None else round(v, 3) for v in T["line"]]
    return {"dates": dates, "teams": teams}


def main():
    sent = read("data/sentiment.csv")
    if not sent:
        raise SystemExit("data/sentiment.csv is missing or empty")
    data = assemble(sent, read("data/games.csv"), read("data/events.csv"), read("data/top_posts.csv"))
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    with open("template.html", encoding="utf-8") as f:
        html = f.read().replace("/*DATA*/null", blob)
    with open("index.html", "w", encoding="utf-8") as f:
        f.write(html)
    print(len(data["dates"]), "days;", sum(len(t["swings"]) for t in data["teams"].values()), "swings")


if __name__ == "__main__":
    main()
