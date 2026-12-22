"""Draw the usage card as a turntable seen at an angle, made of text characters.

The record is the calendar: one groove per month of the year (January on the
outside, December next to the label), and going round a groove is going
through the days of that month. The character says how heavy the day was
(. is light, @ is heavy). The colour is only light on the record: a blue
sheen, as on real vinyl. Days whose logs were lost are estimated and drawn
in steel grey instead of blue. The needle sits on today.

The picture is worked out cell by cell: for every character cell, ask what
is there (tonearm, record, side of the platter) and pick a character for it.

Run:  python3 scripts/render_vinyl.py
"""
import calendar
import datetime
import json
import math
import sys

from render_card import ASSETS, MONO, RECOVERED, load, money, numbers, short

W, H = 980, 440
LEFT = 472                   # the picture fills the card up to here
CX, CY = 150, 262            # centre of the record on the card
TILT = 0.55                  # the record is seen at an angle, so its height shrinks to this
R_OUT, R_LABEL = 280, 76     # the grooves lie between these two radii
RING = (R_OUT - R_LABEL) / 12
CELL_H = RING * TILT         # one groove is one row of characters at its narrowest
CELL_W = CELL_H / 2          # text is about twice as tall as wide
THICK = 13                   # height of the side of the platter
NEEDLE = 52                  # where the needle touches, in degrees clockwise from the far side
SHEEN = (285, 105)           # the two streaks of light on the record
PIVOT = (436, 62)            # where the tonearm turns

SANS = "'Blue Sky Standard', -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"
TEXT, SUB, DIM, LINE, ACCENT = "#eaf4ff", "#7f9bb8", "#3a526c", "#16304a", "#7cc4ff"
BLUE = ["#12304f", "#2f7fd0", "#e9f6ff"]    # dark groove -> lit groove -> glint
STEEL = ["#232b35", "#74808e", "#d3d9e0"]   # the same, for estimated days
PAPER = ["#1c4a7a", "#5aa7ee", "#eaf6ff"]   # the label in the middle
METAL = ["#5d7085", "#b9c9d9", "#ffffff"]   # the tonearm
RAMP = ".:-=+*#%@"           # light day -> heavy day
TOOLS = {"claude": "Claude Code", "cursor": "Cursor", "codex": "Codex",
         "openclaw": "OpenClaw", "workbuddy": "WorkBuddy"}
QUOTE = "Do not go gentle into that good night."


def level(tokens):
    """Turn a day's tokens into a step on RAMP, on a log scale (300K -> 0, 280M -> 8)."""
    step = (math.log10(tokens) - 5.5) / (8.45 - 5.5) * len(RAMP)
    return max(0, min(len(RAMP) - 1, int(step)))


