"""Draws the trophies and the contributions graph for the profile README.

Reads public numbers from the GitHub API and writes assets/trophies*.svg and
assets/activity*.svg. Standard library only. Needs GITHUB_TOKEN and STATS_LOGIN.
"""
import base64
import datetime as dt
import json
import os
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "..", "assets")
GLYPHS = json.load(open(os.path.join(HERE, "glyphs.json")))

# Cup positions inside each picture: (x, y of the shelf edge), as fractions
CUPS = json.load(open(os.path.join(HERE, "cups.json")))
LABELS = ["Stars", "Contributions", "Pull requests", "Best day streak", "Followers"]


# ---------------------------------------------------------------- data

def ask(query, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": query, "variables": variables}).encode(),
        {"Authorization": "bearer " + os.environ["GITHUB_TOKEN"], "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        body = json.load(res)
    if body.get("errors"):
        raise SystemExit(f"GitHub API: {body['errors']}")
    return body["data"]["user"]


def fetch(login):
    user = ask(
        "query($l:String!){user(login:$l){createdAt followers{totalCount} pullRequests{totalCount}}}", l=login)
    stars, after = 0, None
    while True:
        page = ask(
            "query($l:String!,$a:String){user(login:$l){repositories(first:100,after:$a,ownerAffiliations:OWNER,"
            "isFork:false){nodes{stargazerCount} pageInfo{hasNextPage endCursor}}}}", l=login, a=after)["repositories"]
        stars += sum(n["stargazerCount"] for n in page["nodes"])
        if not page["pageInfo"]["hasNextPage"]:
            break
        after = page["pageInfo"]["endCursor"]

    today = dt.datetime.now(dt.timezone.utc).date()
    days, total = {}, 0
    for year in range(int(user["createdAt"][:4]), today.year + 1):
        calendar = ask(
            "query($l:String!,$f:DateTime!,$t:DateTime!){user(login:$l){contributionsCollection(from:$f,to:$t){"
            "contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}}}",
            l=login, f=f"{year}-01-01T00:00:00Z", t=f"{year}-12-31T23:59:59Z",
        )["contributionsCollection"]["contributionCalendar"]
        total += calendar["totalContributions"]
        for week in calendar["weeks"]:
            for day in week["contributionDays"]:
                date = dt.date.fromisoformat(day["date"])
                if date <= today:
                    days[date] = day["contributionCount"]

    print("total", total, "sum of days", sum(days.values()), "last days", [days[d] for d in sorted(days)[-3:]])
    best = run = 0
    for date in sorted(days):
        run = run + 1 if days[date] else 0
        best = max(best, run)
    return {
        "cups": [stars, total, user["pullRequests"]["totalCount"], best, user["followers"]["totalCount"]],
        "days": days,
        "today": today,
    }


# ---------------------------------------------------------------- drawing

def width(s, size):
    return sum(GLYPHS["text"][c][0] for c in s) * size / 100


def text(s, x, y, size, fill="#fff", anchor="start"):
    """Text as outlines, because an SVG shown as an image cannot load fonts."""
    x -= {"start": 0, "middle": width(s, size) / 2, "end": width(s, size)}[anchor]
    parts, pen = [], 0
    for c in s:
        advance, path = GLYPHS["text"][c]
        if path:
            parts.append(f'<path transform="translate({pen:.1f})" d="{path}"/>')
        pen += advance
    return f'<g transform="translate({x:.1f} {y:.1f}) scale({size / 100:.3f})" fill="{fill}">{"".join(parts)}</g>'


STEP = 130  # distance between two digits on a counter wheel


def counter(n, cx, y, size, key):
    """A number whose digits roll up to their value when the picture appears."""
    s = f"{n:,}"
    num = GLYPHS["num"]
    total = sum(num[c][0] for c in s)
    k = size / 100
    out, pen = [], 0
    for i, c in enumerate(s):
        if c == ",":
            out.append(f'<path transform="translate({pen:.1f})" d="{num[c][1]}"/>')
        else:
            out.append(f'<g transform="translate({pen:.1f})"><use href="#wheel" class="w" style="--to:{-int(c) * STEP}px;'
                       f'animation-delay:{0.15 * key + 0.09 * i:.2f}s"/></g>')
        pen += num[c][0]
    return (f'<g transform="translate({cx - total * k / 2:.1f} {y:.1f}) scale({k:.3f})" fill="#fff">'
            f'<g clip-path="url(#row)">{"".join(out)}</g></g>')


def trophies(cups, mode):
    w, h, num, lab, dy_num, dy_lab, r = {"wide": (1440, 430, 44, 23, 72, 106, 34), "mobile": (900, 900, 56, 31, 84, 125, 42)}[mode]
    image = base64.b64encode(open(os.path.join(HERE, f"cups-{mode}.webp"), "rb").read()).decode()
    alt = ", ".join(f"{label}: {n:,}" for label, n in zip(LABELS, cups))
    wheel = "".join(f'<path transform="translate(0 {d * STEP})" d="{GLYPHS["num"][str(d)][1]}"/>' for d in range(10))
    body = "".join(
        counter(n, x * w, y * h + dy_num, num, i) + text(label, x * w, y * h + dy_lab, lab, "#C9D8E2", "middle")
        for i, (n, label, (x, y)) in enumerate(zip(cups, LABELS, CUPS[mode])))
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{alt}">'
        "<style>.w{transform:translateY(var(--to));animation:roll 1.8s cubic-bezier(.16,.84,.3,1) both}"
        "@keyframes roll{from{transform:translateY(0)}}@media (prefers-reduced-motion:reduce){.w{animation:none}}</style>"
        f'<defs><g id="wheel">{wheel}</g><clipPath id="row"><rect x="-10" y="-88" width="900" height="112"/></clipPath>'
        f'<clipPath id="edge"><rect width="{w}" height="{h}" rx="{r}"/></clipPath></defs>'
        f'<g clip-path="url(#edge)"><image width="{w}" height="{h}" href="data:image/webp;base64,{image}"/>{body}</g></svg>')


def nice_top(v):
    """The next clean axis maximum that splits into four whole steps."""
    step = 1
    while True:
        for m in (1, 2, 2.5, 5):
            if step * m * 4 >= v and step * m == int(step * m):
                return int(step * m * 4)
        step *= 10


def activity(days, today, mode):
    w, h, title, tick, left, line, r = {"wide": (1440, 430, 27, 20, 84, 3.6, 34), "mobile": (900, 560, 36, 28, 92, 5, 42)}[mode]
    # 52 full seven-day weeks ending today, so the last point is never a part-week
    ends = [today - dt.timedelta(days=7 * i) for i in range(51, -1, -1)]
    weeks = [sum(days.get(e - dt.timedelta(days=d), 0) for d in range(7)) for e in ends]
    top = nice_top(max(weeks) * 1.12)  # leaves room for the peak label
    x0, x1, y0, y1 = left, w - 44, title * 3.9, h - tick * 2.9
    px = lambda i: x0 + (x1 - x0) * i / 51
    py = lambda v: y1 - (y1 - y0) * v / top
    muted, out = "#9FB6C6", []
    for i in range(5):
        v = top * i // 4
        out.append(f'<path d="M{x0} {py(v):.1f}H{x1}" stroke="{"#3A4D6B" if i == 0 else "#1C2A4A"}" stroke-width="1.5"/>')
        out.append(text(f"{v:,}", x0 - 14, py(v) + tick * .36, tick, muted, "end"))
    seen, last_x = None, -1e9
    for i, e in enumerate(ends):
        if e.month != seen:
            first, seen = seen is None, e.month
            if not first and px(i) - last_x > (90 if mode == "wide" else 118) and px(i) < x1 - tick:
                out.append(text(e.strftime("%b") + (f" {e.year}" if e.month == 1 else ""), px(i), y1 + tick * 1.75, tick, muted, "middle"))
                last_x = px(i)
    d = "M" + "L".join(f"{px(i):.1f} {py(v):.1f}" for i, v in enumerate(weeks))
    peak = max(range(52), key=lambda i: weeks[i])
    out.append(f'<path class="area" d="{d}V{y1:.1f}H{x0}Z" fill="#14A79C" fill-opacity=".14"/>')
    out.append(f'<path class="line" pathLength="1" d="{d}" fill="none" stroke="#14A79C" stroke-width="{line}" stroke-linejoin="round" stroke-linecap="round"/>')
    marks = []
    for i in dict.fromkeys((peak, 51)):
        marks.append(f'<circle cx="{px(i):.1f}" cy="{py(weeks[i]):.1f}" r="{line * 2.1:.1f}" fill="#14A79C" stroke="#0A1430" stroke-width="{line * .9:.1f}"/>')
    if weeks[peak]:
        side = "start" if px(peak) < x0 + 60 else "end" if px(peak) > x1 - 60 else "middle"
        marks.append(text(f"{weeks[peak]:,}", px(peak), py(weeks[peak]) - tick * .85, tick * 1.15, "#fff", side))
    total = sum(weeks)
    head = text("Contributions per week", 40, title * 1.95, title) + text(
        f"{total:,} in the last 12 months", w - 40, title * 1.95, title * .82, muted, "end")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
        f'aria-label="Contributions per week: {total:,} in the last 12 months, best week {weeks[peak]:,}">'
        "<style>.line{stroke-dasharray:1;animation:draw 2.6s ease-out both}.area,.marks{animation:show .8s 2s both}"
        "@keyframes draw{from{stroke-dashoffset:1}}@keyframes show{from{opacity:0}}"
        "@media (prefers-reduced-motion:reduce){*{animation:none!important}}</style>"
        f'<rect width="{w}" height="{h}" rx="{r}" fill="#0A1430"/>{head}{"".join(out)}<g class="marks">{"".join(marks)}</g></svg>')


def main():
    data = fetch(os.environ["STATS_LOGIN"])
    print(dict(zip(LABELS, data["cups"])))
    for mode, suffix in (("wide", ""), ("mobile", "-mobile")):
        for name, svg in (("trophies", trophies(data["cups"], mode)), ("activity", activity(data["days"], data["today"], mode))):
            with open(os.path.join(OUT, f"{name}{suffix}.svg"), "w") as f:
                f.write(svg)


if __name__ == "__main__":
    main()
