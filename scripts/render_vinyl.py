"""Draw the usage card as a turntable seen at an angle, made of text characters.

The record is the calendar: one groove per month of the year (January on the
outside, December next to the label), and going round a groove is going
through the days of that month. The character says how heavy the day was
(. is light, @ is heavy). The colour is only light on the record: a blue
sheen, as on real vinyl. Days whose logs were lost are estimated and drawn
in steel grey instead of blue. The needle sits on today.

How the picture is made: the turntable is a small 3D scene (a box, a platter
with the record on it, a tonearm). For every character cell of the card we
look along a line from the eye through that cell, find what it hits first,
and pick a character and a colour for it.

Run:  python3 scripts/render_vinyl.py
"""
import calendar
import datetime
import json
import math
import sys

from render_card import ASSETS, MONO, RECOVERED, load, money, numbers, short

W, H = 980, 440
AREA = (1, 1, 476, 439)      # the part of the card the picture may fill: left, top, right, bottom
CENTRE, RADIUS = (135, 236), 270   # where the middle of the record sits on the card, and how big it is:
                                   # three quarters of the record are in view, the rest runs off the left
CELL_W, CELL_H = 4.2, 8.4    # one character cell; text is about twice as tall as wide

# The scene. Lengths are in record radiuses; x goes right, y up, z towards the viewer.
YAW, PITCH, ROLL = -16, 30, 0   # the camera, in degrees: a little from the left, looking down, not tilted
DISTANCE = 8                 # how far away the camera is; closer means stronger perspective
BOX = (-1.25, 1.22, -1.15, 1.2)    # the top of the box: x from, x to, z from, z to
BOX_H = 0.06                 # the box is a thin slab under the platter
PLATTER_H = 0.05             # the record lies this high above the box
R_GROOVE, R_LABEL = 0.95, 0.33     # the grooves lie between these two radiuses
RING = (R_GROOVE - R_LABEL) / 12
PIVOT = (1.1, -0.75)         # where the tonearm turns (x, z)
NEEDLE = (0.30, 0.19)        # where the needle touches the record (x, z): on the innermost groove
BEND = 20                    # the arm bends this many degrees towards the centre near its head
SHEEN = (130, 310)           # the two streaks of light on the record, in degrees from the far side

SANS = "'Blue Sky Standard', -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"
PAGE, BORDER = "#0d1117", "#30363d"   # GitHub's own dark page colour and border colour
TEXT, SUB, DIM, LINE = "#e6edf3", "#8b949e", "#6e7681", "#21262d"   # the same as the card that is live now
TRACK, BAR = "#161b22", "#94a3b8"     # the bars of the model list
BLUE = ["#12304f", "#2f7fd0", "#a9d6ff"]    # dark groove -> lit groove -> glint (the arm stays the whitest)
STEEL = ["#232b35", "#74808e", "#d3d9e0"]   # the same, for estimated days
PAPER = ["#1c4a7a", "#5aa7ee", "#eaf6ff"]   # the label in the middle
GOLD = ["#6b5426", "#d9b25f", "#fff0c2"]    # a little warm light on the label
METAL = ["#7d90a5", "#dbe6f0", "#ffffff"]   # the spindle, the platter's edge, the button
ARM = ["#4a5c70", "#b9c9d9", "#ffffff"]     # the tonearm: dim steel at its ends, white in the middle
RAMP = ".:-=+*#%@"           # light day -> heavy day
TOOLS = {"claude": "Claude Code", "cursor": "Cursor", "codex": "Codex",
         "openclaw": "OpenClaw", "workbuddy": "WorkBuddy"}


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
    return max(math.exp(-(min(abs(angle - s), 360 - abs(angle - s)) / 20) ** 2) for s in SHEEN)


def angle_of(x, z):
    """The angle of a point on the record, in degrees clockwise from the far side."""
    return math.degrees(math.atan2(x, -z)) % 360


# ---- the camera: from a point in the scene to a place on the card, and back ----

def sub(a, b):
    return tuple(a[i] - b[i] for i in range(3))


def dot(a, b):
    return sum(a[i] * b[i] for i in range(3))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def unit(a):
    return tuple(v / math.sqrt(dot(a, a)) for v in a)


def rad(name):
    return math.radians(name)


LOOK_AT = (0.0, 0.0, 0.0)
EYE = (DISTANCE * math.sin(rad(YAW)) * math.cos(rad(PITCH)), DISTANCE * math.sin(rad(PITCH)),
       DISTANCE * math.cos(rad(YAW)) * math.cos(rad(PITCH)))
