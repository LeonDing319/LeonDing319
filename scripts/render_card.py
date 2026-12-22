"""Draw the "Vibe Coding" card for the GitHub profile.

Reads public usage numbers from Tokscale, then writes two SVG files
(dark and light). The middle of the card is a picture slot: put your own
image at assets/cover.png (or .jpg, 1960 x 700) and it is placed there.
Without an image the slot is left out.

Some token logs were lost. data/recovered.json (made by recover_history.py)
adds back the days that had prompts, and an estimate of the lost use per
model. Any number that includes an estimate is marked with "~" or "est.".

Run:  python3 scripts/render_card.py
"""
import base64
import datetime
import json
import pathlib
import re
import sys
import urllib.request

USER = "LeonDing319"
API = f"https://tokscale.ai/api/users/{USER}"
ROOT = pathlib.Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
RECOVERED = ROOT / "data" / "recovered.json"

# Layout, in SVG units. The card is 980 wide; the picture slot is 980 x 350 (2.8 : 1).
W, PAD = 980, 24
HEAD_H = 46      # title row
KPI_END = 114    # bottom of the four big numbers
PIC_H = 350      # picture slot
ROW_H = 26       # one model row
BAR_X, BAR_W = 408, 396

THEMES = {
    "dark": dict(bg="#0d1117", border="#30363d", line="#21262d", text="#e6edf3", sub="#8b949e",
                 dim="#6e7681", accent="#58a6ff", track="#161b22", bar="#94a3b8"),
    "light": dict(bg="#ffffff", border="#d0d7de", line="#eaeef2", text="#1f2328", sub="#57606a",
                  dim="#8c959f", accent="#0969da", track="#f1f5f9", bar="#334155"),
}
SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, monospace"


def style(c):
    """Text styles, one class per kind of text on the card."""
    return f"""
    text {{ fill: {c["text"]}; }}
    .title {{ font-size: 14px; font-weight: 600; letter-spacing: -0.01em; }}
    .mono {{ font-family: {MONO}; font-size: 11px; fill: {c["sub"]}; }}
    .label {{ font-family: {MONO}; font-size: 10px; letter-spacing: 0.06em; fill: {c["sub"]}; }}
    .kpi {{ font-family: {MONO}; font-size: 22px; font-weight: 600; letter-spacing: -0.02em; }}
    .kpi-sub {{ font-family: {MONO}; font-size: 12px; font-weight: 400; fill: {c["dim"]}; }}
    .axis {{ font-family: {MONO}; font-size: 10px; fill: {c["dim"]}; }}
    .idx {{ font-family: {MONO}; font-size: 11px; fill: {c["dim"]}; }}
    .model {{ font-size: 12.5px; font-weight: 500; }}
    .num {{ font-family: {MONO}; font-size: 11.5px; fill: {c["sub"]}; }}
    .cost {{ font-family: {MONO}; font-size: 12px; font-weight: 600; }}
    """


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


def picture():
    """The user's own image as text that can sit inside the SVG, or None."""
    for name, kind in (("cover.png", "png"), ("cover.jpg", "jpeg")):
        file = ASSETS / name
        if file.exists():
            return f"data:image/{kind};base64," + base64.b64encode(file.read_bytes()).decode()
    return None


