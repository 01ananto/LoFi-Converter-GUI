# 𝕏-Bot — Tesla News Curator

Automated Tesla news bot for [@01Ananto](https://x.com/01Ananto). Every 30 minutes it scans X, priority accounts, X News, and the [Whole Mars blog](https://wholemars.net/), picks only the important stuff, and posts a human-sounding quote tweet or original post in your voice.

## What it monitors

| Source | Handles / feeds |
|--------|-----------------|
| Priority X accounts | `@wholemars`, `@DirtyTesLa`, `@ChuckCook`, `@Tesla`, `@elonmusk` |
| Watch list | `@aidrivrr`, `@teslaownersSV`, `@SDembraski` |
| X search | Tesla, Cybercab, FSD, Optimus, Robotaxi, software updates |
| X News | Trending Tesla stories |
| Blog | [wholemars.net/feed](https://wholemars.net/feed/) |

## How it decides what to post

- Scores posts on engagement, recency, source trust, and keyword relevance
- Filters spam, giveaways, and low-signal noise
- Only posts if score is above threshold (default: 62)
- Max **1 post per run** so your feed stays human
- Waits at least **25 minutes** between posts
- Uses hashtags like `#Tesla #FSD #Cybercab #TSLA` for reach

## Setup

### 1. X Developer credentials

Create a project at [developer.x.com](https://developer.x.com/) with **Read and Write** permissions.

Add these GitHub repo secrets:

| Secret | Description |
|--------|-------------|
| `X_API_KEY` | API Key (Consumer Key) |
| `X_API_SECRET` | API Secret |
| `X_ACCESS_TOKEN` | Access Token |
| `X_ACCESS_TOKEN_SECRET` | Access Token Secret |
| `X_BEARER_TOKEN` | Bearer Token |
| `OPENAI_API_KEY` | For opinion generation |

### 2. Optional repo variables

| Variable | Default | Purpose |
|----------|---------|---------|
| `X_BOT_DRY_RUN` | `false` | Set `true` to test without posting |
| `X_BOT_MIN_SCORE` | `62` | Raise to post less often |

### 3. Local testing

```bash
cd bots/x-bot
cp .env.example .env
# Fill in credentials
pip install -r requirements.txt
DRY_RUN=true python run.py
```

## Schedule

GitHub Actions runs every **30 minutes** via `.github/workflows/x-bot.yml`.

## Voice

The bot writes like you — casual Tesla owner energy, short punchy takes, a bit more informative when the news is big. It quote-tweets the original when possible so you get engagement on viral posts.

## Files

```
bots/x-bot/
├── run.py          # Main entry point
├── fetcher.py      # X + RSS ingestion
├── scorer.py       # Viral/importance scoring
├── generator.py    # LLM opinion in your voice
├── poster.py       # X posting with human gaps
├── state.py        # Dedup + rate limiting
├── config.yaml     # Sources, keywords, voice
└── data/state.json # Posted ID tracking
```

## Tweaking

Edit `config.yaml` to:

- Add/remove watched accounts
- Change score threshold or hashtags
- Adjust voice notes
- Update search queries

---

**Note:** GitHub Actions free tier allows scheduled workflows, but high-frequency cron on private repos may need a paid plan. For 24/7 hosting, you can also run `python run.py` on a VPS with cron `*/30 * * * *`.
