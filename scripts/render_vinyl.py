"""Draw the usage card as a vinyl record made of text characters.

The record is the calendar: one groove per month of the year (January on the
outside, December next to the label), and going round a groove is going
through the days of that month. The character says how heavy the day was
(. is light, @ is heavy). The colour is only light on the record: a blue
sheen, as on real vinyl. Days whose logs were lost are estimated and drawn
in steel grey instead of blue. The tonearm sits on today.

Run:  python3 scripts/render_vinyl.py
"""
import calendar
import datetime
import json
import math
import sys

from render_card import ASSETS, MONO, RECOVERED, load, money, numbers, short

W, H = 980, 440
CX, CY = 226, 220            # centre of the record
R_OUT, R_LABEL = 196, 60     # the grooves lie between these two radii
RING = (R_OUT - R_LABEL) / 12
CELL_W, CELL_H = RING / 2, RING   # one character cell; text is about twice as tall as wide
NEEDLE = 50                  # where the needle touches, in degrees clockwise from the top
SHEEN = (305, 125)           # the two streaks of light on the record, same kind of angle

SANS = "'Blue Sky Standard', -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"
TEXT, SUB, DIM, LINE, ACCENT = "#eaf4ff", "#7f9bb8", "#3a526c", "#16304a", "#7cc4ff"
BLUE = ["#12304f", "#2f7fd0", "#e9f6ff"]    # dark groove -> lit groove -> glint
STEEL = ["#232b35", "#74808e", "#d3d9e0"]   # the same, for estimated days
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


def grooves(measured, estimated, today):
    """Work out the character and colour for every cell of the record."""
    # Turn the record so that today's day sits under the needle.
    days_now = calendar.monthrange(today.year, today.month)[1]
    turn = NEEDLE - (today.day - 0.5) / days_now * 360

    cells = {}   # colour -> {row y: [(x, character)]}
    edge = R_OUT + CELL_H * 0.6   # a thin rim outside the grooves
    rows = int(2 * edge / CELL_H) + 1
    cols = int(2 * edge / CELL_W) + 1
    for row in range(rows):
        for col in range(cols):
            x = CX - edge + (col + 0.5) * CELL_W
            y = CY - edge + (row + 0.5) * CELL_H
            r = math.hypot(x - CX, y - CY)
            if not R_LABEL <= r < edge:
                continue
            angle = math.degrees(math.atan2(x - CX, CY - y)) % 360
            light = light_at(angle)

            stops, char, glow = BLUE, "·", 0.2
            if r < R_OUT:
                month = int((R_OUT - r) / RING) + 1                   # outer ring = January
                glow = 0.12 + 0.07 * (month % 2)                      # neighbouring grooves differ a little
                n_days = calendar.monthrange(today.year, month)[1]
                day = datetime.date(today.year, month, int((angle - turn) % 360 / 360 * n_days) + 1)
                if day <= today and measured.get(day):
                    step = level(measured[day])
                    char, glow = RAMP[step], glow + 0.12 + 0.36 * step / 8
                elif day <= today and estimated.get(day):
                    step = level(estimated[day])
                    stops, char, glow = STEEL, RAMP[step], glow + 0.2 + 0.36 * step / 8
            colour = shade(stops, glow + 0.6 * light)
            cells.setdefault(colour, {}).setdefault(round(y + 3.2, 1), []).append((round(x, 1), char))
    return cells


def light_at(angle):
    """How much light falls at this angle: 1 on a streak, fading to 0 away from it."""
    return max(math.exp(-(min(abs(angle - s), 360 - abs(angle - s)) / 24) ** 2) for s in SHEEN)


