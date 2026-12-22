"""Draw the usage card as a vinyl record made of text characters.

The record is the calendar: one groove per month of the year (January on the
outside, December next to the label), and going round a groove is going
through the days of that month. A denser character means more tokens that
day. Coloured grooves are measured; grey ones are estimated (lost logs).
The tonearm sits on today. The right side is the track list: models on
side A, tools on side B.

Run:  python3 scripts/render_vinyl.py
"""
import calendar
import datetime
import json
import math
import sys

from render_card import ASSETS, MONO, RECOVERED, load, money, numbers, short

W, H = 980, 440
CX, CY = 222, 220            # centre of the record
R_OUT, R_LABEL = 200, 60     # the grooves lie between these two radii
RING = (R_OUT - R_LABEL) / 12
CELL_W, CELL_H = RING / 2, RING   # one character cell; text is about twice as tall as wide
NEEDLE = 50                  # where the needle touches, in degrees clockwise from the top

BG, TEXT, SUB, DIM, GREY = "#0b0d10", "#e6edf3", "#8b949e", "#4b5563", "#9aa4b2"
# One colour per month, running through the spectrum.
MONTHS = ["#ff6b6b", "#ff8e53", "#ffb347", "#ffd95a", "#c8e36b", "#7fdc8a",
          "#4fd6b8", "#4cc9f0", "#5aa9ff", "#7f8cff", "#a67cff", "#d77bf5"]
RAMP = ".:-=+*#%@"           # light day -> heavy day
TOOLS = {"claude": "Claude Code", "cursor": "Cursor", "codex": "Codex",
         "openclaw": "OpenClaw", "workbuddy": "WorkBuddy"}


def level(tokens):
    """Turn a day's tokens into a step on RAMP, on a log scale (300K -> 0, 280M -> 8)."""
    step = (math.log10(tokens) - 5.5) / (8.45 - 5.5) * len(RAMP)
    return max(0, min(len(RAMP) - 1, int(step)))