FORWARD = unit(sub(LOOK_AT, EYE))
RIGHT = unit(cross(FORWARD, (0, 1, 0)))
UP = cross(RIGHT, FORWARD)
ROLL_COS, ROLL_SIN = math.cos(rad(ROLL)), math.sin(rad(ROLL))


def flat(point):
    """Where a point of the scene appears to the eye, before fitting it to the card."""
    v = sub(point, EYE)
    fx, fy = dot(v, RIGHT) / dot(v, FORWARD), -dot(v, UP) / dot(v, FORWARD)
    return fx * ROLL_COS + fy * ROLL_SIN, -fx * ROLL_SIN + fy * ROLL_COS   # tilt the camera: right side up


def fit():
    """Scale and place the scene so the record has the size and place set by RADIUS and CENTRE."""
    rim = [flat((math.sin(a / 10), PLATTER_H, math.cos(a / 10)))[0] for a in range(63)]
    scale = RADIUS / ((max(rim) - min(rim)) / 2)
    cx, cy = flat((0, PLATTER_H, 0))
    return scale, CENTRE[0] - scale * cx, CENTRE[1] - scale * cy


SCALE, SHIFT_X, SHIFT_Y = fit()


def on_card(point):
    """Where a point of the scene lands on the card."""
    fx, fy = flat(point)
    return SHIFT_X + SCALE * fx, SHIFT_Y + SCALE * fy


def sight(x, y):
    """The direction of the line from the eye through this place on the card."""
    rx, ry = (x - SHIFT_X) / SCALE, (y - SHIFT_Y) / SCALE
    fx, fy = rx * ROLL_COS - ry * ROLL_SIN, rx * ROLL_SIN + ry * ROLL_COS   # undo the tilt of the camera
    return tuple(FORWARD[i] + fx * RIGHT[i] - fy * UP[i] for i in range(3))


# ---- what is where ----