def disc():
    """The black disc under the characters, with the two streaks of light on it."""
    edge = R_OUT + CELL_H * 0.9
    out = [f'<circle cx="{CX}" cy="{CY}" r="{edge:.1f}" fill="#05080e" stroke="{ACCENT}" stroke-opacity="0.25"/>']
    for a in range(0, 360, 4):   # thin slices, each as bright as the light at its angle
        x1, y1 = math.sin(math.radians(a)), -math.cos(math.radians(a))
        x2, y2 = math.sin(math.radians(a + 4.2)), -math.cos(math.radians(a + 4.2))
        out.append(f'<path d="M{CX + R_LABEL * x1:.1f} {CY + R_LABEL * y1:.1f} L{CX + edge * x1:.1f} {CY + edge * y1:.1f} '
                   f'A{edge:.1f} {edge:.1f} 0 0 1 {CX + edge * x2:.1f} {CY + edge * y2:.1f} '
                   f'L{CX + R_LABEL * x2:.1f} {CY + R_LABEL * y2:.1f}Z" fill="#3b8fe0" fill-opacity="{0.3 * light_at(a + 2):.3f}"/>')
    return out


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
        f'font-family="{SANS}" role="img" aria-label="Vibe Coding {today.year}, drawn as a vinyl record: '
        f'about {short(all_tokens)} tokens, {n["active"]} active days">',
        f'''<defs>
        <linearGradient id="night" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stop-color="#04070d"/><stop offset="1" stop-color="#0a1a2e"/>
        </linearGradient>
        <radialGradient id="label">
          <stop offset="0" stop-color="#1a4a7c"/><stop offset="1" stop-color="#0c2542"/>
        </radialGradient>
        </defs>
        <style>
        text {{ fill: {TEXT}; }}
        .g text {{ font-family: {MONO}; font-size: {CELL_W / 0.6:.1f}px; text-anchor: middle; fill: inherit; }}
        .mono {{ font-family: {MONO}; font-size: 12px; }}
        .title {{ font-size: 17px; font-weight: 700; letter-spacing: 0.2em; }}
        .small {{ font-size: 10px; letter-spacing: 0.12em; fill: {SUB}; }}
        .big {{ font-size: 25px; font-weight: 700; }}
        .note {{ font-size: 12px; font-weight: 300; fill: {SUB}; }}
        .row {{ font-size: 13px; }}
        .dim {{ fill: {DIM}; }}
        </style>''',
        f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="8" fill="url(#night)" stroke="{LINE}"/>',
    ]

    out += disc()
    # the grooves: one <text> per row and colour, each character placed by its own x
    for colour, by_row in grooves(measured, estimated, today).items():
        out.append(f'<g class="g" fill="{colour}">')
        for y, chars in by_row.items():
            xs = " ".join(str(x) for x, _ in chars)
            out.append(f'<text x="{xs}" y="{y}">{"".join(c for _, c in chars)}</text>')
        out.append("</g>")

    # the paper label in the middle
    out.append(f'<circle cx="{CX}" cy="{CY}" r="{R_LABEL - 4}" fill="url(#label)" stroke="{ACCENT}" stroke-opacity="0.35"/>')
    out.append(f'<text x="{CX}" y="{CY - 12}" text-anchor="middle" class="big" font-size="22">~{short(all_tokens)}</text>')
    out.append(f'<text x="{CX}" y="{CY + 26}" text-anchor="middle" class="small">TOKENS · {today.year}</text>')
    out.append(f'<circle cx="{CX}" cy="{CY + 2}" r="3" fill="#04070d"/>')

    # the tonearm: from its pivot at the top right down to the needle on today
    r_needle = R_LABEL + RING / 2
    nx = CX + r_needle * math.sin(math.radians(NEEDLE))
    ny = CY - r_needle * math.cos(math.radians(NEEDLE))
    px, py = CX + R_OUT + 14, CY - R_OUT + 8
    length = math.hypot(nx - px, ny - py)
    slope = math.degrees(math.atan2(ny - py, nx - px))
    arm = "(o)" + "=" * int(length / 7.2 - 5) + "[]"
    out.append(f'<text transform="translate({px:.1f} {py:.1f}) rotate({slope:.1f})" y="4" class="mono" '
               f'font-weight="700" stroke="#060b14" stroke-width="5" paint-order="stroke" '
               f'textLength="{length:.1f}" lengthAdjust="spacing">{arm}</text>')

    # right side: title, then the four numbers in one row
    x0, x1 = 478, W - 30
    out.append(f'<text x="{x0}" y="52" class="title">VIBE CODING</text>')
    out.append(f'<text x="{x1}" y="52" text-anchor="end" class="note">{n["start"]} — {n["end"]}</text>')
    out.append(f'<line x1="{x0}" y1="70" x2="{x1}" y2="70" stroke="{LINE}"/>')
    shown = [("TOKENS", "~" + short(all_tokens), ""), ("EST. COST", "~" + money(all_cost), ""),
             ("ACTIVE DAYS", str(n["active"]), f' / {n["span"]}'), ("LONGEST STREAK", f'{n["streak"]}d', "")]
    for i, (label, value, extra) in enumerate(shown):
        x = x0 + i * (x1 - x0) / 4
        out.append(f'<text x="{x:g}" y="98" class="small">{label}</text>')
        out.append(f'<text x="{x:g}" y="130" class="big">{value}<tspan class="note">{extra}</tspan></text>')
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
        bar_x = " ".join(str(x0 + 176 + k * 7.5) for k in range(16))
        out.append(f'<text x="{x0}" y="{y}" class="row dim">{i + 1:02d}</text>')
        out.append(f'<text x="{x0 + 30}" y="{y}" class="row" font-weight="700">{name}</text>')
        out.append(f'<text x="{bar_x}" y="{y}" class="mono" fill="{ACCENT}">{"#" * full}'
                   f'<tspan fill="{DIM}">{"." * (16 - full)}</tspan></text>')
        out.append(f'<text x="{x1 - 84}" y="{y}" text-anchor="end" class="row" fill="{SUB}">{mark}{short(m["tokens"])}</text>')
        out.append(f'<text x="{x1}" y="{y}" text-anchor="end" class="row" font-weight="700">{mark}{money(m["cost"])}</text>')

    # the tools, all on one line
    out.append(f'<text x="{x0}" y="352" class="small">TOOLS</text>')
    for i, (tool, tokens) in enumerate(tools(data, n["est_tokens"])):
        x = x0 + (0, 142, 252, 352)[i]
        out.append(f'<text x="{x:g}" y="378" class="row" font-weight="700">{TOOLS.get(tool, tool.title())}'
                   f'<tspan class="note" dx="6">{tokens / all_tokens:.1%}</tspan></text>')

    out.append(f'<text x="{x1}" y="{H - 22}" text-anchor="end" class="note" font-style="italic">{QUOTE}</text>')
    out.append("</svg>")
    return "\n".join(out)


if __name__ == "__main__":
    svg = render(load(sys.argv[1] if len(sys.argv) > 1 else None))
    target = ASSETS / "vibe-vinyl.svg"
    target.write_text(svg, encoding="utf-8")
    print(f"wrote {target} ({len(svg) // 1024} KB)")
