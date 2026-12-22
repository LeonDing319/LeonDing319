"""Recover what the token logs lost, using Claude Code's own prompt history.

Claude Code deletes old session logs, so two periods have no token records.
Its prompt history (~/.claude/history.jsonl) still lists every prompt with a
time. This script reads it and writes data/recovered.json with:

  prompt_days  every day a prompt was sent (a real record)
  estimated    tokens and cost per model for the two lost periods (an estimate)
  estimated_days  the same estimate, as tokens per lost day

How the estimate works: on both sides of a lost period there is a measured
period. Each gives two facts: how many tokens (and dollars) one prompt used on
average, and which model was in use on the day right next to the gap. A lost
day near the start of the gap is assumed to look like the period before it, a
day near the end like the period after it, and days in between are a blend.
Estimated use on a day = prompts sent that day x the blended rate.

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


def measured_per_day(data):
    """Measured Claude Code use: {day: {model: (tokens, cost)}}."""
    days = collections.defaultdict(dict)
    for day in data["contributions"]:
        for client in day["clients"]:
            if client["client"] == "claude":
                for model, use in client["models"].items():
                    days[day["date"]][model] = (use["tokens"], use["cost"])
    return days


def per_prompt(usage, prompts, period):
    """Average (tokens, cost) one prompt used over a measured period."""
    first, last = period
    sent = sum(n for day, n in prompts.items() if first <= day <= last)
    uses = [use for day, models in usage.items() if first <= day <= last for use in models.values()]
    return sum(u[0] for u in uses) / sent, sum(u[1] for u in uses) / sent


def model_shares(usage, day):
    """Which models were in use on one measured day, as shares of its tokens."""
    whole = sum(tokens for tokens, cost in usage[day].values())
    return {model: tokens / whole for model, (tokens, cost) in usage[day].items()}


if __name__ == "__main__":
    prompts = prompts_per_day()
    usage = measured_per_day(load())

    estimated = collections.defaultdict(lambda: [0.0, 0.0])   # model -> [tokens, cost]
    estimated_days = {}                                        # day -> tokens
    periods = []
    for lost, before, after in LOST:
        start, end = (datetime.date.fromisoformat(d) for d in lost)
        # (rate per prompt, models in use) on the day just before and just after the gap
        sides = [(per_prompt(usage, prompts, before), model_shares(usage, before[1])),
                 (per_prompt(usage, prompts, after), model_shares(usage, after[0]))]
        tokens_before = sum(use[0] for use in estimated.values())
        for i in range((end - start).days + 1):
            day = (start + datetime.timedelta(days=i)).isoformat()
            sent = prompts[day]
            w = i / (end - start).days   # 0 on the first lost day, 1 on the last
            if sent:
                estimated_days[day] = round(sent * ((1 - w) * sides[0][0][0] + w * sides[1][0][0]))
            for weight, (rate, shares) in zip((1 - w, w), sides):
                for model, share in shares.items():
                    estimated[model][0] += sent * weight * rate[0] * share
                    estimated[model][1] += sent * weight * rate[1] * share
        periods.append({
            "from": lost[0], "to": lost[1],
            "prompts": sum(n for day, n in prompts.items() if lost[0] <= day <= lost[1]),
            "estimated_tokens": round(sum(use[0] for use in estimated.values()) - tokens_before),
        })

    result = {
        "prompt_days": sorted(prompts),
        "estimated": {model: {"tokens": round(tokens), "cost": round(cost, 2)}
                      for model, (tokens, cost) in sorted(estimated.items())},
        "estimated_days": estimated_days,
        "lost_periods": periods,
    }
    RECOVERED.parent.mkdir(exist_ok=True)
    RECOVERED.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")

    print(f'{len(prompts)} prompt days')
    for p in periods:
        print(f'  {p["from"]} to {p["to"]}: {p["prompts"]} prompts, {p["estimated_tokens"] / 1e9:.2f}B estimated')
    for model, use in result["estimated"].items():
        print(f'  {model}: {use["tokens"] / 1e6:.0f}M, ${use["cost"]:.0f}')