def grooves(measured, estimated, today):
    """Work out the character, colour and opacity for every cell of the record."""
    # Turn the record so that today's day in December sits under the needle.
    days_now = calendar.monthrange(today.year, today.month)[1]
    turn = NEEDLE - (today.day - 0.5) / days_now * 360

    cells = {}   # (colour, opacity) -> {row y: [(x, character)]}
    rows = int(2 * R_OUT / CELL_H) + 1
    cols = int(2 * R_OUT / CELL_W) + 1
    for row in range(rows):
        for col in range(cols):
            x = CX - R_OUT + (col + 0.5) * CELL_W
            y = CY - R_OUT + (row + 0.5) * CELL_H
            r = math.hypot(x - CX, y - CY)
            if not R_LABEL <= r < R_OUT:
                continue
            month = int((R_OUT - r) / RING) + 1                       # outer ring = January
            angle = (math.degrees(math.atan2(x - CX, CY - y)) - turn) % 360
            n_days = calendar.monthrange(today.year, month)[1]
            day = datetime.date(today.year, month, int(angle / 360 * n_days) + 1)

            if day > today:
                look, char = (DIM, 0.5), "·"                          # not played yet
            elif measured.get(day):
                step = level(measured[day])
                look = (MONTHS[month - 1], (0.5, 0.78, 1)[step // 3])
                char = RAMP[step]
            elif estimated.get(day):
                step = level(estimated[day])
                look = (GREY, (0.4, 0.6, 0.85)[step // 3])
                char = RAMP[step]
            else:
                look, char = (MONTHS[month - 1], 0.38), "·"           # a quiet day
            cells.setdefault(look, {}).setdefault(round(y + 3.2, 1), []).append((round(x, 1), char))
    return cells


def tools(data, est_tokens):
    """Tokens per tool, biggest first. The estimate belongs to Claude Code."""
    totals = {}
    for day in data["contributions"]:
        for client in day["clients"]:
            totals[client["client"]] = totals.get(client["client"], 0) + sum(client["tokens"].values())
    totals["claude"] += est_tokens
    return sorted(totals.items(), key=lambda kv: -kv[1])[:4]


def render(data):
    n = numbers(data)
    recovered = json.loads(RECOVERED.read_text())
    today = n["end"]
    measured = {datetime.date.fromisoformat(d["date"]): d["totals"]["tokens"] for d in data["contributions"]}
    estimated = {datetime.date.fromisoformat(d): t for d, t in recovered["estimated_days"].items()}
    all_tokens, all_cost = n["tokens"] + n["est_tokens"], n["cost"] + n["est_cost"]

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        f'font-family="{MONO}" role="img" aria-label="Vibe Coding {today.year}, drawn as a vinyl record: '
        f'about {short(all_tokens)} tokens, {n["active"]} active days">',
        f'''<style>
        text {{ fill: {TEXT}; }}
        .g text {{ font-size: {CELL_W / 0.6:.1f}px; text-anchor: middle; fill: inherit; }}
        .title {{ font-size: 15px; font-weight: 700; letter-spacing: 0.22em; }}
        .small {{ font-size: 10px; letter-spacing: 0.08em; fill: {SUB}; }}
        .big {{ font-size: 21px; font-weight: 700; }}
        .note {{ font-size: 11px; fill: {SUB}; }}
        .row {{ font-size: 12px; }}
        .dim {{ fill: {DIM}; }}
        </style>''',
        f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="8" fill="{BG}" stroke="#30363d"/>',
    ]

    # the record: one <text> per row and colour, each character placed by its own x
    for (colour, opacity), by_row in grooves(measured, estimated, today).items():
        out.append(f'<g class="g" fill="{colour}" fill-opacity="{opacity}">')
        for y, chars in by_row.items():
            xs = " ".join(str(x) for x, _ in chars)
            text = "".join(c for _, c in chars).replace("&", "&amp;").replace("<", "&lt;")
            out.append(f'<text x="{xs}" y="{y}">{text}</text>')
        out.append("</g>")

    # the label in the middle
    out.append(f'<text x="{CX}" y="{CY - 22}" text-anchor="middle" class="small">SIDE A</text>')
    out.append(f'<text x="{CX}" y="{CY + 6}" text-anchor="middle" class="big">~{short(all_tokens)}</text>')
    out.append(f'<text x="{CX}" y="{CY + 26}" text-anchor="middle" class="small">TOKENS · {today.year}</text>')

    # the tonearm: from its pivot at the top right down to the needle on today
    r_needle = R_LABEL + RING / 2
    nx = CX + r_needle * math.sin(math.radians(NEEDLE))
    ny = CY - r_needle * math.cos(math.radians(NEEDLE))
    px, py = CX + R_OUT + 8, CY - R_OUT + 14
    length = math.hypot(nx - px, ny - py)
    slope = math.degrees(math.atan2(ny - py, nx - px))
    arm = "(o)" + "=" * int(length / 7.2 - 5) + "[]"
    out.append(f'<text transform="translate({px:.1f} {py:.1f}) rotate({slope:.1f})" y="4" class="row" '
               f'font-weight="700" stroke="{BG}" stroke-width="5" paint-order="stroke" '
               f'textLength="{length:.1f}" lengthAdjust="spacing">{arm}</text>')

    # right side: title and the four numbers
    x0, x1 = 470, W - 28
    mid = (x0 + x1) / 2
    out.append(f'<text x="{x0}" y="46" class="title">VIBE CODING</text>')
    out.append(f'<text x="{x1}" y="46" text-anchor="end" class="note">{n["start"]} — {n["end"]}</text>')
    rule = "-" * 80
    out.append(f'<text x="{x0}" y="62" class="row dim" textLength="{x1 - x0}" lengthAdjust="spacing">{rule}</text>')
    numbers_shown = [
        (x0, 84, "TOKENS", "~" + short(all_tokens), f' ({short(n["est_tokens"])} est.)'),
        (mid, 84, "EST. COST", "~" + money(all_cost), f' ({money(n["est_cost"])} est.)'),
        (x0, 134, "ACTIVE DAYS", str(n["active"]), f' / {n["span"]}'),
        (mid, 134, "LONGEST STREAK", f'{n["streak"]}d', ""),
    ]
    for x, y, label, value, extra in numbers_shown:
        out.append(f'<text x="{x:g}" y="{y}" class="small">{label}</text>')
        out.append(f'<text x="{x:g}" y="{y + 24}" class="big">{value}<tspan class="note" font-weight="400">{extra}</tspan></text>')
    out.append(f'<text x="{x0}" y="178" class="row dim" textLength="{x1 - x0}" lengthAdjust="spacing">{rule}</text>')

    # side A: the models, each with a bar of 16 characters
    out.append(f'<text x="{x0}" y="200" class="small">SIDE A · TOP {len(n["top"])} MODELS</text>')
    out.append(f'<text x="{x1 - 76}" y="200" text-anchor="end" class="small">TOKENS</text>')
    out.append(f'<text x="{x1}" y="200" text-anchor="end" class="small">EST. COST</text>')
    biggest = n["top"][0][1]["cost"]
    for i, (name, m) in enumerate(n["top"]):
        y = 222 + i * 22
        mark = "~" if m["est"] else ""
        full = max(1, round(16 * m["cost"] / biggest))
        out.append(f'<text x="{x0}" y="{y}" class="row dim">A{i + 1}</text>')
        out.append(f'<text x="{x0 + 30}" y="{y}" class="row" font-weight="600">{name}</text>')
        out.append(f'<text x="{x0 + 168}" y="{y}" class="row">{"#" * full}<tspan class="dim">{"." * (16 - full)}</tspan></text>')
        out.append(f'<text x="{x1 - 76}" y="{y}" text-anchor="end" class="row" fill="{SUB}">{mark}{short(m["tokens"])}</text>')
        out.append(f'<text x="{x1}" y="{y}" text-anchor="end" class="row" font-weight="600">{mark}{money(m["cost"])}</text>')

    # side B: the tools, two per line
    out.append(f'<text x="{x0}" y="344" class="small">SIDE B · TOOLS</text>')
    for i, (tool, tokens) in enumerate(tools(data, n["est_tokens"])):
        x, y = (x0, mid)[i % 2], 366 + (i // 2) * 22
        mark = "~" if tool == "claude" else ""
        out.append(f'<text x="{x:g}" y="{y}" class="row dim">B{i + 1}</text>')
        out.append(f'<text x="{x + 30:g}" y="{y}" class="row" font-weight="600">{TOOLS.get(tool, tool.title())}</text>')
        out.append(f'<text x="{x + 222:g}" y="{y}" text-anchor="end" class="row" fill="{SUB}">'
                   f'{mark}{short(tokens)} · {tokens / all_tokens:.1%}</text>')

    # how to read the record
    out.append(f'<text x="{x1}" y="{H - 16}" text-anchor="end" class="note dim">one groove per month, Jan outside to Dec inside'
               f' · denser = more tokens · grey = estimated</text>')
    out.append("</svg>")
    return "\n".join(out)


if __name__ == "__main__":
    svg = render(load(sys.argv[1] if len(sys.argv) > 1 else None))
    target = ASSETS / "vibe-vinyl.svg"
    target.write_text(svg, encoding="utf-8")
    print(f"wrote {target} ({len(svg) // 1024} KB)")