def render(n, c):
    """Build the SVG text for one theme. n = numbers, c = colors."""
    image = picture()
    list_y = KPI_END + (PIC_H if image else 0)   # no picture yet: the card is simply shorter
    height = list_y + 46 + ROW_H * len(n["top"])
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{height}" viewBox="0 0 {W} {height}" '
        f'font-family="{SANS}" role="img" aria-label="Vibe Coding: about {short(n["tokens"] + n["est_tokens"])} tokens '
        f'({short(n["est_tokens"])} of them estimated), '
        f'{money(n["cost"] + n["est_cost"])} estimated cost, {n["active"]} active days">',
        f'<style>{style(c)}</style>',
        f'<defs><clipPath id="slot"><rect x="1" y="{KPI_END}" width="{W - 2}" height="{PIC_H}"/></clipPath></defs>',
        f'<rect x="0.5" y="0.5" width="{W - 1}" height="{height - 1}" rx="6" fill="{c["bg"]}" stroke="{c["border"]}"/>',
        # title row
        f'<text x="{PAD}" y="29" class="title">Vibe Coding</text>',
        f'<text x="116" y="29" class="mono">·  {n["start"]} — {n["end"]}</text>',
        f'<text x="{W - PAD}" y="29" text-anchor="end" class="mono">Peak '
        f'<tspan fill="{c["accent"]}" font-weight="600">{short(n["peak"])}</tspan> ({n["peak_day"]})</text>',
        f'<line x1="0" y1="{HEAD_H}" x2="{W}" y2="{HEAD_H}" stroke="{c["line"]}"/>',
    ]

    # four big numbers
    cells = [("TOKENS", "~" + short(n["tokens"] + n["est_tokens"]), f' ({short(n["est_tokens"])} est.)'),
             ("EST. COST", "~" + money(n["cost"] + n["est_cost"]), f' ({money(n["est_cost"])} est.)'),
             ("ACTIVE DAYS", str(n["active"]), f' / {n["span"]}'), ("LONGEST STREAK", f'{n["streak"]}d', "")]
    for i, (label, value, extra) in enumerate(cells):
        x = i * W / 4
        if i:
            out.append(f'<line x1="{x:g}" y1="{HEAD_H}" x2="{x:g}" y2="{KPI_END}" stroke="{c["line"]}"/>')
        extra = f'<tspan class="kpi-sub">{extra}</tspan>' if extra else ""
        out.append(f'<text x="{x + PAD:g}" y="68" class="label">{label}</text>')
        out.append(f'<text x="{x + PAD:g}" y="96" class="kpi">{value}{extra}</text>')
    out.append(f'<line x1="0" y1="{KPI_END}" x2="{W}" y2="{KPI_END}" stroke="{c["line"]}"/>')

    # picture slot
    if image:
        out.append(f'<image href="{image}" x="0" y="{KPI_END}" width="{W}" height="{PIC_H}" '
                   f'preserveAspectRatio="xMidYMid slice" clip-path="url(#slot)"/>')
        out.append(f'<line x1="0" y1="{list_y}" x2="{W}" y2="{list_y}" stroke="{c["line"]}"/>')

    # model list: name, tokens, bar, share, cost
    head_y = list_y + 24
    out.append(f'<text x="{PAD}" y="{head_y}" class="label">TOP {len(n["top"])} MODELS</text>')
    out.append(f'<text x="382" y="{head_y}" text-anchor="end" class="axis">TOKENS</text>')
    out.append(f'<text x="876" y="{head_y}" text-anchor="end" class="axis">SHARE</text>')
    out.append(f'<text x="{W - PAD}" y="{head_y}" text-anchor="end" class="axis">EST. COST</text>')
    biggest = n["top"][0][1]["cost"]
    for i, (name, m) in enumerate(n["top"]):
        y = head_y + ROW_H * (i + 1)
        out.append(f'<text x="{PAD}" y="{y}" class="idx">{i + 1}</text>')
        out.append(f'<text x="44" y="{y}" class="model">{name}</text>')
        mark = "~" if m["est"] else ""   # this row includes estimated use
        out.append(f'<text x="382" y="{y}" text-anchor="end" class="num">{mark}{short(m["tokens"])}</text>')
        out.append(f'<rect x="{BAR_X}" y="{y - 8}" width="{BAR_W}" height="6" rx="2" fill="{c["track"]}"/>')
        out.append(f'<rect x="{BAR_X}" y="{y - 8}" width="{max(3, BAR_W * m["cost"] / biggest):.1f}" height="6" rx="2" '
                   f'fill="{c["bar"]}" opacity="{1 - i * 0.14:.2f}"/>')
        out.append(f'<text x="876" y="{y}" text-anchor="end" class="num">{m["cost"] / (n["cost"] + n["est_cost"]):.1%}</text>')
        out.append(f'<text x="{W - PAD}" y="{y}" text-anchor="end" class="cost">{mark}{money(m["cost"])}</text>')
    out.append("</svg>")
    return "\n".join(out)


if __name__ == "__main__":
    n = numbers(load(sys.argv[1] if len(sys.argv) > 1 else None))
    ASSETS.mkdir(exist_ok=True)
    for theme, colors in THEMES.items():
        (ASSETS / f"vibe-coding-{theme}.svg").write_text(render(n, colors), encoding="utf-8")
    print(f'{short(n["tokens"])} measured + {short(n["est_tokens"])} estimated tokens, '
          f'{money(n["cost"])} + {money(n["est_cost"])}, '
          f'{n["active"]}/{n["span"]} days, streak {n["streak"]}d')
    for name, m in n["top"]:
        print(f'  {name}: {short(m["tokens"])}, {money(m["cost"])}')
