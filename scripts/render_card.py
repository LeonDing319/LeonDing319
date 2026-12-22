"""Draw the "Vibe Coding" card for the GitHub profile.

Reads public usage numbers from Tokscale, then writes two SVG files
(dark and light). The middle of the card is a picture slot: put your own
image at assets/cover.png (or .jpg, 1680 x 600) and it is placed there.
Without an image the slot is left out.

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

# Card size in SVG units. The picture slot is 840 x 300 (ratio 2.8 : 1).
W, PAD = 840, 24
HEAD_H, KPI_H, PIC_H, ROW_H = 46, 70, 300, 27

THEMES = {
    "dark": dict(bg="#0d1117", line="#21262d", text="#e6edf3", sub="#8b949e",
                 accent="#58a6ff", track="#161b22", bar="#58a6ff"),
    "light": dict(bg="#ffffff", line="#d8dee4", text="#1f2328", sub="#656d76",
                  accent="#0969da", track="#eff2f5", bar="#0969da"),
}
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"


def load(path=None):
    """Get the usage data: from a local file if given, else from Tokscale."""
    if path:
        return json.loads(pathlib.Path(path).read_text())
    request = urllib.request.Request(API, headers={"User-Agent": "profile-card"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def short(n):
    """3744748169 -> '3.74B', 81200000 -> '81.2M'."""
    for size, unit in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if n >= size:
            x = n / size   # always three digits: 5.50, 81.2, 418
            return (f"{x:.2f}" if x < 10 else f"{x:.1f}" if x < 100 else f"{x:.0f}") + unit
    return str(int(n))


def money(n):
    """1999.9 -> '$2.00K', 597 -> '$597'."""
    return f"${n / 1000:.2f}K" if n >= 1000 else f"${n:.3g}"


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
    days = [d for d in data["contributions"] if d["totals"]["tokens"] > 0]
    dates = sorted(datetime.date.fromisoformat(d["date"]) for d in days)
    streak = run = 1
    for a, b in zip(dates, dates[1:]):
        run = run + 1 if (b - a).days == 1 else 1
        streak = max(streak, run)
    peak = max(days, key=lambda d: d["totals"]["tokens"])

    models = {}  # same model under different labels is added together
    for m in data["modelUsage"]:
        row = models.setdefault(nice_name(m["model"]), {"tokens": 0, "cost": 0.0})
        row["tokens"] += m["tokens"]
        row["cost"] += m["cost"]
    top = sorted(models.items(), key=lambda kv: -kv[1]["cost"])[:5]

    return dict(
        tokens=data["stats"]["totalTokens"], cost=data["stats"]["totalCost"],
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
    pic_y = HEAD_H + KPI_H
    list_y = pic_y + (PIC_H if image else 0)   # no picture yet: the card is simply shorter
    height = list_y + 44 + ROW_H * len(n["top"]) + 14
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height}" width="{W}" height="{height}" role="img" '
        f'aria-label="Vibe Coding: {short(n["tokens"])} tokens, {money(n["cost"])} estimated cost, {n["active"]} active days">',
        f'<defs><clipPath id="slot"><rect x="0" y="{pic_y}" width="{W}" height="{PIC_H}"/></clipPath></defs>',
        f'<rect x="0.5" y="0.5" width="{W - 1}" height="{height - 1}" rx="8" fill="{c["bg"]}" stroke="{c["line"]}"/>',
        # header
        f'<text x="{PAD}" y="29" font-family="{SANS}" font-size="15" font-weight="600" fill="{c["text"]}">Vibe Coding</text>',
        f'<text x="{PAD + 100}" y="29" font-family="{MONO}" font-size="11.5" fill="{c["sub"]}">· {n["start"]} — {n["end"]}</text>',
        f'<text x="{W - PAD}" y="29" text-anchor="end" font-family="{MONO}" font-size="11.5" fill="{c["sub"]}">Peak '
        f'<tspan fill="{c["accent"]}" font-weight="600">{short(n["peak"])}</tspan> ({n["peak_day"]})</text>',
        f'<line x1="0" y1="{HEAD_H}" x2="{W}" y2="{HEAD_H}" stroke="{c["line"]}"/>',
    ]

    # four numbers in a row
    cells = [("TOKENS", short(n["tokens"]), ""), ("EST. COST", money(n["cost"]), ""),
             ("ACTIVE DAYS", str(n["active"]), f' / {n["span"]}'), ("LONGEST STREAK", f'{n["streak"]}d', "")]
    cell_w = W / 4
    for i, (label, value, extra) in enumerate(cells):
        x = i * cell_w + PAD
        if i:
            out.append(f'<line x1="{i * cell_w}" y1="{HEAD_H}" x2="{i * cell_w}" y2="{pic_y}" stroke="{c["line"]}"/>')
        out.append(f'<text x="{x}" y="{HEAD_H + 25}" font-family="{MONO}" font-size="10.5" letter-spacing="0.8" fill="{c["sub"]}">{label}</text>')
        out.append(f'<text x="{x}" y="{HEAD_H + 53}" font-family="{MONO}" font-size="23" font-weight="700" fill="{c["text"]}">{value}'
                   f'<tspan font-size="12" font-weight="400" fill="{c["sub"]}">{extra}</tspan></text>')
    out.append(f'<line x1="0" y1="{pic_y}" x2="{W}" y2="{pic_y}" stroke="{c["line"]}"/>')

    # picture slot
    if image:
        out.append(f'<image href="{image}" x="0" y="{pic_y}" width="{W}" height="{PIC_H}" '
                   f'preserveAspectRatio="xMidYMid slice" clip-path="url(#slot)"/>')
        out.append(f'<line x1="0" y1="{list_y}" x2="{W}" y2="{list_y}" stroke="{c["line"]}"/>')

    # model list: columns are name, tokens, bar, share, cost
    head_y = list_y + 27
    col_tokens, bar_x, bar_w, col_share, col_cost = 326, 344, 330, 742, W - PAD
    label = f'font-family="{MONO}" font-size="10.5" letter-spacing="0.8" fill="{c["sub"]}"'
    out.append(f'<text x="{PAD}" y="{head_y}" {label}>TOP {len(n["top"])} MODELS</text>')
    out.append(f'<text x="{col_tokens}" y="{head_y}" text-anchor="end" {label}>TOKENS</text>')
    out.append(f'<text x="{col_share}" y="{head_y}" text-anchor="end" {label}>SHARE</text>')
    out.append(f'<text x="{col_cost}" y="{head_y}" text-anchor="end" {label}>EST. COST</text>')
    biggest = n["top"][0][1]["cost"]
    for i, (name, m) in enumerate(n["top"]):
        y = head_y + 24 + i * ROW_H
        share = m["cost"] / n["cost"]
        out.append(f'<text x="{PAD}" y="{y}" font-family="{MONO}" font-size="11.5" fill="{c["sub"]}">{i + 1}</text>')
        out.append(f'<text x="{PAD + 20}" y="{y}" font-family="{SANS}" font-size="13.5" font-weight="600" fill="{c["text"]}">{name}</text>')
        out.append(f'<text x="{col_tokens}" y="{y}" text-anchor="end" font-family="{MONO}" font-size="12" fill="{c["sub"]}">{short(m["tokens"])}</text>')
        out.append(f'<rect x="{bar_x}" y="{y - 7}" width="{bar_w}" height="4" rx="2" fill="{c["track"]}"/>')
        out.append(f'<rect x="{bar_x}" y="{y - 7}" width="{max(3, bar_w * m["cost"] / biggest):.1f}" height="4" rx="2" '
                   f'fill="{c["bar"]}" opacity="{1 - i * 0.15:.2f}"/>')
        out.append(f'<text x="{col_share}" y="{y}" text-anchor="end" font-family="{MONO}" font-size="12" fill="{c["sub"]}">{share:.1%}</text>')
        out.append(f'<text x="{col_cost}" y="{y}" text-anchor="end" font-family="{MONO}" font-size="12.5" font-weight="700" fill="{c["text"]}">{money(m["cost"])}</text>')
    out.append("</svg>")
    return "\n".join(out)


if __name__ == "__main__":
    n = numbers(load(sys.argv[1] if len(sys.argv) > 1 else None))
    ASSETS.mkdir(exist_ok=True)
    for theme, colors in THEMES.items():
        (ASSETS / f"vibe-coding-{theme}.svg").write_text(render(n, colors), encoding="utf-8")
    print(f'{short(n["tokens"])} tokens, {money(n["cost"])}, {n["active"]}/{n["span"]} days, streak {n["streak"]}d')
    for name, m in n["top"]:
        print(f'  {name}: {short(m["tokens"])}, {money(m["cost"])}')
