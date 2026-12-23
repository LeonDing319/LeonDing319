"""The usage numbers behind the card: where they come from and how they are added up.

Public numbers come from Tokscale. Some token logs were lost: data/recovered.json
(made by recover_history.py) adds back the days that had prompts, and an estimate
of the lost use per model.
"""
import datetime
import json
import pathlib
import re
import urllib.request

USER = "LeonDing319"
API = f"https://tokscale.ai/api/users/{USER}"
ROOT = pathlib.Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
RECOVERED = ROOT / "data" / "recovered.json"


def load(path=None):
    """Get the usage data: from a local file if given, else from Tokscale."""
    if path:
        return json.loads(pathlib.Path(path).read_text())
    request = urllib.request.Request(API, headers={"User-Agent": "profile-card"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def short(n):
    """5510000000 -> '5.51B', 91200000 -> '91.2M', 418000000 -> '418M'."""
    for size, unit in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if n >= size:
            x = n / size
            return (f"{x:.2f}" if x < 10 else f"{x:.1f}".removesuffix(".0")) + unit
    return str(int(n))


def money(n):
    """3647.6 -> '$3.6K', 597.2 -> '$597'."""
    return f"${n / 1000:.1f}K" if n >= 1000 else f"${n:.0f}"


def nice_name(model):
    """'claude-4-5-opus-high-thinking' and 'claude-opus-4-5' -> 'Claude Opus 4.5'."""
    words = [w for w in re.split(r"[-_]", model.lower())
             if w not in ("high", "xhigh", "max", "medium", "low", "thinking", "preview", "instruct")]
    if words[0] == "claude":
        family = next((w for w in words if w.isalpha() and w != "claude"), "")
        version = ".".join(w for w in words if w.isdigit() and len(w) < 3)
        return f"Claude {family.title()} {version}".strip()
    if words[0] == "gpt":
        return "GPT-" + " ".join(w.title() for w in words[1:])
    return " ".join(w.title() for w in words)


def numbers(data):
    """Everything the card shows, worked out from the raw data."""
    recovered = json.loads(RECOVERED.read_text())
    days = [d for d in data["contributions"] if d["totals"]["tokens"] > 0]
    # active = a day with measured tokens, or a day with prompts in the history
    dates = sorted({datetime.date.fromisoformat(d["date"]) for d in days}
                   | {datetime.date.fromisoformat(d) for d in recovered["prompt_days"]})
    streak = run = 1
    for a, b in zip(dates, dates[1:]):
        run = run + 1 if (b - a).days == 1 else 1
        streak = max(streak, run)
    peak = max(days, key=lambda d: d["totals"]["tokens"])

    models = {}  # same model under different labels is added together
    for m in data["modelUsage"]:
        row = models.setdefault(nice_name(m["model"]), {"tokens": 0, "cost": 0.0, "est": False})
        row["tokens"] += m["tokens"]
        row["cost"] += m["cost"]
    for model, use in recovered["estimated"].items():   # the lost periods, estimated
        row = models.setdefault(nice_name(model), {"tokens": 0, "cost": 0.0, "est": False})
        row["tokens"] += use["tokens"]
        row["cost"] += use["cost"]
        row["est"] = True
    top = sorted(models.items(), key=lambda kv: -kv[1]["cost"])[:5]

    return dict(
        tokens=data["stats"]["totalTokens"], cost=data["stats"]["totalCost"],
        est_tokens=sum(use["tokens"] for use in recovered["estimated"].values()),
        est_cost=sum(use["cost"] for use in recovered["estimated"].values()),
        start=dates[0], end=dates[-1], active=len(dates),
        span=(dates[-1] - dates[0]).days + 1, streak=streak,
        peak=peak["totals"]["tokens"],
        peak_day=datetime.date.fromisoformat(peak["date"]).strftime("%b %-d"),
        top=top,
    )
