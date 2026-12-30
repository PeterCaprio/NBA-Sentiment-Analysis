# NBA-Sentiment-Analysis

```bash
pip install -r requirements.txt
python fetch_games.py
python fetch_dump.py RC_2026-10.zst RC_2026-11.zst
python build.py
```

| File | |
|---|---|
| `index.html` | charts, written by `build.py` |
| `data/sentiment.csv` | daily mean per subreddit |
| `data/games.csv` | results (ESPN) |
| `data/events.csv` | swing labels, hand-edited |
| `sentiment.py` | VADER + NBA slang |
| `fetch_dump.py` | comments from monthly dumps: [2026-10](https://academictorrents.com/details/cad23a4958be1af511a0f85d7cdb6b5ff50ea972), [2026-11](https://academictorrents.com/details/829bcf9103f6453b9990da01ca48319c79b8c5af) |
| `fetch_sentiment.py` | comments from the Arctic Shift API (down since Dec 2026) |