def shade(stops, t):
    """Pick a colour t of the way (0 to 1) along three colour stops, in ten steps."""
    t = round(max(0, min(1, t)) * 10) / 10
    a, b = (stops[0], stops[1]) if t < 0.5 else (stops[1], stops[2])
    t = t * 2 if t < 0.5 else t * 2 - 1
    mix = [round(int(a[i:i + 2], 16) * (1 - t) + int(b[i:i + 2], 16) * t) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(mix)


def light_at(angle):
    """How much light falls at this angle: 1 on a streak, fading to 0 away from it."""
    return max(math.exp(-(min(abs(angle - s), 360 - abs(angle - s)) / 22) ** 2) for s in SHEEN)


def on_record(x, y):
    """Where a point of the card lies on the flat record: (radius, angle from the far side)."""
    u, v = x - CX, (y - CY) / TILT
    return math.hypot(u, v), math.degrees(math.atan2(u, -v)) % 360


def needle_point():
    """Where the needle touches the record, on the card."""
    r = R_LABEL + RING / 2
    return (CX + r * math.sin(math.radians(NEEDLE)), CY - r * math.cos(math.radians(NEEDLE)) * TILT)


def tonearm(x, y):
    """The character and colour of the tonearm at this point, or None if it is not there."""
    (px, py), (nx, ny) = PIVOT, needle_point()
    length = math.hypot(nx - px, ny - py)
    ax, ay = (nx - px) / length, (ny - py) / length      # direction from pivot to needle
    along = (x - px) * ax + (y - py) * ay                # how far along the arm this point is
    across = abs((x - px) * ay - (y - py) * ax)          # how far to the side of it
    if length - 30 <= along <= length + 4 and across < 8:
        return "#", shade(METAL, 0.75)                   # the head that carries the needle
    if 0 <= along <= length and across < 2.8:
        return "/", shade(METAL, 1)                      # the tube
    if math.hypot((x - px) / 24, (y - py) / 14) < 1:
        return ("@" if math.hypot((x - px) / 24, (y - py) / 14) < 0.5 else "O"), shade(METAL, 0.55)   # the pivot
    if -50 <= along <= -18 and across < 9:
        return "%", shade(METAL, 0.3)                    # the counterweight behind the pivot
    return None


def record(x, y, measured, estimated, today, turn):
    """The character and colour of the record at this point, or None if it is not there."""
    r, angle = on_record(x, y)
    edge = R_OUT + RING * 0.6
    if r >= edge:
        # below the near edge of the record: the side of the platter
        r_low, angle_low = on_record(x, y - THICK)
        if r_low < edge and y > CY:
            return "|", shade(BLUE, 0.1 + 0.5 * light_at(angle_low))
        return None
    light = light_at(angle)
    if r < 8:
        return "@", shade(METAL, 0.9)                    # the spindle
    if r < R_LABEL:
        return ("=" if r > R_LABEL - 10 else ":"), shade(PAPER, 0.35 + 0.5 * light)
    if r >= R_OUT:
        return "·", shade(BLUE, 0.2 + 0.6 * light)       # the smooth rim

    month = int((R_OUT - r) / RING) + 1                  # outer ring = January
    n_days = calendar.monthrange(today.year, month)[1]
    day = datetime.date(today.year, month, int((angle - turn) % 360 / 360 * n_days) + 1)
    stops, char, glow = BLUE, "·", 0.12 + 0.07 * (month % 2)   # neighbouring grooves differ a little
    if day <= today and measured.get(day):
        step = level(measured[day])
        char, glow = RAMP[step], glow + 0.12 + 0.36 * step / 8
    elif day <= today and estimated.get(day):
        step = level(estimated[day])
        stops, char, glow = STEEL, RAMP[step], glow + 0.2 + 0.36 * step / 8
    return char, shade(stops, glow + 0.6 * light)


def picture(measured, estimated, today):
    """Every character of the left side: colour -> {row y: [(x, character)]}."""
    # Turn the record so that today's day sits under the needle.
    days_now = calendar.monthrange(today.year, today.month)[1]
    turn = NEEDLE - (today.day - 0.5) / days_now * 360

    cells = {}
    for row in range(int((H - 16) / CELL_H)):
        for col in range(int((LEFT - 10) / CELL_W)):
            x, y = 10 + (col + 0.5) * CELL_W, 8 + (row + 0.5) * CELL_H
            found = tonearm(x, y) or record(x, y, measured, estimated, today, turn)
            if found:
                char, colour = found
                cells.setdefault(colour, {}).setdefault(round(y + 2.7, 1), []).append((round(x, 1), char))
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
        f'font-family="{SANS}" font-weight="300" role="img" aria-label="Vibe Coding {today.year}, drawn as a '
        f'vinyl record: about {short(all_tokens)} tokens, {n["active"]} active days">',
        f'''<defs>
        <linearGradient id="night" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stop-color="#04070d"/><stop offset="1" stop-color="#0a1a2e"/>
        </linearGradient>
        </defs>
        <style>
        text {{ fill: {TEXT}; }}
        .g text {{ font-family: {MONO}; font-weight: 400; font-size: {CELL_W / 0.6:.1f}px; text-anchor: middle; fill: inherit; }}
        .mono {{ font-family: {MONO}; font-weight: 400; font-size: 12px; }}
        .title {{ font-size: 18px; letter-spacing: 0.22em; }}
        .small {{ font-size: 10px; font-weight: 400; letter-spacing: 0.12em; fill: {SUB}; }}
        .big {{ font-size: 27px; }}
        .note {{ font-size: 12px; fill: {SUB}; }}
        .row {{ font-size: 13.5px; }}
        .dim {{ fill: {DIM}; }}
        </style>''',
        f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="8" fill="url(#night)" stroke="{LINE}"/>',
    ]

    # the picture: one <text> per row and colour, each character placed by its own x
    for colour, by_row in picture(measured, estimated, today).items():
        out.append(f'<g class="g" fill="{colour}">')
        for y, chars in by_row.items():
            xs = " ".join(str(x) for x, _ in chars)
            out.append(f'<text x="{xs}" y="{y}">{"".join(c for _, c in chars)}</text>')
        out.append("</g>")

    # right side: title, then the four numbers in one row
    x0, x1 = 496, W - 30
    out.append(f'<text x="{x0}" y="52" class="title">VIBE CODING</text>')
    out.append(f'<text x="{x1}" y="52" text-anchor="end" class="note">{n["start"]} — {n["end"]}</text>')
    out.append(f'<line x1="{x0}" y1="70" x2="{x1}" y2="70" stroke="{LINE}"/>')
    shown = [("TOKENS", "~" + short(all_tokens), ""), ("EST. COST", "~" + money(all_cost), ""),
             ("ACTIVE DAYS", str(n["active"]), f' / {n["span"]}'), ("LONGEST STREAK", f'{n["streak"]}d', "")]
    for i, (label, value, extra) in enumerate(shown):
        x = x0 + i * (x1 - x0) / 4
        out.append(f'<text x="{x:g}" y="98" class="small">{label}</text>')
        out.append(f'<text x="{x:g}" y="131" class="big">{value}<tspan class="note">{extra}</tspan></text>')
    out.append(f'<line x1="{x0}" y1="154" x2="{x1}" y2="154" stroke="{LINE}"/>')

    # the models, each with a bar of 16 characters
    out.append(f'<text x="{x0}" y="184" class="small">TOP {len(n["top"])} MODELS</text>')
    out.append(f'<text x="{x1 - 84}" y="184" text-anchor="end" class="small">TOKENS</text>')
    out.append(f'<text x="{x1}" y="184" text-anchor="end" class="small">EST. COST</text>')
    biggest = n["top"][0][1]["cost"]
    for i, (name, m) in enumerate(n["top"]):
        y = 212 + i * 26
        mark = "~" if m["est"] else ""   # this row includes estimated use
        full = max(1, round(16 * m["cost"] / biggest))
        bar_x = " ".join(str(x0 + 168 + k * 7.5) for k in range(16))
        out.append(f'<text x="{x0}" y="{y}" class="row dim">{i + 1:02d}</text>')
        out.append(f'<text x="{x0 + 30}" y="{y}" class="row">{name}</text>')
        out.append(f'<text x="{bar_x}" y="{y}" class="mono" fill="{ACCENT}">{"#" * full}'
                   f'<tspan fill="{DIM}">{"." * (16 - full)}</tspan></text>')
        out.append(f'<text x="{x1 - 84}" y="{y}" text-anchor="end" class="row" fill="{SUB}">{mark}{short(m["tokens"])}</text>')
        out.append(f'<text x="{x1}" y="{y}" text-anchor="end" class="row">{mark}{money(m["cost"])}</text>')

    # the tools, all on one line
    out.append(f'<text x="{x0}" y="352" class="small">TOOLS</text>')
    for i, (tool, tokens) in enumerate(tools(data, n["est_tokens"])):
        x = x0 + (0, 138, 244, 340)[i]
        out.append(f'<text x="{x:g}" y="378" class="row">{TOOLS.get(tool, tool.title())}'
                   f'<tspan class="note" dx="6">{tokens / all_tokens:.1%}</tspan></text>')

    out.append(f'<text x="{x1}" y="{H - 22}" text-anchor="end" class="note" font-style="italic">{QUOTE}</text>')
    out.append("</svg>")
    return "\n".join(out)


if __name__ == "__main__":
    svg = render(load(sys.argv[1] if len(sys.argv) > 1 else None))
    target = ASSETS / "vibe-vinyl.svg"
    target.write_text(svg, encoding="utf-8")
    print(f"wrote {target} ({len(svg) // 1024} KB)")
