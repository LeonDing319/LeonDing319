"""Recover what the token logs lost, using Claude Code's own prompt history.

Claude Code deletes old session logs, so two periods have no token records.
Its prompt history (~/.claude/history.jsonl) still lists every prompt with a
time. This script reads it and writes data/recovered.json with:

  prompt_days       every day a prompt was sent (a real record)
  estimated_tokens  tokens for the two lost periods (an estimate):
                    prompts sent in the lost period, times the tokens per
                    prompt measured just before and just after it

Run it on the laptop:  python3 scripts/recover_history.py
"""
import collections
import datetime
import json
import pathlib

from render_card import RECOVERED, load

HISTORY = pathlib.Path.home() / ".claude" / "history.jsonl"

# Each row: the lost period, the measured period before it, the measured period after it.
LOST = [
    (("2026-05-26", "2026-07-30"), ("2026-05-01", "2026-05-25"), ("2026-07-31", "2026-08-31")),
    (("2026-09-01", "2026-11-21"), ("2026-07-31", "2026-08-31"), ("2026-11-22", "2026-11-30")),
]


def prompts_per_day():
    """Count the prompts sent on each day, from the prompt history file."""
    days = collections.Counter()
    for line in HISTORY.open(encoding="utf-8", errors="ignore"):
        try:
            stamp = json.loads(line)["timestamp"]   # milliseconds
        except (ValueError, KeyError):
            continue
        days[datetime.date.fromtimestamp(stamp / 1000).isoformat()] += 1
    return days


def claude_tokens_per_day(data):
    """Add up the measured Claude Code tokens on each day."""
    days = collections.Counter()
    for day in data["contributions"]:
        for client in day["clients"]:
            if client["client"] == "claude":
                days[day["date"]] += sum(client["tokens"].values())
    return days


def total(days, period):
    """Sum a per-day count over a period, both ends included."""
    first, last = period
    return sum(n for day, n in days.items() if first <= day <= last)


if __name__ == "__main__":
    prompts = prompts_per_day()
    tokens = claude_tokens_per_day(load())

    periods = []
    for lost, before, after in LOST:
        rates = [total(tokens, p) / total(prompts, p) for p in (before, after)]
        per_prompt = sum(rates) / 2
        periods.append({
            "from": lost[0], "to": lost[1],
            "prompts": total(prompts, lost),
            "tokens_per_prompt": round(per_prompt),
            "estimated_tokens": round(total(prompts, lost) * per_prompt),
        })

    result = {
        "prompt_days": sorted(prompts),
        "estimated_tokens": sum(p["estimated_tokens"] for p in periods),
        "lost_periods": periods,
    }
    RECOVERED.parent.mkdir(exist_ok=True)
    RECOVERED.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")

    print(f'{len(prompts)} prompt days, {result["estimated_tokens"] / 1e9:.2f}B tokens estimated')
    for p in periods:
        print(f'  {p["from"]} to {p["to"]}: {p["prompts"]} prompts x {p["tokens_per_prompt"]:,} = {p["estimated_tokens"] / 1e9:.2f}B')