def line_char(a, b):
    """The character that best follows a line between two places on the card."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    if abs(dy) < 0.5 * abs(dx):
        return "="
    if abs(dx) < 0.5 * abs(dy):
        return "|"
    return "/" if dx * dy < 0 else "\\"


def arm_on_card():
    """The tonearm as three places on the card: the pivot, where it bends, and the needle.

    It is one straight thin line from the pivot towards the needle, turned a little
    towards the middle of the record for the last quarter, where the head is.
    """
    pivot = on_card((PIVOT[0], 0.13, PIVOT[1]))
    needle = on_card((NEEDLE[0], PLATTER_H + 0.04, NEEDLE[1]))
    middle = on_card((0, PLATTER_H, 0))
    length = math.dist(pivot, needle)
    ux, uy = (needle[0] - pivot[0]) / length, (needle[1] - pivot[1]) / length
    turned = []
    for bend in (BEND, -BEND):
        c, s = math.cos(rad(bend)), math.sin(rad(bend))
        turned.append((ux * c - uy * s, ux * s + uy * c))
    hx, hy = max(turned, key=lambda h: h[0] * (middle[0] - needle[0]) + h[1] * (middle[1] - needle[1]))
    return pivot, (needle[0] - hx * 0.26 * length, needle[1] - hy * 0.26 * length), needle


PIVOT_AT, BEND_AT, NEEDLE_AT = arm_on_card()
TUBE, HEAD = math.dist(PIVOT_AT, BEND_AT), math.dist(BEND_AT, NEEDLE_AT)
# the characters for the edges of the box, each following the edge's direction on the card
FRONT_EDGE = line_char(on_card((BOX[0], 0, BOX[3])), on_card((BOX[1], 0, BOX[3])))
RIGHT_EDGE = line_char(on_card((BOX[1], 0, BOX[2])), on_card((BOX[1], 0, BOX[3])))
BLANK = (" ", None)


def tonearm(x, y):
    """The tonearm at this place on the card. Next to it we leave a blank gap, so it stands out."""
    px, py = PIVOT_AT

    # the tail: the round housing the arm turns in, and the counterweight behind it
    housing = math.hypot((x - px) / 22, (y - py) / 13)
    if housing < 1:
        return ("@" if housing < 0.5 else "O"), shade(ARM, 0.55)
    ux, uy = (BEND_AT[0] - px) / TUBE, (BEND_AT[1] - py) / TUBE
    behind = -((x - px) * ux + (y - py) * uy)
    if 16 <= behind <= 46 and abs((x - px) * uy - (y - py) * ux) < 8:
        return "%", shade(ARM, 0.3)

    # the tube and the head: thin, whitest in the middle of the arm, fading towards both ends
    near = False
    for (ax, ay), (bx, by), before in ((BEND_AT, NEEDLE_AT, TUBE), (PIVOT_AT, BEND_AT, 0)):
        part = math.hypot(bx - ax, by - ay)
        along = ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / part
        along = max(0, min(part, along))
        away = math.hypot(x - ax - along * (bx - ax) / part, y - ay - along * (by - ay) / part)
        head = before and along > part - 24                    # the last bit is the head: a little wider
        if away < (4.6 if head else 2.8):
            white = math.sin(math.pi * (before + along) / (TUBE + HEAD))
            return ("H" if head else line_char((ax, ay), (bx, by))), shade(ARM, white)
        near = near or away < (9 if head else 6.5)
    return BLANK if near else None


def record(r, angle, measured, estimated, today, turn):
    """The character and colour of the record, at radius r and this angle."""
    light = light_at(angle)
    if r < 0.04:
        return "@", shade(METAL, 0.9)                    # the spindle
    if r > R_LABEL - 0.05 and r < R_LABEL:
        return "=", shade(GOLD, 0.4 + 0.5 * light)       # a thin gold ring round the label
    if r < R_LABEL:
        return ":", shade(GOLD if light > 0.55 else PAPER, 0.3 + 0.55 * light)
    if r >= R_GROOVE:
        return "·", shade(BLUE, 0.25 + 0.6 * light)      # the smooth rim

    month = int((R_GROOVE - r) / RING) + 1               # outer ring = January
    n_days = calendar.monthrange(today.year, month)[1]
    day = datetime.date(today.year, month, int((angle - turn) % 360 / 360 * n_days) + 1)
    stops, char, glow = BLUE, "·", 0.12 + 0.07 * (month % 2)   # neighbouring grooves differ a little
    if day <= today and measured.get(day):
        step = level(measured[day])
        char, glow = RAMP[step], glow + 0.12 + 0.36 * step / 8
    elif day <= today and estimated.get(day):
        step = level(estimated[day])
        stops, char, glow = STEEL, RAMP[step], glow + 0.2 + 0.36 * step / 8
    return char, shade(stops, glow + 0.7 * light)


def faded(colour, x, y):
    """Let a colour sink into the page near the sides and the bottom, so the box is not cut off sharply."""
    left, top, right, bottom = AREA
    keep = max(0, min(1, (right - x) / 90, (bottom - y) / 40, (x - left) / 40))
    keep = round(keep * 5) / 5
    mix = [round(int(PAGE[i:i + 2], 16) * (1 - keep) + int(colour[i:i + 2], 16) * keep) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(mix)


def scene(x, y, measured, estimated, today, turn):
    """What the eye sees through this place on the card: (character, colour), or None for nothing."""
    d = sight(x, y)
    x0, x1, z0, z1 = BOX

    def hit(t):
        return tuple(EYE[i] + t * d[i] for i in range(3))

    # the record, lying on top of the platter
    px, _, pz = hit((PLATTER_H - EYE[1]) / d[1])
    if math.hypot(px, pz) <= 1:
        return record(math.hypot(px, pz), angle_of(px, pz), measured, estimated, today, turn)

    # the side of the platter: where the line of sight first meets a cylinder of radius 1
    a = d[0] ** 2 + d[2] ** 2
    b = EYE[0] * d[0] + EYE[2] * d[2]
    inside = b * b - a * (EYE[0] ** 2 + EYE[2] ** 2 - 1)
    if inside > 0:
        px, py, pz = hit((-b - math.sqrt(inside)) / a)
        if 0 <= py <= PLATTER_H:
            return "|", shade(METAL, 0.1 + 0.6 * light_at(angle_of(px, pz)))   # silver, unlike the box

    # the top of the box, with a lit rim along the two edges that face us
    px, _, pz = hit(-EYE[1] / d[1])
    if x0 <= px <= x1 and z0 <= pz <= z1:
        # The top of the box stays empty, so the record and the arm stand out. Only its edges are drawn.
        if z1 - pz < 0.07:
            return FRONT_EDGE, faded(shade(BLUE, 0.3), x, y)    # the front edge
        if x1 - px < 0.03:
            return RIGHT_EDGE, faded(shade(BLUE, 0.2), x, y)    # the right edge
        if pz - z0 < 0.07:
            return "·", faded(shade(BLUE, 0.2), x, y)           # the far edge, faint
        return None

    # the two sides of the box that face us
    px, py, pz = hit((z1 - EYE[2]) / d[2])               # the front
    if x0 <= px <= x1 and -BOX_H <= py <= 0:
        return "|", faded(shade(BLUE, 0.1), x, y)
    side = x0 if EYE[0] < x0 else x1                     # the left or right side, whichever faces us
    px, py, pz = hit((side - EYE[0]) / d[0])
    if z0 <= pz <= z1 and -BOX_H <= py <= 0:
        return ":", faded(shade(BLUE, 0.1), x, y)
    return None


def picture(measured, estimated, today):
    """Every character of the left side: colour -> {row y: [(x, character)]}."""
    # Turn the record so that today's day sits under the needle.
    days_now = calendar.monthrange(today.year, today.month)[1]
    turn = angle_of(*NEEDLE) - (today.day - 0.5) / days_now * 360

    left, top, right, bottom = AREA
    cells = {}
    for row in range(int((bottom - top) / CELL_H)):
        for col in range(int((right - left) / CELL_W)):
            x, y = left + (col + 0.5) * CELL_W, top + (row + 0.5) * CELL_H
            found = tonearm(x, y) or scene(x, y, measured, estimated, today, turn)
            if found and found != BLANK:
                char, colour = found
                cells.setdefault(colour, {}).setdefault(round(y + 2.1, 1), []).append((round(x, 1), char))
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
          <clipPath id="card"><rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="8"/></clipPath>
        </defs>
        <style>
        text {{ fill: {TEXT}; }}
        .g text {{ font-family: {MONO}; font-weight: 400; font-size: {CELL_W / 0.6:.1f}px; text-anchor: middle; fill: inherit; }}
        .mono {{ font-family: {MONO}; font-weight: 400; font-size: 12px; }}
        .title {{ font-size: 19px; }}
        .small {{ font-size: 10px; font-weight: 400; letter-spacing: 0.12em; fill: {SUB}; }}
        .big {{ font-size: 27px; }}
        .note {{ font-size: 12px; fill: {SUB}; }}
        .row {{ font-size: 13.5px; }}
        .dim {{ fill: {DIM}; }}
        </style>''',
        f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="8" fill="{PAGE}" stroke="{BORDER}"/>',
    ]

    # the picture: one <text> per row and colour, each character placed by its own x
    out.append('<g clip-path="url(#card)">')
    for colour, by_row in picture(measured, estimated, today).items():
        out.append(f'<g class="g" fill="{colour}">')
        for y, chars in by_row.items():
            xs = " ".join(str(x) for x, _ in chars)
            text = "".join(c for _, c in chars).replace("&", "&amp;").replace("<", "&lt;")
            out.append(f'<text x="{xs}" y="{y}">{text}</text>')
        out.append("</g>")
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

    # the models, each with a thin bar: the longest for the most spent, each one a little fainter
    out.append(f'<text x="{x0}" y="184" class="small">TOP {len(n["top"])} MODELS</text>')
    out.append(f'<text x="{x1 - 84}" y="184" text-anchor="end" class="small">TOKENS</text>')
    out.append(f'<text x="{x1}" y="184" text-anchor="end" class="small">EST. COST</text>')
    biggest = n["top"][0][1]["cost"]
    for i, (name, m) in enumerate(n["top"]):
        y = 212 + i * 26
        mark = "~" if m["est"] else ""   # this row includes estimated use
        bar_x, bar_w = x0 + 176, 124
        out.append(f'<text x="{x0}" y="{y}" class="row dim">{i + 1:02d}</text>')
        out.append(f'<text x="{x0 + 30}" y="{y}" class="row">{name}</text>')
        out.append(f'<rect x="{bar_x}" y="{y - 8}" width="{bar_w}" height="6" rx="2" fill="{TRACK}"/>')
        out.append(f'<rect x="{bar_x}" y="{y - 8}" width="{max(3, bar_w * m["cost"] / biggest):.1f}" height="6" rx="2" '
                   f'fill="{BAR}" opacity="{1 - i * 0.14:.2f}"/>')
        out.append(f'<text x="{x1 - 84}" y="{y}" text-anchor="end" class="row" fill="{SUB}">{mark}{short(m["tokens"])}</text>')
        out.append(f'<text x="{x1}" y="{y}" text-anchor="end" class="row">{mark}{money(m["cost"])}</text>')

    # the tools, all on one line
    out.append(f'<text x="{x0}" y="352" class="small">TOOLS</text>')
    for i, (tool, tokens) in enumerate(tools(data, n["est_tokens"])):
        x = x0 + (0, 138, 244, 340)[i]
        out.append(f'<text x="{x:g}" y="378" class="row">{TOOLS.get(tool, tool.title())}'
                   f'<tspan class="note" dx="6">{tokens / all_tokens:.1%}</tspan></text>')

    out.append("</svg>")
    return "\n".join(out)


if __name__ == "__main__":
    svg = render(load(sys.argv[1] if len(sys.argv) > 1 else None))
    target = ASSETS / "vibe-vinyl.svg"
    target.write_text(svg, encoding="utf-8")
    print(f"wrote {target} ({len(svg) // 1024} KB)")
