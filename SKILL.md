---
name: livestream-review-agent
description: Turn livestream session data (GMV, viewers, orders, ad spend) into an operations review report with metrics, findings, and next actions. Use when the user wants a 复盘 of livestream sessions from a CSV, or wants to review livestream performance (conversion rate, peak day, best/worst sessions, ad ROI).
---

# Livestream Review Agent

Turn a CSV of livestream sessions into a Markdown operations review report:
core metrics, key findings, and recommended next actions. The review method
comes from real women's-apparel livestream operations practice (Douyin and
Video Channels, two rooms). Pure Python standard library, no dependencies,
Python 3.9+.

## Run it

```bash
# Default: reads data/sample_sessions.csv, writes report.md
python3 main.py

# Specify input and output
python3 main.py --input sessions.csv --output report.md

# Add a note to the report (for example, to mark data as synthetic)
python3 main.py --input sessions.csv --output report.md --note "数据为合成示例数据，仅用于演示。"

# Add an LLM-written narrative section (optional, needs an API key)
OPENAI_API_KEY=sk-... python3 main.py --llm
```

## Input CSV

Columns: `date, start_time, duration_hours, gmv, viewers, orders, ad_spend`.
Lines starting with `#` are comments and skipped. A row may leave
`ad_spend` empty when the session had no ad spend.

Example:

```csv
date,start_time,duration_hours,gmv,viewers,orders,ad_spend
2026-02-01,19:00,5,21450.00,9850,268,1200.00
2026-02-02,19:30,5,19870.00,10230,241,
```

## What the report contains

- Core metrics: total GMV, average GMV per session, total viewers, total
  orders, overall conversion rate (orders / viewers), total hours, GMV per
  hour, total ad spend, ad ROI.
- Key findings: best / worst session, highest / lowest conversion session,
  peak day.
- Rule-based next actions, for example: write the best session's
  product picks and script into the opening SOP, review the worst session's
  products and time slot, and compare ad-driven sessions with organic ones.

## LLM narrative (optional)

With `--llm`, the tool makes one chat-completions call and adds a short
natural-language review section. It needs `OPENAI_API_KEY`. Any
OpenAI-compatible endpoint works via `OPENAI_BASE_URL` (default
`https://api.openai.com/v1`); the model defaults to `gpt-4o-mini` and can be
changed with `OPENAI_MODEL` or `--model`. Without a key, `--llm` is skipped
and the report notes that; metrics and rule-based findings are unaffected.
The LLM only narrates the computed numbers, it never does the math.

## Honest limits

- Ad ROI is a rough figure: its numerator is total GMV including organic
  traffic, so use it only for trend comparison. Real attributed ROI comes
  from the ad platform's own backend.
- All data in `data/sample_sessions.csv` is synthetic example data for
  demonstration only. It contains no real business figures.
- Do not present the sample numbers as the user's real performance.

## Tests

```bash
python3 -m unittest
```
