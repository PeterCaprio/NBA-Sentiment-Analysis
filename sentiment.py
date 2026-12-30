"""VADER with NBA-subreddit slang. Scores are -1..1."""
import re

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

SLANG = {
    # hype words VADER reads as negative or does not know
    "killer": 2.0, "nasty": 2.0, "filthy": 2.0, "sick": 1.8, "insane": 1.5, "crazy": 0.5,
    "beast": 2.2, "dawg": 1.8, "goat": 3.0, "clutch": 2.5, "cooking": 1.8, "cooked": -2.0,
    "swish": 1.5, "lfg": 3.0, "letsgo": 2.5, "w": 1.5, "dub": 2.0, "bucket": 1.2,
    # complaints VADER does not know
    "ass": -2.0, "trash": -2.5, "washed": -2.3, "brick": -1.8, "bricks": -1.8, "robbed": -2.3,
    "rigged": -2.5, "soft": -1.5, "bum": -2.2, "bums": -2.2, "fraud": -2.4, "frauds": -2.4,
    "choke": -2.2, "choked": -2.3, "turnover": -1.2, "turnovers": -1.4, "tank": -1.0,
    "blowout": -0.5, "injury": -1.8, "injured": -1.8,
    # neutral basketball vocabulary
    "block": 0.4, "blocked": 0.2, "blocks": 0.4, "steal": 0.6, "steals": 0.6, "shot": 0.0,
    "shoot": 0.0, "shooting": 0.0, "defense": 0.0, "defensive": 0.0, "offensive": 0.0,
    "foul": -0.4, "fouls": -0.4, "foul trouble": 0.0, "attack": 0.0, "attacking": 0.3,
    "fire": 0.0, "fight": 0.5, "lead": 0.3, "play": 0.0, "playing": 0.0, "played": 0.0,
    "free": 0.0, "miss": -0.8, "missed": -0.8, "magic": 0.0, "heat": 0.0, "thunder": 0.0,
    "god": 0.0, "dead": -1.0, "kings": 0.0, "hornets": 0.0, "trade": 0.0,
}
PHRASES = [
    (re.compile(r"\blet'?s\s+go+\b", re.I), "letsgo"),
    (re.compile(r"\bis\s+him\b|\bthat\s+boy\s+nice\b", re.I), "is great"),
    (re.compile(r"\bfire\s+(the\s+)?(coach|gm|him|everyone)\b", re.I), "terrible coach"),
    (re.compile(r"https?://\S+"), ""),
]
BOTS = {"automoderator", "[deleted]", "nba-mod", "nbagamethread-bot"}

_vader = SentimentIntensityAnalyzer()
_vader.lexicon.update(SLANG)


def usable(author, body):
    a = (author or "").lower()
    b = (body or "").strip()
    return bool(b) and b not in ("[deleted]", "[removed]") and a not in BOTS and not a.endswith("bot")


def score(text):
    for rx, sub in PHRASES:
        text = rx.sub(sub, text)
    return _vader.polarity_scores(text[:1500])["compound"]
