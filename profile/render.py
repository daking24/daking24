#!/usr/bin/env python3
"""
profile/render.py  -  generates every animated SVG card for the GitHub profile README.

  python profile/render.py            # animated cards -> profile/cards/*.svg
  STATIC=1 python profile/render.py   # final frame only (no CSS keyframes, no SMIL)

Data: GitHub GraphQL (needs GITHUB_TOKEN). Without a token or network it falls back to
clearly labelled SAMPLE data so the layout can still be checked.
Everything is self-contained: no JavaScript, fonts subset + embedded as base64 WOFF.
"""
import base64, datetime as dt, io, json, math, os, random, re, sys
import urllib.error, urllib.request
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
OUT = Path(os.environ.get("OUT_DIR", ROOT / "cards"))
STATIC = os.environ.get("STATIC") == "1"
TOKEN = os.environ.get("GITHUB_TOKEN", "")

# ----------------------------------------------------------------------------------------
#  CONFIG  -  edit this block, everything else follows
#  Anything marked TODO is a placeholder I could not know. Replace before you push.
# ----------------------------------------------------------------------------------------
CFG = dict(
    user="DAKING24",
    name="King David Ajayi",
    roles=["Backend Engineer", "AI & LLM Builder", "Full-Stack Engineer", "CTO @ Hy-Initiative"],
    location="Abuja, Nigeria",
    college="University of Jos  ·  BSc Computer Science  ·  2017 – 2023",
    learning="Learning: RAG pipelines, LLM agents & Flutter",
    status="currently shipping",
    links=dict(
        github="https://github.com/DAKING24",
        linkedin="https://www.linkedin.com/in/King-David-Ajayi",
        x="https://x.com/DAKING24",
        email="mailto:TODO-your-email@example.com",            # TODO
        portfolio="https://TODO-your-portfolio.example.com",   # TODO
        leetcode="https://leetcode.com/u/TODO-leetcode-username",  # TODO
        dove="https://TODO-dove-tech-services.example.com",    # TODO
    ),
    # tech logos orbiting the avatar
    orbit=["python", "nextdotjs", "flutter", "docker", "aws", "fastapi", "claude", "react"],
    # 36 tools on three rings (simple-icons keys, plus drawn 'aws')
    rings=[
        ("backend", "#FF8A3D", ["python", "fastapi", "django", "laravel", "php", "nodedotjs",
                                "postgresql", "mysql", "sqlite", "redis", "celery", "supabase"]),
        ("frontend + mobile", "#FFD45C", ["nextdotjs", "react", "typescript", "javascript", "html5", "css",
                                          "tailwindcss", "flutter", "dart", "figma", "vercel", "netlify"]),
        ("ai + infra", "#8FD694", ["docker", "aws", "git", "github", "githubactions", "linux",
                                   "nginx", "claude", "langchain", "ollama", "huggingface", "pytorch"]),
    ],
    projects=[
        dict(repo="onlinebookclub-redesign", color="#FF8A3D", lang="HTML / CSS / JS", dot="#E34F26",
             desc="Spec redesign of OnlineBookClub.org, shipped as a live Netlify concept for the site owner.",
             tech=["html5", "css", "javascript", "netlify"], chip="Public", url=None),
        dict(repo="king-rf-backtest-lab", color="#FF9EB1", lang="Python", dot="#3776AB",
             desc="Monte Carlo backtesting harness that proved a retail Rise/Fall bot has a -2.9% edge. Math first.",
             tech=["python", "numpy", "pandas", "docker"], chip="Public", url=None),
        dict(repo="body-mind-soul", color="#8FD694", lang="JavaScript", dot="#F7DF1E",
             desc="Self-care routine app: bodyweight plans, a Mind Gym with XP and streaks, and a daily Soul tab.",
             tech=["html5", "javascript", "css"], chip="Public", url=None),
        dict(repo="cinema-hub", color="#FFD45C", lang="Dart", dot="#0175C2",
             desc="One Android-first app for showtimes and tickets across every cinema. Designed, not coded yet.",
             tech=["flutter", "dart", "python"], chip="Concept", url=None),
    ],
    highlights=[
        ("Government work", "Shipped software for federal government programmes through Hy-Initiative.", "Gov", "#FF8A3D", "gov"),
        ("Assistant CTO to CTO", "Backend lead, then assistant CTO, now the official CTO at Hy-Initiative.", "Leadership", "#FF9EB1", "crown"),
        ("Client builds", "Side applications for clients delivered under Dove Tech Services.", "Dove Tech", "#8FD694", "brief"),
        ("Creative burst", "A year of shipping ideas: AI assistants, RPG apps, redesigns and more.", "Side projects", "#FFD45C", "spark"),
    ],
)

# ----------------------------------------------------------------------------------------
#  palette
# ----------------------------------------------------------------------------------------
CARD, BORDER = "#0F1012", "#26292E"
TEXT, MUTED = "#F3EEE6", "#A29C94"
TANG, BUTTER, SAGE, BLUSH = "#FF8A3D", "#FFD45C", "#8FD694", "#FF9EB1"
HEAT = ["#1C1E22", "#2E4429", "#4C7A38", "#8FD694", "#FFD45C", "#FF8A3D"]
DARK = "#151618"
FULL_W, HALF_W = 1280, 630

# ----------------------------------------------------------------------------------------
#  fonts: measure with hmtx, subset to the exact characters used, embed as base64 WOFF
# ----------------------------------------------------------------------------------------
FONT_FILES = {
    "b5": ("BG", 500, "bricolage-grotesque-latin-500-normal.woff"),
    "b7": ("BG", 700, "bricolage-grotesque-latin-700-normal.woff"),
    "b8": ("BG", 800, "bricolage-grotesque-latin-800-normal.woff"),
    "m4": ("FM", 400, "fragment-mono-latin-400-normal.woff"),
}
_missing = set()


class FontM:
    def __init__(self, path):
        self.path = path
        f = TTFont(path)
        self.upm = f["head"].unitsPerEm
        self.cmap = f.getBestCmap()
        self.hmtx = f["hmtx"]

    def width(self, s, size, ls=0.0):
        w = 0.0
        for ch in s:
            g = self.cmap.get(ord(ch))
            if g is None:
                _missing.add(ch)
                w += 0.6 * size
            else:
                w += self.hmtx[g][0] / self.upm * size
            w += ls
        return w


FONTS = {k: FontM(ROOT / "fonts" / v[2]) for k, v in FONT_FILES.items()}


def W(font, s, size, ls=0.0):
    return FONTS[font].width(s, size, ls)


def subset_b64(font, chars):
    opts = subset.Options()
    opts.flavor = "woff"
    opts.layout_features = []          # no kerning/ligatures, so measured widths are exact
    opts.name_IDs = []
    opts.hinting = False
    opts.notdef_outline = False
    f = TTFont(FONTS[font].path)
    sub = subset.Subsetter(opts)
    sub.populate(text="".join(sorted(chars)))
    sub.subset(f)
    f.flavor = "woff"
    buf = io.BytesIO()
    f.save(buf)
    return base64.b64encode(buf.getvalue()).decode()


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


def f1(x):
    """compact float"""
    s = f"{x:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def wrap(font, text, size, maxw):
    lines, cur = [], ""
    for word in text.split():
        t = (cur + " " + word).strip()
        if W(font, t, size) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def lum(hexc):
    h = hexc.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def darken_brand(hexc):
    h = hexc.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    k = 1.0
    if lum(h) > 0.55:
        k = 0.55
    elif lum(h) > 0.42:
        k = 0.78
    return "#%02X%02X%02X" % (int(r * k), int(g * k), int(b * k))


def mix(a, b, t):
    a, b = a.lstrip("#"), b.lstrip("#")
    if len(a) == 3:
        a = "".join(ch * 2 for ch in a)
    if len(b) == 3:
        b = "".join(ch * 2 for ch in b)
    ca = [int(a[i:i + 2], 16) for i in (0, 2, 4)]
    cb = [int(b[i:i + 2], 16) for i in (0, 2, 4)]
    return "#%02X%02X%02X" % tuple(int(ca[i] + (cb[i] - ca[i]) * t) for i in range(3))


ICONS = json.loads((ROOT / "icons.json").read_text())


def font_outline(fkey, text, size, x0, y0):
    """SVG path of `text` taken from the font's own glyph outlines (y flipped)"""
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen
    tt = TTFont(ROOT / "fonts" / FONT_FILES[fkey][2])
    gs, cm, upm = tt.getGlyphSet(), tt.getBestCmap(), tt["head"].unitsPerEm
    sc = size / upm
    pen = SVGPathPen(gs, ntos=lambda v: ("%.2f" % v).rstrip("0").rstrip("."))
    x = x0
    for ch in text:
        g = cm[ord(ch)]
        gs[g].draw(TransformPen(pen, (sc, 0, 0, -sc, x, y0)))
        x += tt["hmtx"][g][0] * sc
    return pen.getCommands(), x - x0


# simple-icons no longer ships the AWS mark: draw "aws" from Bricolage outlines + an original smile
_aw, _aww = font_outline("b8", "aws", 12.5, 0, 12.6)
_aw, _aww = font_outline("b8", "aws", 12.5, (24 - _aww) / 2, 12.6)
ICONS["aws"] = dict(title="AWS", hex="232F3E", drawn=True,
                    path=_aw + "M3.4 16.2c5 3.4 12.2 3.4 17.2.1.5-.3.9.3.4.7-5.3 4-13.4 3.9-18-.1-.4-.4-.1-1 .4-.7zM19.4 17.4l3-.5-1 2.7z")


def icon(key):
    return ICONS[key]


# ----------------------------------------------------------------------------------------
#  Card: collects text (for subsetting), defs, css, smil and renders a standalone SVG
# ----------------------------------------------------------------------------------------
class Card:
    def __init__(self, name, w, h, frame=True):
        self.name, self.w, self.h, self.frame = name, w, h, frame
        self.defs, self.parts, self.css, self.anim_css = [], [], [], []
        self.chars = {k: set(" ") for k in FONT_FILES}
        self._id = 0
        self.has_motion = False

    def uid(self, p="i"):
        self._id += 1
        return f"{p}{self._id}"

    def add(self, s):
        self.parts.append(s)

    def d(self, s):
        self.defs.append(s)

    def style(self, s):
        self.css.append(s)

    def anim(self, s):
        if not STATIC:
            self.anim_css.append(s)

    def motion(self, animated, static):
        """SMIL cannot be switched off from CSS, so every SMIL part gets a static twin:
        .mo (animated) is hidden and .st (static) is shown under prefers-reduced-motion."""
        if STATIC:
            return static
        self.has_motion = True
        return f'<g class="mo">{animated}</g><g class="st">{static}</g>'

    def use_chars(self, font, s):
        self.chars[font].update(s)

    def text(self, x, y, s, font="b7", size=16, fill=TEXT, anchor="start", extra="", ls=0):
        self.use_chars(font, s)
        fam, wt, _ = FONT_FILES[font]
        lsa = f' letter-spacing="{f1(ls)}"' if ls else ""
        return (f'<text x="{f1(x)}" y="{f1(y)}" font-family="{fam}" font-weight="{wt}" '
                f'font-size="{f1(size)}" fill="{fill}" text-anchor="{anchor}"{lsa} {extra}>{esc(s)}</text>')

    def svg(self):
        fonts = []
        for k, cs in self.chars.items():
            if len(cs) > 1:
                fam, wt, _ = FONT_FILES[k]
                fonts.append(f'@font-face{{font-family:"{fam}";font-weight:{wt};font-style:normal;'
                             f'src:url(data:font/woff;base64,{subset_b64(k, cs)}) format("woff")}}')
        css = "".join(fonts) + "text{font-kerning:none;text-rendering:geometricPrecision}" + "".join(self.css)
        if self.anim_css and not STATIC:
            css += "@media (prefers-reduced-motion:no-preference){" + "".join(self.anim_css) + "}"
        if self.has_motion and not STATIC:
            css += ".st{display:none}@media (prefers-reduced-motion:reduce){.mo{display:none}.st{display:inline}}"
        w, h = self.w, self.h
        body = "".join(self.parts)
        frame = ""
        if self.frame:
            frame = (f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="18" fill="{CARD}" stroke="{BORDER}"/>')
            self.d(f'<clipPath id="frameclip"><rect width="{w}" height="{h}" rx="18"/></clipPath>')
            body = f'<g clip-path="url(#frameclip)">{body}</g>'
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
                f'role="img" aria-label="{esc(self.name)}"><title>{esc(self.name)}</title>'
                f'<style>{css}</style><defs>{"".join(self.defs)}</defs>{frame}{body}</svg>')

    def write(self):
        OUT.mkdir(parents=True, exist_ok=True)
        s = self.svg()
        (OUT / f"{self.name}.svg").write_text(s, encoding="utf-8")
        print(f"  {self.name+'.svg':28s} {len(s)/1024:7.1f} KB")
        return s


def kf(name, stops):
    """stops: list of (percent, 'css declarations')"""
    return f"@keyframes {name}{{" + "".join(f"{f1(p)}%{{{d}}}" for p, d in stops) + "}"


def section_title(c, title, tag, x=40, y=56, sample=False, right=None):
    c.add(c.text(x, y, f"// {tag}", "m4", 13, TANG, ls=0.5))
    c.add(c.text(x, y + 32, title, "b8", 28, TEXT))
    if sample:
        sample_chip(c, c.w - 40)
    if right:
        c.add(c.text(c.w - 40, y + 30, right, "m4", 13, MUTED, "end"))


def sample_chip(c, xr, y=34):
    t = "SAMPLE DATA"
    wv = W("m4", t, 11, 1) + 20
    c.add(f'<rect x="{f1(xr - wv)}" y="{y}" width="{f1(wv)}" height="22" rx="11" fill="none" stroke="{BUTTER}" '
          f'stroke-dasharray="3 3" opacity=".85"/>')
    c.add(c.text(xr - wv / 2, y + 15, t, "m4", 11, BUTTER, "middle", ls=1))


# ----------------------------------------------------------------------------------------
#  glossy cream 3D ball carrying a brand logo (shared gradients per card)
# ----------------------------------------------------------------------------------------
def ball_gradients(c):
    c.d('<radialGradient id="gBall" cx=".36" cy=".3" r=".9"><stop offset="0" stop-color="#FFFFFF"/>'
        '<stop offset=".45" stop-color="#EFE7D8"/><stop offset="1" stop-color="#B7AD9E"/></radialGradient>')
    c.d('<radialGradient id="gRim" cx=".5" cy=".5" r=".5"><stop offset=".68" stop-color="#3A2C1C" stop-opacity="0"/>'
        '<stop offset="1" stop-color="#3A2C1C" stop-opacity=".5"/></radialGradient>')
    c.d('<radialGradient id="gSpec" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#fff" stop-opacity=".95"/>'
        '<stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>')
    c.d('<filter id="fSoft" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="2.6"/></filter>')


def ball(c, key, r, shadow=True):
    """returns the id of a <g> centred on 0,0 with radius r (defined once per card)"""
    gid = f"ball_{key}_{int(r)}"
    if any(f'id="{gid}"' in x for x in c.defs):
        return gid
    ic = icon(key)
    s = r * 1.04
    col = darken_brand(ic["hex"])
    sh = (f'<ellipse cx="0" cy="{f1(r * 1.06)}" rx="{f1(r * .78)}" ry="{f1(r * .2)}" fill="#000" opacity=".6" '
          f'filter="url(#fSoft)"/>') if shadow else ""
    c.d(f'<g id="{gid}">{sh}<circle r="{f1(r)}" fill="url(#gBall)"/><circle r="{f1(r)}" fill="url(#gRim)"/>'
        f'<path transform="translate({f1(-s / 2)} {f1(-s / 2)}) scale({f1(s / 24)})" d="{ic["path"]}" fill="{col}"/>'
        f'<ellipse cx="{f1(-r * .34)}" cy="{f1(-r * .5)}" rx="{f1(r * .4)}" ry="{f1(r * .22)}" '
        f'transform="rotate(-30 {f1(-r * .34)} {f1(-r * .5)})" fill="url(#gSpec)"/></g>')
    return gid


def logo(key, x, y, size, fill):
    ic = icon(key)
    return (f'<path transform="translate({f1(x)} {f1(y)}) scale({f1(size / 24)})" d="{ic["path"]}" fill="{fill}"/>')


# ----------------------------------------------------------------------------------------
#  data: GitHub GraphQL  ->  dict;   fallback: clearly labelled sample data
# ----------------------------------------------------------------------------------------
def gh_graphql(query, variables=None):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables or {}}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json", "User-Agent": "profile-cards"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        out = json.loads(r.read())
    if "errors" in out and not out.get("data"):
        raise RuntimeError(out["errors"])
    return out["data"]


def live_data(user):
    q = """query($login:String!){ user(login:$login){
      name login createdAt
      followers{totalCount}
      repositories(ownerAffiliations:OWNER,isFork:false,first:100,orderBy:{field:STARGAZERS,direction:DESC}){
        totalCount nodes{stargazerCount languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name color}}}}}
      repositoriesContributedTo(first:1,contributionTypes:[COMMIT,ISSUE,PULL_REQUEST,REPOSITORY]){totalCount}
      pullRequests{totalCount} issues{totalCount}
      contributionsCollection{ totalCommitContributions restrictedContributionsCount
        contributionCalendar{ totalContributions weeks{ contributionDays{ date contributionCount weekday } } } }
    }}"""
    u = gh_graphql(q, {"login": user})["user"]
    created = dt.datetime.fromisoformat(u["createdAt"].replace("Z", "+00:00"))
    now = dt.datetime.now(dt.timezone.utc)
    # lifetime commits = one aliased contributionsCollection per calendar year
    parts = []
    for y in range(created.year, now.year + 1):
        parts.append(f'y{y}:contributionsCollection(from:"{y}-01-01T00:00:00Z",to:"{y}-12-31T23:59:59Z")'
                     f'{{totalCommitContributions restrictedContributionsCount}}')
    ycom = gh_graphql("query($l:String!){user(login:$l){" + " ".join(parts) + "}}", {"l": user})["user"]
    commits = sum(v["totalCommitContributions"] + v["restrictedContributionsCount"] for v in ycom.values())
    cal = u["contributionsCollection"]["contributionCalendar"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    langs = {}
    stars = 0
    for n in u["repositories"]["nodes"]:
        stars += n["stargazerCount"]
        for e in n["languages"]["edges"]:
            nm = e["node"]["name"]
            langs.setdefault(nm, [0, e["node"]["color"]])[0] += e["size"]
    return dict(
        sample=False, name=u["name"] or user, created=created.date().isoformat(),
        followers=u["followers"]["totalCount"], stars=stars, repos=u["repositories"]["totalCount"],
        contributed=u["repositoriesContributedTo"]["totalCount"], prs=u["pullRequests"]["totalCount"],
        issues=u["issues"]["totalCount"], commits=commits, year_total=cal["totalContributions"],
        days=[dict(date=d["date"], n=d["contributionCount"], wd=d["weekday"]) for d in days],
        langs=sorted(([k, v[0], v[1]] for k, v in langs.items()), key=lambda x: -x[1]),
        reviews=0,
    )


def sample_data(user):
    rnd = random.Random(24)
    today = dt.date.today()
    start = today - dt.timedelta(days=today.weekday() + 1 if today.weekday() != 6 else 0)  # last Sunday
    start = start - dt.timedelta(weeks=52)
    days = []
    d = start
    while d <= today:
        base = 0
        wk = d.weekday()
        if wk < 5 and rnd.random() < 0.72:
            base = int(rnd.expovariate(1 / 4.2))
        elif rnd.random() < 0.25:
            base = int(rnd.expovariate(1 / 2.0))
        if dt.date(today.year, 6, 1) <= d <= dt.date(today.year, 9, 15):
            base = int(base * 1.7) + (1 if rnd.random() < .3 else 0)
        days.append(dict(date=d.isoformat(), n=min(base, 28), wd=(d.weekday() + 1) % 7))
        d += dt.timedelta(days=1)
    return dict(
        sample=True, name=CFG["name"], created="2019-03-14", followers=86, stars=41, repos=38, contributed=19,
        prs=64, issues=17, commits=2140, year_total=sum(x["n"] for x in days), days=days, reviews=0,
        langs=[["Python", 5200000, "#3572A5"], ["JavaScript", 2300000, "#f1e05a"], ["PHP", 1500000, "#4F5D95"],
               ["TypeScript", 980000, "#3178c6"], ["Dart", 640000, "#00B4AB"], ["HTML", 420000, "#e34c26"],
               ["CSS", 260000, "#563d7c"]],
    )


def get_data():
    user = CFG["user"]
    if TOKEN:
        try:
            d = live_data(user)
            print("data: live GitHub GraphQL")
            return d
        except Exception as e:  # noqa
            print("data: GraphQL failed ->", repr(e)[:160])
    else:
        print("data: no GITHUB_TOKEN")
    print("data: USING SAMPLE DATA (every data card is labelled SAMPLE DATA)")
    return sample_data(user)


def heat_level_fn(days):
    nz = sorted(d["n"] for d in days if d["n"] > 0)
    if not nz:
        return lambda n: 0
    qs = [nz[min(len(nz) - 1, int(len(nz) * p))] for p in (0.2, 0.4, 0.6, 0.8)]

    def lvl(n):
        if n <= 0:
            return 0
        if n <= qs[0]:
            return 1
        if n <= qs[1]:
            return 2
        if n <= qs[2]:
            return 3
        if n <= qs[3]:
            return 4
        return 5
    return lvl


def streaks(days):
    cur = 0
    ds = days[:]
    i = len(ds) - 1
    if ds and ds[i]["n"] == 0:      # today may still be empty
        i -= 1
    end_cur = ds[i]["date"] if i >= 0 else None
    while i >= 0 and ds[i]["n"] > 0:
        cur += 1
        i -= 1
    start_cur = ds[i + 1]["date"] if cur else None
    best, run, bs, be, rs = 0, 0, None, None, None
    for k, d in enumerate(ds):
        if d["n"] > 0:
            if run == 0:
                rs = d["date"]
            run += 1
            if run > best:
                best, bs, be = run, rs, d["date"]
        else:
            run = 0
    return dict(cur=cur, cur_start=start_cur, cur_end=end_cur, best=best, best_start=bs, best_end=be)


def rank_of(d):
    exp = lambda x: 1 - 2 ** -x
    logn = lambda x: x / (1 + x)
    tw = 2 + 3 + 1 + 1 + 4 + 1
    r = 1 - (2 * exp(d["commits"] / 250) + 3 * exp(d["prs"] / 50) + 1 * exp(d["issues"] / 25) +
             1 * exp(d["reviews"] / 2) + 4 * logn(d["stars"] / 50) + 1 * logn(d["followers"] / 10)) / tw
    pct = r * 100
    for lim, lab in ((1, "S"), (12.5, "A+"), (25, "A"), (37.5, "A-"), (50, "B+")):
        if pct <= lim:
            return lab, pct
    return "B", pct


def fmt(n):
    return f"{int(n):,}"


def short(d):
    if not d:
        return "-"
    x = dt.date.fromisoformat(d)
    return x.strftime("%b ") + str(x.day)


# ----------------------------------------------------------------------------------------
#  avatar
# ----------------------------------------------------------------------------------------
def get_avatar(user, size=480):
    try:
        req = urllib.request.Request(f"https://avatars.githubusercontent.com/{user}?s={size}",
                                     headers={"User-Agent": "profile-cards"})
        with urllib.request.urlopen(req, timeout=20) as r:
            im = Image.open(io.BytesIO(r.read())).convert("RGB")
        print("avatar: fetched from avatars.githubusercontent.com")
        return im.resize((size, size), Image.LANCZOS), False
    except Exception as e:  # noqa
        print("avatar: fetch failed ->", repr(e)[:100], "| using stand-in avatar")
    im = Image.new("RGB", (size, size))
    px = im.load()
    for y in range(size):
        for x in range(size):
            t = (x * .6 + y * .4) / size
            r = int(255 * (1 - t) + 143 * t)
            g = int(138 * (1 - t) + 214 * t)
            b = int(61 * (1 - t) + 148 * t)
            px[x, y] = (r, g, b)
    dr = ImageDraw.Draw(im)
    dr.ellipse((size * .3, size * .16, size * .7, size * .56), fill=(30, 24, 20))
    dr.pieslice((size * .12, size * .5, size * .88, size * 1.3), 180, 360, fill=(30, 24, 20))
    return im, True


# ========================================================================================
#  (1) HEADER
# ========================================================================================
def jpeg_b64(im, size, q=82):
    b = io.BytesIO()
    im.resize((size, size), Image.LANCZOS).save(b, "JPEG", quality=q, optimize=True)
    return base64.b64encode(b.getvalue()).decode()


def icon_pin(x, y, col):
    return (f'<g transform="translate({f1(x)} {f1(y)})" fill="none" stroke="{col}" stroke-width="1.7" '
            f'stroke-linecap="round" stroke-linejoin="round"><path d="M9 1.8a5.2 5.2 0 0 0-5.2 5.2c0 3.8 5.2 9.2 5.2 9.2s5.2-5.4 5.2-9.2A5.2 5.2 0 0 0 9 1.8z"/>'
            f'<circle cx="9" cy="7" r="1.9"/></g>')


def icon_cap(x, y, col):
    return (f'<g transform="translate({f1(x)} {f1(y)})" fill="none" stroke="{col}" stroke-width="1.7" '
            f'stroke-linecap="round" stroke-linejoin="round"><path d="M1 6.5 9 2.5l8 4-8 4z"/>'
            f'<path d="M4.5 8.6v3.6c0 1.2 2 2.3 4.5 2.3s4.5-1.1 4.5-2.3V8.6"/></g>')


def icon_book(x, y, col):
    return (f'<g transform="translate({f1(x)} {f1(y)})" fill="none" stroke="{col}" stroke-width="1.7" '
            f'stroke-linecap="round" stroke-linejoin="round"><path d="M2.5 3h4.8A2.2 2.2 0 0 1 9 3.9a2.2 2.2 0 0 1 1.7-.9h4.8v10.6h-4.8A2.2 2.2 0 0 0 9 14.5a2.2 2.2 0 0 0-1.7-.9H2.5z"/>'
            f'<path d="M9 3.9v10.6"/></g>')


def typewriter(c, x, y, roles, size, fill=TEXT, slot=4.0, type_s=1.3):
    """SMIL typewriter: a clip rect per role grows char by char (exact hmtx widths); one block cursor follows."""
    n = len(roles)
    total = slot * n
    ch_h = size * 1.02
    cw = W("m4", "M", size)
    out = []
    cur_times, cur_x = [(0.0, 0.0)], []
    cursor_pts = []
    for i, role in enumerate(roles):
        cid = c.uid("tw")
        full = W("m4", role, size)
        pts = [(0.0, 0.0)]
        t0 = i * slot + 0.25
        L = len(role)
        for k in range(1, L + 1):
            pts.append((t0 + k / L * type_s, W("m4", role[:k], size)))
        pts.append((i * slot + slot - 0.45, 0.0))           # erase
        # normalise into a single timeline 0..total
        pts.sort(key=lambda p: p[0])
        times = [0.0]
        vals = [0.0]
        for tt, vv in pts[1:]:
            times.append(tt)
            vals.append(vv)
        times.append(total)
        vals.append(vals[-1])
        kt = ";".join(f1(t / total) if 0 < t < total else ("0" if t <= 0 else "1") for t in times)
        # keyTimes must be strictly increasing and start 0 / end 1
        clean_t, clean_v = [], []
        last = -1
        for tt, vv in zip(times, vals):
            tn = tt / total
            if tn <= last:
                tn = last + 1e-6
            clean_t.append(min(tn, 1.0))
            clean_v.append(vv)
            last = tn
        clean_t[0], clean_t[-1] = 0.0, 1.0
        kts = ";".join(f"{v:.5f}" for v in clean_t)
        vls = ";".join(f1(v) for v in clean_v)
        c.d(f'<clipPath id="{cid}"><rect x="{f1(x)}" y="{f1(y - size)}" width="{f1(full if STATIC and i == 0 else 0)}" height="{f1(size * 1.5)}">'
            + ("" if STATIC else f'<animate attributeName="width" calcMode="discrete" dur="{total}s" repeatCount="indefinite" keyTimes="{kts}" values="{vls}"/>')
            + '</rect></clipPath>')
        out.append(c.text(x, y, role, "m4", size, fill, extra=f'clip-path="url(#{cid})"'))
        # cursor path (global timeline)
        for tt, vv in zip(clean_t, clean_v):
            cursor_pts.append((tt, vv))
    cursor_pts.sort(key=lambda p: p[0])
    # merge duplicates keeping order, force first=0,last=1
    kt, vs = [], []
    last = -1
    for tt, vv in cursor_pts:
        if tt <= last:
            tt = last + 1e-6
        kt.append(min(tt, 1.0))
        vs.append(x + vv + 3)
        last = tt
    kt[0], kt[-1] = 0.0, 1.0
    cx0 = x + (W("m4", roles[0], size) + 3 if STATIC else 3)
    cur = (f'<rect class="blink" x="{f1(cx0)}" y="{f1(y - size * .86)}" width="{f1(cw * .62)}" height="{f1(ch_h)}" fill="{TANG}">'
           + ("" if STATIC else f'<animate attributeName="x" calcMode="discrete" dur="{total}s" repeatCount="indefinite" '
              f'keyTimes="{";".join(f"{v:.5f}" for v in kt)}" values="{";".join(f1(v) for v in vs)}"/>')
           + '</rect>')
    c.anim("@keyframes blink{0%,49%{opacity:1}50%,100%{opacity:0}}.blink{animation:blink 1s steps(1) infinite}")
    return "".join(out) + cur


def typewriter_mo(c, x, y, roles, size, fill=TEXT, **kw):
    if STATIC:
        return typewriter(c, x, y, roles, size, fill, **kw)
    anim = typewriter(c, x, y, roles, size, fill, **kw)
    cw = W("m4", "M", size)
    stat = (c.text(x, y, roles[0], "m4", size, fill) +
            f'<rect x="{f1(x + W("m4", roles[0], size) + 3)}" y="{f1(y - size * .86)}" width="{f1(cw * .62)}" height="{f1(size * 1.02)}" fill="{TANG}"/>')
    return c.motion(anim, stat)


def build_header(D, av, av_stand):
    c = Card("header", FULL_W, 560)
    CX, CY, R = 290, 282, 118
    ball_gradients(c)
    # ---- gradient ring + clip
    c.d(f'<clipPath id="avclip"><circle cx="{CX}" cy="{CY}" r="{R}"/></clipPath>')
    c.d(f'<linearGradient id="ringG" gradientUnits="userSpaceOnUse" x1="{CX - 130}" y1="{CY}" x2="{CX + 130}" y2="{CY}">'
        f'<stop offset="0" stop-color="{TANG}"/><stop offset=".5" stop-color="{BUTTER}"/><stop offset="1" stop-color="{SAGE}"/></linearGradient>')
    c.d('<linearGradient id="scanG" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
        '<stop offset=".5" stop-color="#fff" stop-opacity=".38"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    c.d(f'<radialGradient id="glow" cx="{CX}" cy="{CY}" r="300" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="{TANG}" stop-opacity=".14"/>'
        f'<stop offset="1" stop-color="{TANG}" stop-opacity="0"/></radialGradient>')
    c.add(f'<rect width="{FULL_W}" height="560" fill="url(#glow)"/>')

    # ---- halo of 52 radial bars (weekly contributions, heat colours)
    days = D["days"][-364:]
    weeks = [sum(d["n"] for d in days[i * 7:(i + 1) * 7]) for i in range(52)]
    wl = heat_level_fn([dict(n=w) for w in weeks])
    mx = max(weeks) or 1
    r0 = 140
    bars = []
    for i, v in enumerate(weeks):
        ang = i / 52 * 360 - 90 + 90  # start at top
        ln = 7 + (v / mx) * 44
        col = HEAT[max(1, wl(v))] if v else HEAT[0]
        bars.append(f'<g transform="rotate({f1(ang)} {CX} {CY})"><rect class="hb" style="animation-delay:{f1(i * .09)}s" x="{CX - 2}" '
                    f'y="{f1(CY - r0 - ln)}" width="4" height="{f1(ln)}" rx="2" fill="{col}"/></g>')
    c.add("".join(bars))
    c.style(".hb{transform-box:fill-box;transform-origin:50% 100%}")
    c.anim(kf("hbw", [(0, "transform:scaleY(1)"), (50, "transform:scaleY(.62)"), (100, "transform:scaleY(1)")]) +
           ".hb{animation:hbw 4.6s ease-in-out infinite}")

    # ---- spinning gradient ring
    c.add(f'<circle class="ringspin" cx="{CX}" cy="{CY}" r="{R + 11}" fill="none" stroke="url(#ringG)" stroke-width="7"/>')
    c.anim(f".ringspin{{transform-origin:{CX}px {CY}px;animation:spin 9s linear infinite}}" +
           kf("spin", [(0, "transform:rotate(0)"), (100, "transform:rotate(360deg)")]))

    # ---- avatar: photo + tiles
    c.add(f'<circle cx="{CX}" cy="{CY}" r="{R}" fill="#1C1E22"/>')
    c.add(f'<g clip-path="url(#avclip)"><image class="photo" href="data:image/jpeg;base64,{jpeg_b64(av, 2 * R * 2)}" '
          f'x="{CX - R}" y="{CY - R}" width="{2 * R}" height="{2 * R}" preserveAspectRatio="xMidYMid slice"/></g>')
    if not STATIC:
        rnd = random.Random(11)
        g = 24
        im = av.resize((g, g), Image.LANCZOS)
        px = im.load()
        ts = 2 * R / g
        tiles = []
        for j in range(g):
            for i in range(g):
                if math.hypot(i + .5 - g / 2, j + .5 - g / 2) > g / 2:
                    continue
                r_, g_, b_ = px[i, j]
                ang = rnd.uniform(0, math.tau)
                dist = rnd.uniform(160, 420)
                dx, dy = math.cos(ang) * dist, math.sin(ang) * dist
                tiles.append(f'<rect class="t" x="{f1(CX - R + i * ts)}" y="{f1(CY - R + j * ts)}" width="{f1(ts + .7)}" height="{f1(ts + .7)}" '
                             f'fill="#{r_:02X}{g_:02X}{b_:02X}" style="--dx:{int(dx)}px;--dy:{int(dy)}px;--r:{int(rnd.uniform(-220, 220))}deg;'
                             f'--d:{f1(rnd.uniform(0, .95))}s"/>')
        print(f"   header tiles: {len(tiles)}")
        c.add("<g>" + "".join(tiles) + "</g>")
        c.style(".t{transform-box:fill-box;transform-origin:center}")
        c.anim(kf("tile", [
            (0, "opacity:0;transform:translate(var(--dx),var(--dy)) rotate(var(--r)) scale(.3)"),
            (3, "opacity:1;transform:translate(calc(var(--dx)*.8),calc(var(--dy)*.8)) rotate(var(--r)) scale(.4)"),
            (22, "opacity:1;transform:none"), (30, "opacity:1;transform:none"), (36, "opacity:0;transform:none"),
            (76, "opacity:0;transform:none"), (77, "opacity:1;transform:none"), (80, "opacity:1;transform:none"),
            (92, "opacity:.9;transform:translate(calc(var(--dx)*-.9),calc(var(--dy)*-.9)) rotate(calc(var(--r)*-1)) scale(.3)"),
            (94, "opacity:0;transform:translate(calc(var(--dx)*-1),calc(var(--dy)*-1)) rotate(calc(var(--r)*-1)) scale(.3)"),
            (100, "opacity:0;transform:translate(var(--dx),var(--dy)) rotate(var(--r)) scale(.3)")]) +
            ".t{animation:tile 14s cubic-bezier(.3,.7,.2,1) infinite both;animation-delay:var(--d)}")
        c.anim(kf("photo", [(0, "opacity:0"), (24, "opacity:0"), (34, "opacity:1"), (76, "opacity:1"), (80, "opacity:0"), (100, "opacity:0")]) +
               ".photo{animation:photo 14s linear infinite}")
        # scan sweep
        c.add(f'<g clip-path="url(#avclip)"><rect class="scan" x="{CX - 40}" y="{CY - R - 20}" width="80" height="{2 * R + 40}" '
              f'fill="url(#scanG)" transform="skewX(-14)" style="transform-box:fill-box"/></g>')
        c.anim(kf("scan", [(0, "opacity:0;transform:translateX(-190px)"), (38, "opacity:0;transform:translateX(-190px)"),
                           (40, "opacity:1;transform:translateX(-190px)"), (52, "opacity:1;transform:translateX(190px)"),
                           (54, "opacity:0;transform:translateX(190px)"), (100, "opacity:0;transform:translateX(190px)")]) +
               ".scan{animation:scan 14s ease-in-out infinite}")
    # ---- orbit of 8 tech logos on a dashed circle
    OR = 234
    c.add(f'<circle cx="{CX}" cy="{CY}" r="{OR}" fill="none" stroke="{MUTED}" stroke-opacity=".35" stroke-width="1.4" stroke-dasharray="3 9" stroke-linecap="round"/>')
    n = len(CFG["orbit"])

    def orbit(anim):
        items = []
        for i, k in enumerate(CFG["orbit"]):
            a = i / n * math.tau - math.pi / 2
            bx, by = CX + OR * math.cos(a), CY + OR * math.sin(a)
            gid = ball(c, k, 17)
            counter = '<animateTransform attributeName="transform" type="rotate" from="0 0 0" to="-360 0 0" dur="56s" repeatCount="indefinite"/>' if anim else ""
            items.append(f'<g transform="translate({f1(bx)} {f1(by)})"><g>{counter}<use href="#{gid}"/></g></g>')
        spin = f'<animateTransform attributeName="transform" type="rotate" from="0 {CX} {CY}" to="360 {CX} {CY}" dur="56s" repeatCount="indefinite"/>' if anim else ""
        return f"<g>{spin}{''.join(items)}</g>"
    c.add(c.motion(orbit(True), orbit(False)))

    # ---- status bubble
    st = CFG["status"]
    sw = W("m4", st, 12) + 46
    bx, by = CX + 40, CY + 118
    c.add(f'<g transform="translate({bx} {by})"><rect width="{f1(sw)}" height="32" rx="16" fill="#1B1D21" stroke="{BORDER}"/>'
          f'<circle class="pulse" cx="18" cy="16" r="5" fill="{SAGE}"/><circle cx="18" cy="16" r="5" fill="{SAGE}"/>'
          + c.text(32, 20.5, st, "m4", 12, TEXT) + '</g>')
    c.style(".pulse{transform-box:fill-box;transform-origin:center}")
    c.anim(kf("pul", [(0, "opacity:.7;transform:scale(1)"), (100, "opacity:0;transform:scale(2.8)")]) + ".pulse{animation:pul 1.8s ease-out infinite}")

    # ---- right column
    X0 = 618
    y = 118
    c.add(c.text(X0, y, "~/github", "m4", 20, SAGE))
    xs = X0 + W("m4", "~/github ", 20)
    c.add(c.text(xs, y, "$", "m4", 20, TANG))
    xs += W("m4", "$ ", 20)
    c.add(c.text(xs, y, "whoami", "m4", 20, TEXT))
    # name
    nm = CFG["name"]
    size = 70
    while W("b8", nm, size) > 625:
        size -= 1
    c.add(c.text(X0 - 2, 206, nm, "b8", size, TEXT, ls=-1))
    # typewriter
    c.add(c.text(X0, 268, ">", "m4", 28, TANG))
    c.add(typewriter_mo(c, X0 + W("m4", "> ", 28), 268, CFG["roles"], 28, BUTTER))
    # info lines
    ys = [318, 354, 390]
    rows = [(icon_pin, CFG["location"], TEXT), (icon_cap, CFG["college"], TEXT), (icon_book, CFG["learning"], MUTED)]
    cols = [TANG, BUTTER, SAGE]
    for (fn, txt, col), yy, ic in zip(rows, ys, cols):
        c.add(fn(X0, yy - 17, ic))
        c.add(c.text(X0 + 30, yy, txt, "b5", 19, col))
    # stats
    stats = [(fmt(D["followers"]), "followers"), (fmt(D["stars"]), "stars"), (fmt(D["repos"]), "repos"),
             (fmt(D["year_total"]), "contributions / yr")]
    sx = X0
    c.add(f'<line x1="{X0}" y1="428" x2="{FULL_W - 48}" y2="428" stroke="{BORDER}"/>')
    for i, (v, lab) in enumerate(stats):
        c.add(c.text(sx, 484, v, "b8", 38, [TANG, BUTTER, SAGE, BLUSH][i]))
        c.add(c.text(sx, 512, lab, "m4", 12.5, MUTED, ls=.4))
        sx += max(W("b8", v, 38), W("m4", lab, 12.5, .4)) + 46
    if D["sample"]:
        sample_chip(c, FULL_W - 40, 30)
    return c


# ========================================================================================
#  (2) ABOUT  -  chat app
# ========================================================================================
CHAT = [
    ("q", "who dis?"),
    ("a", "King David Ajayi. Backend engineer in Abuja. I build APIs, AI features and the occasional app that actually ships."),
    ("q", "so what's the day job?"),
    ("a", "CTO at Hy-Initiative, full-stack at Cashir, plus client builds through Dove Tech Services. Sleep is a stretch goal."),
    ("q", "what do you build with?"),
    ("a", "Python first (FastAPI, Django), Next.js up front, Docker and AWS underneath. Mobile means Flutter, because I'm an Android guy."),
    ("q", "what are you into lately?"),
    ("a", "LLMs, RAG pipelines and agents. Claude and ChatGPT are basically coworkers who never take lunch."),
]


def build_about(D, av, av_stand):
    FS, LH, PADX, PADY = 20, 28, 20, 14
    maxq, maxa = 460, 640
    msgs, y = [], 118
    for kind, txt in CHAT:
        mw = maxq if kind == "q" else maxa
        lines = wrap("b5", txt, FS, mw - 2 * PADX)
        bw = max(W("b5", l, FS) for l in lines) + 2 * PADX
        bh = len(lines) * LH + 2 * PADY - 4
        msgs.append((kind, lines, bw, bh, y))
        y += bh + 22
    H = y + 18
    c = Card("about", FULL_W, int(H))
    LOOP = 22.0
    # header bar
    c.add(f'<rect x="0" y="0" width="{FULL_W}" height="84" fill="#141518"/><line x1="0" y1="84" x2="{FULL_W}" y2="84" stroke="{BORDER}"/>')
    c.d('<clipPath id="mini"><circle cx="64" cy="42" r="25"/></clipPath>')
    c.add(f'<image href="data:image/jpeg;base64,{jpeg_b64(av, 100, 80)}" x="39" y="17" width="50" height="50" clip-path="url(#mini)"/>')
    c.add(f'<circle cx="64" cy="42" r="26" fill="none" stroke="{TANG}" stroke-width="2"/>')
    c.add(f'<circle cx="84" cy="62" r="7" fill="#141518"/><circle cx="84" cy="62" r="5" fill="{SAGE}"/>')
    c.add(c.text(106, 38, "About King David", "b7", 22, TEXT))
    c.add(c.text(106, 62, "online · usually replies in a commit", "m4", 13, SAGE))
    c.add(c.text(FULL_W - 40, 50, "// about.chat", "m4", 13, MUTED, "end"))
    if D["sample"]:
        pass
    n = len(msgs)
    slot = 2.4
    for i, (kind, lines, bw, bh, yy) in enumerate(msgs):
        x = 40 if kind == "q" else FULL_W - 40 - bw
        fill, tc = ("#23262B", TEXT) if kind == "q" else (TANG, DARK)
        t_type = 0.5 + i * slot
        t_show = t_type + 1.15
        p = lambda t: t / LOOP * 100
        # message bubble
        body = f'<rect x="{f1(x)}" y="{f1(yy)}" width="{f1(bw)}" height="{f1(bh)}" rx="20" fill="{fill}"/>'
        # tail
        tx = x + 10 if kind == "q" else x + bw - 10
        body += f'<circle cx="{f1(tx)}" cy="{f1(yy + bh - 4)}" r="9" fill="{fill}"/>'
        for k, l in enumerate(lines):
            body += c.text(x + PADX, yy + PADY + 20 + k * LH - 5, l, "b5", FS, tc)
        c.add(f'<g class="m{i}">{body}</g>')
        c.anim(kf(f"m{i}", [(0, "opacity:0;transform:translateY(14px)"), (p(t_show) - .01, "opacity:0;transform:translateY(14px)"),
                            (p(t_show) + .5, "opacity:1;transform:none"), (95.5, "opacity:1;transform:none"), (98.5, "opacity:0;transform:none"),
                            (100, "opacity:0;transform:translateY(14px)")]) + f".m{i}{{animation:m{i} {LOOP}s ease-out infinite}}")
        # typing indicator
        if not STATIC:
            dw, dh = 76, 44
            dx = x if kind == "q" else FULL_W - 40 - dw
            dy = yy + bh - dh if bh > dh else yy
            dots = "".join(f'<circle class="dot" style="animation-delay:{f1(k * .15)}s" cx="{dx + 24 + k * 14}" cy="{f1(dy + dh / 2)}" r="4" fill="{MUTED if kind == "q" else DARK}"/>'
                           for k in range(3))
            c.add(f'<g class="ty{i}"><rect x="{f1(dx)}" y="{f1(dy)}" width="{dw}" height="{dh}" rx="22" fill="{"#23262B" if kind == "q" else mix(TANG, "#0F1012", .15)}"/>{dots}</g>')
            c.anim(kf(f"ty{i}", [(0, "opacity:0"), (p(t_type) - .01, "opacity:0"), (p(t_type) + .3, "opacity:1"), (p(t_show) - .1, "opacity:1"),
                                 (p(t_show) + .2, "opacity:0"), (100, "opacity:0")]) + f".ty{i}{{animation:ty{i} {LOOP}s linear infinite}}")
    if not STATIC:
        c.style(".dot{transform-box:fill-box;transform-origin:center}")
        c.anim(kf("dotb", [(0, "transform:translateY(0)"), (30, "transform:translateY(-6px)"), (60, "transform:translateY(0)"), (100, "transform:translateY(0)")]) +
               ".dot{animation:dotb .9s ease-in-out infinite}")
    return c


# ========================================================================================
#  (3) TECH STACK  -  36 glossy balls on three tilted 3D rings (SMIL)
# ========================================================================================
def build_stack(D):
    H = 800
    c = Card("stack", FULL_W, H)
    ball_gradients(c)
    section_title(c, "Tech Stack", "tech-stack", right="36 tools  ·  3 rings  ·  always spinning")
    CX, RX, RY = 668, 430, 60
    N = 60            # samples per revolution
    DUR = 48
    rings = CFG["rings"]
    for ri, (title, col, keys) in enumerate(rings):
        cy = 250 + ri * 215
        direction = 1 if ri % 2 == 0 else -1
        # floor glow + ring body
        c.add(f'<ellipse cx="{CX}" cy="{cy + 8}" rx="{RX + 34}" ry="{RY + 30}" fill="{col}" opacity=".05"/>')
        c.add(f'<ellipse cx="{CX}" cy="{cy}" rx="{RX}" ry="{RY}" fill="none" stroke="{col}" stroke-opacity=".16" stroke-width="22"/>')
        c.add(f'<text/>' if False else "")
        # titles
        c.add(c.text(40, cy - 8, f"0{ri + 1}", "m4", 12, MUTED))
        c.add(c.text(40, cy + 14, title, "m4", 14, col, ls=.3))
        c.add(c.text(40, cy + 34, f"{len(keys)} tools  ·  {'cw' if direction == 1 else 'ccw'}", "m4", 11, MUTED))
        # animated item defs
        c.d(f'<clipPath id="bk{ri}"><rect x="0" y="0" width="{FULL_W}" height="{cy}"/></clipPath>'
            f'<clipPath id="fr{ri}"><rect x="0" y="{cy}" width="{FULL_W}" height="{H - cy}"/></clipPath>')
        for k, key in enumerate(keys):
            gid = ball(c, key, 27)
            phase = k / len(keys) * math.tau + ri * .5
            tr, sc, op = [], [], []
            for s_ in range(N + 1):
                th = phase + direction * math.tau * s_ / N
                x, y = CX + RX * math.cos(th), cy + RY * math.sin(th)
                z = (math.sin(th) + 1) / 2
                tr.append(f"{x:.1f} {y:.1f}")
                sc.append(f"{.62 + .46 * z:.3f}")
                op.append(f"{.5 + .5 * z:.3f}")
            # static twin (also the STATIC=1 frame): the item parked at its starting angle
            th = phase
            x, y = CX + RX * math.cos(th), cy + RY * math.sin(th)
            z = (math.sin(th) + 1) / 2
            c.d(f'<g id="is{ri}_{k}" transform="translate({x:.1f} {y:.1f})"><g transform="scale({.62 + .46 * z:.3f})" opacity="{.5 + .5 * z:.3f}"><use href="#{gid}"/></g></g>')
            if not STATIC:
                c.d(f'<g id="it{ri}_{k}"><animateTransform attributeName="transform" type="translate" values="{";".join(tr)}" dur="{DUR}s" repeatCount="indefinite"/>'
                    f'<g><animateTransform attributeName="transform" type="scale" values="{";".join(sc)}" dur="{DUR}s" repeatCount="indefinite"/>'
                    f'<animate attributeName="opacity" values="{";".join(op)}" dur="{DUR}s" repeatCount="indefinite"/><use href="#{gid}"/></g></g>')
        uses = lambda pre: "".join(f'<use href="#{pre}{ri}_{k}"/>' for k in range(len(keys)))
        c.add(c.motion(f'<g clip-path="url(#bk{ri})">{uses("it")}</g>', f'<g clip-path="url(#bk{ri})">{uses("is")}</g>'))
        c.add(f'<ellipse cx="{CX}" cy="{cy}" rx="{RX}" ry="{RY}" fill="none" stroke="{col}" stroke-opacity=".55" stroke-width="1.6"/>')
        c.add(c.motion(f'<g clip-path="url(#fr{ri})">{uses("it")}</g>', f'<g clip-path="url(#fr{ri})">{uses("is")}</g>'))
    return c


# ========================================================================================
#  (4a) GITHUB STATS  -  isometric 3D bars + gold rank coin
# ========================================================================================
def build_stats(D):
    c = Card("stats", HALF_W, 520)
    section_title(c, "GitHub Stats", "github-stats", sample=D["sample"])
    stats = [("commits", D["commits"], TANG), ("pull requests", D["prs"], BUTTER), ("issues", D["issues"], SAGE),
             ("stars", D["stars"], BLUSH), ("followers", D["followers"], TANG), ("repos", D["repos"], BUTTER)]
    mxl = math.log10(max(v for _, v, _ in stats) + 1) or 1
    A = 44
    e1 = (0.866 * A, 0.5 * A)
    e2 = (-0.866 * A, 0.5 * A)
    P1 = (60, 34.6)         # pitch along the e1 axis (30 degrees, isometric)
    ox, oy = 134, 268
    # isometric floor slab: edges run along e1 and e2
    u1, v1 = (0.866, 0.5), (-0.866, 0.5)
    c0 = (ox, oy + A / 2)
    pl = lambda u, v: (c0[0] + u * u1[0] + v * v1[0], c0[1] + u * u1[1] + v * v1[1])
    U0, U1, V0, V1 = -64, 6 * 69.3 + 36, -78, 78
    fl = [pl(U0, V0), pl(U1, V0), pl(U1, V1), pl(U0, V1)]
    c.add(f'<polygon points="{" ".join(f"{x:.0f},{y:.0f}" for x, y in fl)}" fill="#14161A" stroke="{BORDER}"/>')
    for i in range(1, 7):
        u = U0 + (U1 - U0) * i / 7
        a_, b_ = pl(u, V0), pl(u, V1)
        c.add(f'<line x1="{a_[0]:.0f}" y1="{a_[1]:.0f}" x2="{b_[0]:.0f}" y2="{b_[1]:.0f}" stroke="{BORDER}" stroke-opacity=".8"/>')
    for i in range(1, 4):
        v = V0 + (V1 - V0) * i / 4
        a_, b_ = pl(U0, v), pl(U1, v)
        c.add(f'<line x1="{a_[0]:.0f}" y1="{a_[1]:.0f}" x2="{b_[0]:.0f}" y2="{b_[1]:.0f}" stroke="{BORDER}" stroke-opacity=".8"/>')
    c.style(".sf{transform-box:fill-box;transform-origin:50% 100%}")
    for i, (lab, v, col) in enumerate(stats):
        h = 22 + (math.log10(v + 1) / mxl) * 112
        T = (ox + i * P1[0], oy + i * P1[1])
        R = (T[0] + e1[0], T[1] + e1[1])
        L = (T[0] + e2[0], T[1] + e2[1])
        B = (R[0] + e2[0], R[1] + e2[1])
        left = f'{L[0]:.1f},{L[1]:.1f} {B[0]:.1f},{B[1]:.1f} {B[0]:.1f},{B[1] - h:.1f} {L[0]:.1f},{L[1] - h:.1f}'
        right = f'{B[0]:.1f},{B[1]:.1f} {R[0]:.1f},{R[1]:.1f} {R[0]:.1f},{R[1] - h:.1f} {B[0]:.1f},{B[1] - h:.1f}'
        top = f'{T[0]:.1f},{T[1] - h:.1f} {R[0]:.1f},{R[1] - h:.1f} {B[0]:.1f},{B[1] - h:.1f} {L[0]:.1f},{L[1] - h:.1f}'
        cxm = (L[0] + R[0]) / 2
        dl = i * .18
        sty = f'style="--h:{h:.0f}px;animation-delay:{f1(dl)}s"'
        c.add(f'<ellipse cx="{cxm:.1f}" cy="{B[1] - 4:.1f}" rx="{A * .9:.0f}" ry="{A * .32:.0f}" fill="#000" opacity=".35"/>')
        c.add(f'<g><polygon class="sf s{i}" {sty} points="{left}" fill="{mix(col, "#000000", .55)}"/>'
              f'<polygon class="sf s{i}" {sty} points="{right}" fill="{mix(col, "#000000", .3)}"/>'
              f'<polygon class="tf" {sty} points="{top}" fill="{mix(col, "#FFFFFF", .12)}"/>'
              f'<g class="lf" {sty}>' + c.text(cxm, T[1] - h - 12, fmt(v), "b8", 17, col, "middle") + '</g></g>')
        # label on the floor, left of the bar
        c.add(c.text(L[0] - 10, L[1] + 18, lab, "m4", 12, MUTED, "end"))
    c.anim(kf("sg", [(0, "transform:scaleY(0)"), (14, "transform:scaleY(1.07)"), (19, "transform:scaleY(1)"), (80, "transform:scaleY(1)"),
                     (92, "transform:scaleY(0)"), (100, "transform:scaleY(0)")]) +
           kf("tg", [(0, "transform:translateY(var(--h))"), (14, "transform:translateY(calc(var(--h)*-.07))"), (19, "transform:translateY(0)"),
                     (80, "transform:translateY(0)"), (92, "transform:translateY(var(--h))"), (100, "transform:translateY(var(--h))")]) +
           kf("lg", [(0, "opacity:0;transform:translateY(calc(var(--h) + 8px)) scale(.4)"), (16, "opacity:0;transform:translateY(calc(var(--h) + 8px)) scale(.4)"),
                     (22, "opacity:1;transform:translateY(-6px) scale(1.18)"), (27, "opacity:1;transform:translateY(0) scale(1)"), (80, "opacity:1;transform:translateY(0) scale(1)"),
                     (90, "opacity:0;transform:translateY(var(--h)) scale(.4)"), (100, "opacity:0;transform:translateY(var(--h)) scale(.4)")]) +
           ".sf{animation:sg 9s cubic-bezier(.3,.8,.3,1) infinite both}.tf{animation:tg 9s cubic-bezier(.3,.8,.3,1) infinite both}"
           ".lf{transform-box:fill-box;transform-origin:50% 100%;animation:lg 9s cubic-bezier(.3,.8,.3,1) infinite both}")

    # ---- gold rank coin
    lab, pct = rank_of(D)
    cx, cy, r = 520, 196, 64
    c.d('<radialGradient id="gold" cx=".35" cy=".3" r=".95"><stop offset="0" stop-color="#FFF3B8"/><stop offset=".4" stop-color="#FFD45C"/>'
        '<stop offset="1" stop-color="#B8791C"/></radialGradient>')
    c.d('<linearGradient id="goldEdge" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#E0A52A"/><stop offset="1" stop-color="#7A4A0C"/></linearGradient>')
    c.d(f'<clipPath id="coinclip"><circle cx="{cx}" cy="{cy}" r="{r}"/></clipPath>')
    c.d('<linearGradient id="shine" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".55"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    face = lambda inner: (f'<circle cx="{cx}" cy="{cy + 9}" r="{r}" fill="url(#goldEdge)"/><circle cx="{cx}" cy="{cy}" r="{r}" fill="url(#gold)"/>'
                          f'<circle cx="{cx}" cy="{cy}" r="{r - 9}" fill="none" stroke="#B8791C" stroke-width="2.4" opacity=".8"/>'
                          f'<circle cx="{cx}" cy="{cy}" r="{r - 13}" fill="none" stroke="#FFF3B8" stroke-width="1" opacity=".6"/>' + inner)
    ls = len(lab)
    fs = 64 if ls == 1 else 54
    front = face(c.text(cx + 2, cy + fs * .36 + 2, lab, "b8", fs, "#8A5410", "middle") + c.text(cx, cy + fs * .36, lab, "b8", fs, "#FFF6CC", "middle", extra='opacity=".95"') +
                 c.text(cx, cy - r + 25, "RANK", "m4", 10, "#7A4A0C", "middle", ls=2))
    back = face(c.text(cx, cy - 4, f"TOP {max(1, round(pct))}%", "b8", 22, "#6B3F08", "middle") + c.text(cx, cy + 20, "of devs", "m4", 12, "#7A4A0C", "middle") +
                f'<path d="M{cx - 30} {cy + 36}h60" stroke="#B8791C" stroke-width="2" stroke-linecap="round"/>')
    shine = f'<g clip-path="url(#coinclip)"><rect class="cshine" x="{cx - 70}" y="{cy - r - 10}" width="34" height="{2 * r + 20}" fill="url(#shine)" transform="skewX(-16)" style="transform-box:fill-box"/></g>'
    c.style(".cf,.cb{transform-box:fill-box;transform-origin:50% 50%}.cfl{}")
    c.add(f'<g class="cfl"><ellipse cx="{cx}" cy="{cy + r + 26}" rx="{r * .8}" ry="9" fill="#000" opacity=".4"/>'
          f'<g class="cf">{front}</g>' + ("" if STATIC else f'<g class="cb" style="transform:scaleX(0)">{back}</g>') + shine + '</g>')
    c.add(c.text(cx, cy + r + 52, "GitHub rank", "m4", 12, MUTED, "middle"))
    c.anim(kf("cfx", [(0, "transform:scaleX(1)"), (52, "transform:scaleX(1)"), (58, "transform:scaleX(0)"), (92, "transform:scaleX(0)"), (98, "transform:scaleX(1)"), (100, "transform:scaleX(1)")]) +
           kf("cbx", [(0, "transform:scaleX(0)"), (58, "transform:scaleX(0)"), (64, "transform:scaleX(1)"), (86, "transform:scaleX(1)"), (92, "transform:scaleX(0)"), (100, "transform:scaleX(0)")]) +
           kf("cfl", [(0, "transform:translateY(0)"), (50, "transform:translateY(-6px)"), (100, "transform:translateY(0)")]) +
           kf("csh", [(0, "opacity:0;transform:translateX(0)"), (64, "opacity:0;transform:translateX(0)"), (66, "opacity:1;transform:translateX(0)"), (82, "opacity:1;transform:translateX(190px)"), (84, "opacity:0"), (100, "opacity:0")]) +
           ".cf{animation:cfx 6s ease-in-out infinite}.cb{animation:cbx 6s ease-in-out infinite !important}.cfl{animation:cfl 3s ease-in-out infinite}.cshine{animation:csh 6s linear infinite}")
    return c


# ========================================================================================
#  (4b) MOST USED LANGUAGES  -  tilted 3D donut with extruded front walls
# ========================================================================================
LANG_COLS = [TANG, BUTTER, SAGE, BLUSH, "#D9A066", "#B8D98A", "#C9B8A8"]


def build_langs(D):
    c = Card("langs", HALF_W, 520)
    section_title(c, "Most Used Languages", "languages", sample=D["sample"], right="by bytes")
    langs = D["langs"][:6]
    other = sum(x[1] for x in D["langs"][6:])
    if other:
        langs = langs + [["Other", other, "#888"]]
    tot = sum(x[1] for x in langs) or 1
    cx, cy, RXo, RYo, RXi, RYi, DEP = 315, 232, 136, 66, 70, 34, 24
    c.add(f'<ellipse cx="{cx}" cy="{cy + DEP + 12}" rx="{RXo + 26}" ry="{RYo * .62:.0f}" fill="#000" opacity=".35"/>')
    pt = lambda rx, ry, a, dy=0: (cx + rx * math.cos(a), cy + ry * math.sin(a) + dy)
    a = -math.pi / 2
    slices = []
    for i, (nm, by, _) in enumerate(langs):
        da = by / tot * math.tau
        slices.append((nm, by / tot, a, a + da, LANG_COLS[i % len(LANG_COLS)]))
        a += da
    # draw back-to-front by mid angle depth
    order = sorted(range(len(slices)), key=lambda i: math.sin((slices[i][2] + slices[i][3]) / 2))
    c.style(".sl{transform-box:fill-box}")
    for i in order:
        nm, fr, a0, a1, col = slices[i]
        big = 1 if (a1 - a0) > math.pi else 0
        o0, o1 = pt(RXo, RYo, a0), pt(RXo, RYo, a1)
        i0, i1 = pt(RXi, RYi, a0), pt(RXi, RYi, a1)
        top = (f'M{o0[0]:.1f} {o0[1]:.1f}A{RXo} {RYo} 0 {big} 1 {o1[0]:.1f} {o1[1]:.1f}L{i1[0]:.1f} {i1[1]:.1f}'
               f'A{RXi} {RYi} 0 {big} 0 {i0[0]:.1f} {i0[1]:.1f}Z')
        parts = ""
        # outer front wall: portion of the arc where sin(a) > 0, wrapped into [0, pi]
        for lo, hi in ((0, math.pi), (math.tau, math.tau + math.pi)):
            b0, b1 = max(a0, lo), min(a1, hi)
            if b1 - b0 > 1e-4:
                p0, p1 = pt(RXo, RYo, b0), pt(RXo, RYo, b1)
                q0, q1 = pt(RXo, RYo, b0, DEP), pt(RXo, RYo, b1, DEP)
                parts += (f'<path d="M{p0[0]:.1f} {p0[1]:.1f}A{RXo} {RYo} 0 {1 if b1 - b0 > math.pi else 0} 1 {p1[0]:.1f} {p1[1]:.1f}'
                          f'L{q1[0]:.1f} {q1[1]:.1f}A{RXo} {RYo} 0 {1 if b1 - b0 > math.pi else 0} 0 {q0[0]:.1f} {q0[1]:.1f}Z" fill="{mix(col, "#000000", .5)}"/>')
        # inner back wall: where sin(a) < 0 (a in [-pi, 0] or [pi, 2pi])
        for lo, hi in ((-math.pi, 0), (math.pi, math.tau)):
            b0, b1 = max(a0, lo), min(a1, hi)
            if b1 - b0 > 1e-4:
                p0, p1 = pt(RXi, RYi, b0), pt(RXi, RYi, b1)
                q0, q1 = pt(RXi, RYi, b0, DEP), pt(RXi, RYi, b1, DEP)
                parts += (f'<path d="M{p0[0]:.1f} {p0[1]:.1f}A{RXi} {RYi} 0 0 1 {p1[0]:.1f} {p1[1]:.1f}L{q1[0]:.1f} {q1[1]:.1f}'
                          f'A{RXi} {RYi} 0 0 0 {q0[0]:.1f} {q0[1]:.1f}Z" fill="{mix(col, "#000000", .66)}"/>')
        k = order.index(i)
        c.add(f'<g class="sl d{i}" style="animation-delay:{f1(i * .16)}s"><g class="sl lift{i}">{parts}<path d="{top}" fill="{col}" stroke="{CARD}" stroke-width="1.5" stroke-linejoin="round"/></g></g>')
    # animation
    c.anim(kf("drop", [(0, "opacity:0;transform:translateY(-60px)"), (8, "opacity:1;transform:translateY(6px)"), (11, "transform:translateY(0)"),
                       (86, "opacity:1;transform:translateY(0)"), (94, "opacity:0;transform:translateY(-60px)"), (100, "opacity:0;transform:translateY(-60px)")]) +
           ".sl.d0,.sl.d1,.sl.d2,.sl.d3,.sl.d4,.sl.d5,.sl.d6{animation:drop 10s cubic-bezier(.3,.8,.3,1) infinite both}" +
           kf("lift", [(0, "transform:translateY(0)"), (40, "transform:translateY(0)"), (50, "transform:translateY(-14px)"), (68, "transform:translateY(-14px)"), (78, "transform:translateY(0)"), (100, "transform:translateY(0)")]) +
           ".sl.lift0{animation:lift 5s ease-in-out infinite}")
    # centre text
    top = langs[0]
    c.add(c.text(cx, cy - 1, top[0], "b8", 17, TEXT, "middle"))
    c.add(c.text(cx, cy + 14, "top language", "m4", 10.5, MUTED, "middle"))
    # legend
    ly = 366
    colw = (HALF_W - 80) / 2
    for i, (nm, fr, a0, a1, col) in enumerate(slices):
        x = 40 + (i % 2) * colw
        y = ly + (i // 2) * 34
        c.add(f'<rect x="{f1(x)}" y="{f1(y - 12)}" width="14" height="14" rx="4" fill="{col}"/>')
        c.add(c.text(x + 24, y, nm, "b5", 17, TEXT))
        c.add(c.text(x + colw - 30, y, f"{fr * 100:.1f}%", "m4", 14, MUTED, "end"))
    return c


# ========================================================================================
#  (5) STREAK
# ========================================================================================
FLAME = ("M0 -34C5 -20 22 -11 22 8C22 22 12 32 0 32C-12 32 -22 22 -22 8C-22 -3 -16 -9 -11 -17"
         "C-9 -8 -5 -4 -1 -3C-4 -14 -4 -25 0 -34Z")
FLAME_IN = "M0 -8C4 0 12 4 12 14C12 22 6 28 0 28C-6 28 -12 22 -12 14C-12 8 -8 4 -5 -1C-3 4 -1 5 1 5C-1 -1 -1 -4 0 -8Z"


def build_streak(D):
    S = streaks(D["days"])
    c = Card("streak", FULL_W, 340)
    section_title(c, "Contribution Streak", "streak", sample=D["sample"], right="last 12 months")
    c.d('<linearGradient id="fl" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#FF6A1F"/><stop offset=".55" stop-color="#FF8A3D"/><stop offset="1" stop-color="#FFD45C"/></linearGradient>')
    c.d(f'<linearGradient id="fl2" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#FFB347"/><stop offset="1" stop-color="#FFF3B8"/></linearGradient>')
    cols = [213, 640, 1067]
    for x in (426, 853):
        c.add(f'<line x1="{x}" y1="132" x2="{x}" y2="300" stroke="{BORDER}"/>')
    days = D["days"]
    # --- total
    c.add(c.text(cols[0], 216, fmt(D["year_total"]), "b8", 76, TANG, "middle", ls=-1))
    c.add(c.text(cols[0], 252, "Total contributions", "b7", 20, TEXT, "middle"))
    c.add(c.text(cols[0], 278, f"{short(days[0]['date'])} – {short(days[-1]['date'])}", "m4", 13, MUTED, "middle"))
    # --- current streak: ring + flame
    cx, cy, r = cols[1], 206, 66
    C = 2 * math.pi * r
    frac = min(1, S["cur"] / max(S["best"], 1)) if S["best"] else 0
    off = C * (1 - frac)
    c.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#23262B" stroke-width="9"/>')
    c.add(f'<circle class="rg" cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{BUTTER}" stroke-width="9" stroke-linecap="round" '
          f'stroke-dasharray="{C:.1f}" stroke-dashoffset="{off:.1f}" transform="rotate(-90 {cx} {cy})"/>')
    c.anim(kf("rd", [(0, f"stroke-dashoffset:{C:.1f}"), (22, f"stroke-dashoffset:{off:.1f}"), (100, f"stroke-dashoffset:{off:.1f}")]) + ".rg{animation:rd 8s ease-out infinite}")
    c.add(f'<g transform="translate({cx} {cy - 30}) scale(.62)"><g class="fx"><path d="{FLAME}" fill="url(#fl)"/><path d="{FLAME_IN}" fill="url(#fl2)"/></g></g>')
    c.style(".fx{transform-box:fill-box;transform-origin:50% 100%}")
    c.anim(kf("flk", [(0, "transform:scale(1,1) skewX(0)"), (20, "transform:scale(.94,1.08) skewX(-3deg)"), (45, "transform:scale(1.04,.95) skewX(2deg)"),
                      (70, "transform:scale(.96,1.06) skewX(-2deg)"), (100, "transform:scale(1,1) skewX(0)")]) + ".fx{animation:flk 1.1s ease-in-out infinite}")
    c.add(c.text(cx, cy + 30, str(S["cur"]), "b8", 46, TEXT, "middle"))
    c.add(c.text(cx, cy + 55, "days", "m4", 12, MUTED, "middle"))
    c.add(c.text(cx, 302, "Current streak", "b7", 20, TEXT, "middle"))
    c.add(c.text(cx, 322, f"{short(S['cur_start'])} – {short(S['cur_end'])}" if S["cur"] else "no active streak", "m4", 13, MUTED, "middle"))
    # --- longest
    cx = cols[2]
    c.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#23262B" stroke-width="9"/>')
    c.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{SAGE}" stroke-width="9" stroke-linecap="round" stroke-dasharray="{C * .78:.1f} {C:.1f}" transform="rotate(-90 {cx} {cy})"/>')
    # crown
    c.add(f'<g transform="translate({cx} {cy - 34})"><path d="M-17 8 L-20 -10 L-9 -2 L0 -14 L9 -2 L20 -10 L17 8Z" fill="{BUTTER}"/><rect x="-17" y="10" width="34" height="5" rx="2" fill="{TANG}"/></g>')
    c.add(c.text(cx, cy + 30, str(S["best"]), "b8", 46, TEXT, "middle"))
    c.add(c.text(cx, cy + 55, "days", "m4", 12, MUTED, "middle"))
    c.add(c.text(cx, 302, "Longest streak", "b7", 20, TEXT, "middle"))
    c.add(c.text(cx, 322, f"{short(S['best_start'])} – {short(S['best_end'])}" if S["best"] else "-", "m4", 13, MUTED, "middle"))
    return c


# ========================================================================================
#  (6) CONTRIBUTION TETRIS
# ========================================================================================
def build_tetris(D):
    H = 500
    c = Card("tetris", FULL_W, H)
    LOOP = 16.0
    GX, GY = 90, 250
    P = (1226 - GX) / 53
    S = P - 3.5
    days = D["days"]
    lvl = heat_level_fn(days)
    first = dt.date.fromisoformat(days[0]["date"])
    start_sun = first - dt.timedelta(days=days[0]["wd"])
    cells = []
    for d in days:
        dd = dt.date.fromisoformat(d["date"])
        col = (dd - start_sun).days // 7
        if col >= 53:
            col = 52
        cells.append((col, d["wd"], d["n"], d["date"]))
    section_title(c, "Contribution Tetris", "contributions", sample=D["sample"], right="every square is a day. the year drops in, then clears")
    # month + weekday labels
    seen = set()
    for col, row, n, ds in cells:
        m = dt.date.fromisoformat(ds)
        if row == 0 and (m.year, m.month) not in seen and m.day <= 7 and col < 51:
            seen.add((m.year, m.month))
            c.add(c.text(GX + col * P, GY - 12, m.strftime("%b"), "m4", 12, MUTED))
    for r_, lab in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        c.add(c.text(40, GY + r_ * P + S - 4, lab, "m4", 12, MUTED))
    p = lambda t: t / LOOP * 100
    # ---- cell geometry (final state is the base style; animation only layers on top)
    mask_cells, vis = [], []
    cl_css = ""
    colstops = {}
    for col in range(53):
        t0 = 0.45 + col * 0.125
        tc = 12.0 + col * 0.012
        colstops[col] = [(0, "opacity:0;transform:translateY(var(--dy)) scale(1)"),
                         (p(t0) - .01, "opacity:0;transform:translateY(var(--dy)) scale(1)"),
                         (p(t0) + .12, "opacity:1;transform:translateY(calc(var(--dy)*.9)) scale(1)"),
                         (p(t0 + .42), "opacity:1;transform:translateY(0) scale(1)"),
                         (p(t0 + .54), "opacity:1;transform:translateY(-6px) scale(1)"),
                         (p(t0 + .7), "opacity:1;transform:translateY(0) scale(1)"),
                         (p(tc), "opacity:1;transform:translateY(0) scale(1)"),
                         (p(tc + .25), "opacity:1;transform:translateY(0) scale(1.4)"),
                         (p(tc + .6), "opacity:0;transform:translateY(0) scale(0)"),
                         (100, "opacity:0;transform:translateY(0) scale(0)")]
    for col, row, n, ds in cells:
        x, y = GX + col * P, GY + row * P
        fill = HEAT[lvl(n)]
        dy = -(y - 150)
        vis.append(f'<rect class="k k{col}" style="--dy:{int(dy)}px;animation-delay:{f1(row * .025)}s" x="{f1(x)}" y="{f1(y)}" width="{f1(S)}" height="{f1(S)}" rx="3.5" fill="{fill}"/>')
        mask_cells.append(f'<rect x="{f1(x)}" y="{f1(y)}" width="{f1(S)}" height="{f1(S)}" rx="3.5"/>')
    c.add("".join(vis))
    c.style(".k{transform-box:fill-box;transform-origin:center}")
    for col in range(53):
        c.anim(kf(f"kc{col}", colstops[col]) + f".k{col}{{animation:kc{col} {LOOP}s cubic-bezier(.4,0,.6,1) infinite both}}")
    # ---- light sweep through the squares via mask
    c.d(f'<g id="cw" fill="#fff">{"".join(mask_cells)}</g>')
    c.d('<mask id="cm"><use href="#cw"/></mask>')
    c.d('<linearGradient id="sw" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".6"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    c.add(f'<g mask="url(#cm)"><rect class="sweep" x="{GX - 140}" y="{GY - 6}" width="130" height="{7 * P + 10}" fill="url(#sw)" transform="skewX(-18)" opacity="0"/></g>')
    c.style(".sweep{transform-box:view-box}")
    c.anim(kf("sweep", [(0, "opacity:0;transform:translateX(0)"), (p(8.1), "opacity:0;transform:translateX(0)"), (p(8.2), "opacity:1;transform:translateX(0)"),
                        (p(11.3), "opacity:1;transform:translateX(1380px)"), (p(11.4), "opacity:0;transform:translateX(1380px)"), (100, "opacity:0;transform:translateX(1380px)")]) +
           f".sweep{{animation:sweep {LOOP}s linear infinite}}")
    if STATIC:
        c.parts[-1] = c.parts[-1]  # sweep stays hidden (opacity 0) in the static frame
    # ---- busiest day tooltip + today pulse
    best = max(cells, key=lambda t: t[2])
    bx, by = GX + best[0] * P + S / 2, GY + best[1] * P
    tt = f"{short(best[3])}  ·  {best[2]} contributions"
    tw_ = W("m4", tt, 12.5) + 24
    cyy = by + S / 2
    right = bx + S / 2 + 14 + tw_ < 1236
    tx = bx + S / 2 + 14 if right else bx - S / 2 - 14 - tw_
    ax = tx if right else tx + tw_
    sgn = -1 if right else 1
    c.add(f'<g class="tip"><rect x="{f1(tx)}" y="{f1(cyy - 14)}" width="{f1(tw_)}" height="28" rx="8" fill="{TEXT}"/>'
          f'<path d="M{f1(ax)} {f1(cyy - 6)}L{f1(ax + sgn * 9)} {f1(cyy)}L{f1(ax)} {f1(cyy + 6)}Z" fill="{TEXT}"/>' + c.text(tx + tw_ / 2, cyy + 4.5, tt, "m4", 12.5, DARK, "middle") + '</g>')
    c.anim(kf("tip", [(0, "opacity:0;transform:translateX(-10px)"), (p(8.0), "opacity:0;transform:translateX(-10px)"), (p(8.4), "opacity:1;transform:translateX(0)"),
                      (p(11.8), "opacity:1;transform:translateX(0)"), (p(12.2), "opacity:0;transform:translateX(-10px)"), (100, "opacity:0")]) + f".tip{{animation:tip {LOOP}s ease-out infinite}}")
    last = cells[-1]
    lx, ly = GX + last[0] * P, GY + last[1] * P
    c.add(f'<rect class="today" x="{f1(lx - 1.5)}" y="{f1(ly - 1.5)}" width="{f1(S + 3)}" height="{f1(S + 3)}" rx="5" fill="none" stroke="{TANG}" stroke-width="2"/>')
    c.style(".today{transform-box:fill-box;transform-origin:center}")
    c.anim(kf("tp", [(0, "opacity:0;transform:scale(1)"), (p(7.9), "opacity:0;transform:scale(1)"), (p(8.0), "opacity:1;transform:scale(1)"),
                     (p(8.9), "opacity:.15;transform:scale(1.7)"), (p(9.8), "opacity:1;transform:scale(1)"), (p(10.7), "opacity:.15;transform:scale(1.7)"),
                     (p(11.6), "opacity:1;transform:scale(1)"), (p(12.0), "opacity:0;transform:scale(1)"), (100, "opacity:0")]) + f".today{{animation:tp {LOOP}s ease-in-out infinite}}")
    # ---- gantry crane
    c0 = GX + S / 2
    span = 52 * P
    RAILY = 132
    c.add(f'<rect x="{f1(GX - 26)}" y="{RAILY}" width="{f1(53 * P + 52 - 0)}" height="9" rx="3" fill="#2B2E34"/>')
    c.add("".join(f'<rect x="{f1(GX - 22 + i * 40)}" y="{RAILY}" width="18" height="9" fill="{BUTTER}" opacity=".16"/>' for i in range(int((53 * P + 44) / 40))))
    for px in (GX - 26, GX + 53 * P + 20):
        c.add(f'<rect x="{f1(px)}" y="{RAILY - 8}" width="6" height="{GY - RAILY + 6}" rx="2" fill="#2B2E34"/><rect x="{f1(px - 5)}" y="{GY - 2}" width="16" height="5" rx="2" fill="#3A3D44"/>')
    c.d(f'<clipPath id="cable"><rect x="-40" y="{RAILY + 30}" width="80" height="{GY - RAILY}"/></clipPath>')
    bh = S
    crane = (f'<g class="crane" transform="translate({f1(c0 + span)} 0)">' if STATIC else f'<g class="crane" style="transform:translateX({f1(c0)}px)">') + (
        f'<g clip-path="url(#cable)"><g class="claw"><line x1="0" y1="{RAILY - 40}" x2="0" y2="{RAILY + 42}" stroke="#8B8F98" stroke-width="2"/>'
        f'<rect x="-16" y="{RAILY + 38}" width="32" height="9" rx="3" fill="{BUTTER}"/>'
        f'<path d="M-13 {RAILY + 46}L-13 {RAILY + 58}L-8 {RAILY + 63}M13 {RAILY + 46}L13 {RAILY + 58}L8 {RAILY + 63}" fill="none" stroke="#C7CBD3" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>'
        f'<rect class="held" x="{f1(-bh / 2)}" y="{RAILY + 50}" width="{f1(bh)}" height="{f1(bh)}" rx="3.5" fill="{TANG}"/></g></g>'
        f'<rect x="-26" y="{RAILY - 14}" width="52" height="26" rx="6" fill="{BUTTER}"/><rect x="-18" y="{RAILY - 8}" width="16" height="9" rx="2" fill="{DARK}"/>'
        f'<circle cx="-14" cy="{RAILY + 12}" r="4" fill="#3A3D44"/><circle cx="14" cy="{RAILY + 12}" r="4" fill="#3A3D44"/></g>')
    c.add(crane)
    ret0, ret1 = 12.0, 15.2
    t_end = 0.45 + 52 * .125
    c.anim(kf("crane", [(0, f"transform:translateX({f1(c0)}px)"), (p(.45), f"transform:translateX({f1(c0)}px)"), (p(t_end), f"transform:translateX({f1(c0 + span)}px)"),
                        (p(ret0), f"transform:translateX({f1(c0 + span)}px);animation-timing-function:cubic-bezier(.5,0,.3,1)"), (p(ret1), f"transform:translateX({f1(c0)}px)"),
                        (100, f"transform:translateX({f1(c0)}px)")]) + f".crane{{animation:crane {LOOP}s linear infinite}}")
    stops = [(0, "transform:translateY(0)")]
    hs = [(0, "opacity:1")]
    for k in range(13):
        ta = .45 + k * .5
        stops += [(p(ta), "transform:translateY(0)"), (p(ta + .26), "transform:translateY(24px)"), (p(ta + .5), "transform:translateY(0)")]
        hs += [(p(ta), "opacity:1"), (p(ta + .27), "opacity:1"), (p(ta + .3), "opacity:0"), (p(ta + .47), "opacity:0"), (p(ta + .5), "opacity:1")]
    stops.append((100, "transform:translateY(0)"))
    hs.append((100, "opacity:1"))
    c.anim(kf("claw", stops) + kf("held", hs) + f".claw{{animation:claw {LOOP}s ease-in-out infinite}}.held{{animation:held {LOOP}s linear infinite}}")
    # ---- legend
    ly = GY + 7 * P + 36
    lx = 1240 - (6 * 22 + W("m4", "Less", 12) + W("m4", "More", 12) + 34)
    c.add(c.text(lx, ly + 11, "Less", "m4", 12, MUTED))
    xx = lx + W("m4", "Less", 12) + 10
    for i in range(6):
        c.add(f'<rect x="{f1(xx + i * 22)}" y="{ly}" width="16" height="16" rx="4" fill="{HEAT[i]}"/>')
    c.add(c.text(xx + 6 * 22 + 4, ly + 11, "More", "m4", 12, MUTED))
    c.add(c.text(40, ly + 11, f"{fmt(D['year_total'])} contributions in the last year  ·  busiest day {short(best[3])} ({best[2]})", "m4", 12.5, MUTED))
    return c


# ========================================================================================
#  (7) CONTRIBUTION ACTIVITY  -  last 60 days as a 3D extruded ribbon
# ========================================================================================
def build_activity(D):
    H = 480
    c = Card("activity", FULL_W, H)
    days = D["days"][-60:]
    vals = [d["n"] for d in days]
    mx = max(vals) or 1
    avg = sum(vals) / len(vals)
    section_title(c, "Contribution Activity", "activity", sample=D["sample"], right=f"last 60 days  ·  peak {mx}  ·  avg {avg:.1f}/day")
    FY = 410
    X0, DX = 92, 17.2
    DEPX, DEPY = 36, -20
    maxh = 205
    F, Bk = [], []
    for i, v in enumerate(vals):
        h = 12 + (v / mx) * maxh
        x = X0 + i * DX
        F.append((x, FY - h))
        Bk.append((x + DEPX, FY - h + DEPY))
    # isometric floor
    fx0, fx1 = X0 - 14, X0 + 59 * DX + 14
    c.add(f'<polygon points="{fx0},{FY} {fx1},{FY} {fx1 + DEPX + 10},{FY + DEPY - 2} {fx0 + DEPX + 10},{FY + DEPY - 2}" fill="#14161A" stroke="{BORDER}"/>')
    for i in range(1, 6):
        t = i / 6
        c.add(f'<line x1="{fx0 + (DEPX + 10) * t:.1f}" y1="{FY + (DEPY - 2) * t:.1f}" x2="{fx1 + (DEPX + 10) * t:.1f}" y2="{FY + (DEPY - 2) * t:.1f}" stroke="{BORDER}" stroke-opacity=".8"/>')
    for i in range(0, 61, 5):
        x = X0 + i * DX
        c.add(f'<line x1="{x:.1f}" y1="{FY}" x2="{x + DEPX + 10:.1f}" y2="{FY + DEPY - 2}" stroke="{BORDER}" stroke-opacity=".8"/>')
    c.d(f'<linearGradient id="ff" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{TANG}" stop-opacity=".95"/><stop offset=".55" stop-color="{TANG}" stop-opacity=".62"/><stop offset="1" stop-color="{TANG}" stop-opacity=".38"/></linearGradient>')
    c.d(f'<linearGradient id="cap" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{mix(TANG, "#000", .35)}"/><stop offset="1" stop-color="{mix(TANG, "#000", .75)}"/></linearGradient>')
    front = " ".join(f"{x:.1f},{y:.1f}" for x, y in F) + f" {F[-1][0]:.1f},{FY} {F[0][0]:.1f},{FY}"
    g = [f'<polygon points="{front}" fill="url(#ff)"/>']
    g.append(f'<polygon points="{F[-1][0]:.1f},{F[-1][1]:.1f} {Bk[-1][0]:.1f},{Bk[-1][1]:.1f} {Bk[-1][0]:.1f},{FY + DEPY} {F[-1][0]:.1f},{FY}" fill="url(#cap)"/>')
    for i in range(59):
        t = ((FY - (F[i][1] + F[i + 1][1]) / 2) - 12) / maxh
        col = mix(BUTTER, TANG, min(1, max(0, t * 1.15)))
        g.append(f'<polygon points="{F[i][0]:.1f},{F[i][1]:.1f} {F[i + 1][0]:.1f},{F[i + 1][1]:.1f} {Bk[i + 1][0]:.1f},{Bk[i + 1][1]:.1f} {Bk[i][0]:.1f},{Bk[i][1]:.1f}" '
                 f'fill="{col}" stroke="{mix(col, "#000", .35)}" stroke-width=".6" stroke-linejoin="round"/>')
    ridge = "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in F)
    g.append(f'<path d="{ridge}" fill="none" stroke="{mix(BUTTER, "#fff", .5)}" stroke-width="2" stroke-linejoin="round"/>')
    c.add(f'<g class="rib">{"".join(g)}</g>')
    c.anim(kf("rise", [(0, "transform:scaleY(.02)"), (20, "transform:scaleY(1.04)"), (26, "transform:scaleY(1)"), (88, "transform:scaleY(1)"), (96, "transform:scaleY(.02)"), (100, "transform:scaleY(.02)")]) +
           f".rib{{transform-origin:{FULL_W // 2}px {FY}px;animation:rise 11s cubic-bezier(.3,.8,.3,1) infinite}}")
    # dot riding the ridge
    pk = max(range(60), key=lambda i: vals[i])
    static_dot = f'<circle cx="{F[pk][0]:.1f}" cy="{F[pk][1]:.1f}" r="6.5" fill="{BUTTER}" stroke="#fff" stroke-width="2"/>'
    anim_dot = (f'<g class="dotg"><circle r="13" fill="{BUTTER}" opacity=".25"/><circle r="6.5" fill="{BUTTER}" stroke="#fff" stroke-width="2"/>'
                f'<animateMotion dur="8s" repeatCount="indefinite" path="{ridge}" rotate="0" calcMode="linear"/></g>')
    c.add(c.motion(anim_dot, static_dot))
    c.anim(kf("dotv", [(0, "opacity:0"), (26, "opacity:0"), (30, "opacity:1"), (88, "opacity:1"), (92, "opacity:0"), (100, "opacity:0")]) + ".dotg{animation:dotv 11s linear infinite}")
    # peak tag
    px_, py_ = F[pk]
    tt = f"Peak  ·  {short(days[pk]['date'])}  ·  {vals[pk]}"
    tw_ = W("m4", tt, 12.5) + 26
    tx = min(max(px_ - tw_ / 2, 40), FULL_W - 40 - tw_)
    c.add(f'<g class="ptag"><rect x="{f1(tx)}" y="{f1(py_ - 56)}" width="{f1(tw_)}" height="28" rx="14" fill="{BUTTER}"/>'
          f'<path d="M{f1(px_ - 6)} {f1(py_ - 29)}L{f1(px_)} {f1(py_ - 20)}L{f1(px_ + 6)} {f1(py_ - 29)}Z" fill="{BUTTER}"/>' + c.text(tx + tw_ / 2, py_ - 37.5, tt, "m4", 12.5, DARK, "middle") + '</g>')
    c.anim(kf("pt", [(0, "opacity:0;transform:translateY(10px)"), (26, "opacity:0;transform:translateY(10px)"), (31, "opacity:1;transform:translateY(0)"),
                     (86, "opacity:1;transform:translateY(0)"), (90, "opacity:0;transform:translateY(10px)"), (100, "opacity:0")]) + ".ptag{animation:pt 11s ease-out infinite}")
    # axis
    c.add(c.text(X0, FY + 36, short(days[0]["date"]), "m4", 12, MUTED))
    c.add(c.text(X0 + 59 * DX, FY + 36, short(days[-1]["date"]) + "  (today)", "m4", 12, MUTED, "end"))
    return c


# ========================================================================================
#  (8) TROPHY CABINET
# ========================================================================================
METALS = {
    "GOLD": ("#FFF3B8", "#FFD45C", "#B8791C", "#6B3F08"),
    "SILVER": ("#FFFFFF", "#C9CED6", "#6E737C", "#3B3F46"),
    "BRONZE": ("#F7CDA6", "#D68E52", "#7A4318", "#4A2508"),
}
THRESH = {  # bronze, silver, gold
    "commits": (100, 500, 1500), "stars": (5, 25, 100), "pull requests": (10, 50, 200), "repos": (10, 30, 60),
    "followers": (10, 50, 200), "issues": (5, 25, 100), "years": (1, 3, 5),
}


def tier_of(v, thr):
    t = sum(1 for x in thr if v >= x)
    if t >= 3:
        return t, 1.0, None
    lo = thr[t - 1] if t else 0
    return t, (v - lo) / (thr[t] - lo), thr[t]


def trophy_shape(fill, rimfill, stroke_dark):
    return (f'<path d="M-30 -80C-56 -80 -56 -52 -30 -48" fill="none" stroke="{fill}" stroke-width="6" stroke-linecap="round"/>'
            f'<path d="M30 -80C56 -80 56 -52 30 -48" fill="none" stroke="{fill}" stroke-width="6" stroke-linecap="round"/>'
            f'<path d="M-34 -98H34V-80C34 -56 18 -42 0 -38C-18 -42 -34 -56 -34 -80Z" fill="{fill}"/>'
            f'<ellipse cx="0" cy="-98" rx="34" ry="6.5" fill="{rimfill}"/><ellipse cx="0" cy="-98" rx="28" ry="4" fill="{stroke_dark}" opacity=".45"/>'
            f'<rect x="-6" y="-40" width="12" height="20" fill="{fill}"/><ellipse cx="0" cy="-29" rx="11" ry="5" fill="{fill}"/>'
            f'<path d="M-28 -20H28L24 -7H-24Z" fill="{fill}"/><rect x="-33" y="-8" width="66" height="11" rx="3.5" fill="{fill}"/>')


def build_trophies(D):
    H = 540
    c = Card("trophies", FULL_W, H)
    years = max(0, int((dt.date.today() - dt.date.fromisoformat(D["created"])).days / 365.25))
    items = [("commits", D["commits"]), ("stars", D["stars"]), ("pull requests", D["prs"]), ("repos", D["repos"]),
             ("followers", D["followers"]), ("issues", D["issues"]), ("years", years)]
    section_title(c, "Trophy Cabinet", "trophies", sample=D["sample"], right="auto-ranked: bronze, silver, gold")
    c.d('<linearGradient id="spot" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FFE9A8" stop-opacity=".22"/><stop offset="1" stop-color="#FFE9A8" stop-opacity="0"/></linearGradient>')
    c.style(".fl{transform-box:fill-box}")
    slot = 1200 / 7
    for i, (name, v) in enumerate(items):
        cx = 40 + slot * (i + .5)
        thr = THRESH[name]
        t, prog, nxt = tier_of(v, thr)
        metal = ["BRONZE", "BRONZE", "SILVER", "GOLD"][t]
        light, mid, dark, ink = METALS[metal]
        gid = f"cyl{i}"
        stops = (f'<stop offset="0" stop-color="{dark}"/><stop offset=".3" stop-color="{mid}"/><stop offset=".48" stop-color="{light}"/>'
                 f'<stop offset=".7" stop-color="{mid}"/><stop offset="1" stop-color="{dark}"/>')
        gs = f"cyls{i}"        # static twin: highlight parked mid-cylinder
        c.d(f'<linearGradient id="{gs}" gradientUnits="userSpaceOnUse" x1="-34" y1="0" x2="34" y2="0" spreadMethod="repeat">{stops}</linearGradient>')
        if not STATIC:
            c.d(f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="-34" y1="0" x2="34" y2="0" spreadMethod="repeat">{stops}'
                f'<animateTransform attributeName="gradientTransform" type="translate" from="0 0" to="68 0" dur="3.4s" begin="-{f1(i * .5)}s" repeatCount="indefinite"/></linearGradient>')
        # spotlight + pedestal
        c.add(f'<polygon class="spl" points="{f1(cx - 7)},96 {f1(cx + 7)},96 {f1(cx + 78)},312 {f1(cx - 78)},312" fill="url(#spot)"/>')
        c.add(f'<ellipse cx="{f1(cx)}" cy="316" rx="76" ry="22" fill="{mid}" opacity=".09"/>')
        pw, ph, py = 62, 24, 306
        c.add(f'<polygon points="{f1(cx - pw)},{py} {f1(cx)},{py + ph} {f1(cx)},{py + ph + 54} {f1(cx - pw)},{py + 54}" fill="#23262B"/>'
              f'<polygon points="{f1(cx + pw)},{py} {f1(cx)},{py + ph} {f1(cx)},{py + ph + 54} {f1(cx + pw)},{py + 54}" fill="#1A1C20"/>'
              f'<polygon points="{f1(cx)},{py - ph} {f1(cx + pw)},{py} {f1(cx)},{py + ph} {f1(cx - pw)},{py}" fill="#32363D" stroke="#3E434B"/>')
        # trophy (floating)
        dim = ' opacity=".5"' if t == 0 else ""
        engrave = metal if t else "RISING"
        tro = lambda g_: (f'<g class="fl fl{i}"{dim}><g transform="translate({f1(cx)} {py - 10}) scale(1.12)">' + trophy_shape(f"url(#{g_})", light, ink) +
                          c.text(0.8, -62, engrave, "m4", 8.5, light, "middle", ls=1.2, extra='opacity=".75"') + c.text(0, -63, engrave, "m4", 8.5, ink, "middle", ls=1.2) + '</g></g>')
        c.add(c.motion(tro(gid), tro(gs)))
        c.anim(kf(f"fl{i}", [(0, "transform:translateY(0)"), (50, "transform:translateY(-7px)"), (100, "transform:translateY(0)")]) +
               f".fl{i}{{animation:fl{i} {f1(3.6 + (i % 3) * .5)}s ease-in-out infinite;animation-delay:{f1(-i * .6)}s}}")
        # labels
        c.add(c.text(cx, 424, fmt(v), "b8", 28, TEXT, "middle"))
        c.add(c.text(cx, 448, name, "m4", 13, MUTED, "middle"))
        bw = 118
        c.add(f'<rect x="{f1(cx - bw / 2)}" y="462" width="{bw}" height="7" rx="3.5" fill="#23262B"/>'
              f'<rect class="pb" style="animation-delay:{f1(i * .12)}s" x="{f1(cx - bw / 2)}" y="462" width="{f1(max(6, bw * prog))}" height="7" rx="3.5" fill="{mid}"/>')
        nxt_txt = "MAX TIER" if nxt is None else f"next at {fmt(nxt)}"
        c.add(c.text(cx, 490, nxt_txt, "m4", 11, MUTED, "middle"))
        chip = metal if t else "ROOKIE"
        c.add(c.text(cx, 514, chip, "m4", 11, mid, "middle", ls=1.5))
    c.style(".pb{transform-box:fill-box;transform-origin:0 50%}")
    c.anim(kf("pb", [(0, "transform:scaleX(0)"), (18, "transform:scaleX(1)"), (100, "transform:scaleX(1)")]) + ".pb{animation:pb 7s ease-out infinite}" +
           kf("spl", [(0, "opacity:.75"), (50, "opacity:1"), (100, "opacity:.75")]) + ".spl{animation:spl 4s ease-in-out infinite}")
    return c


# ========================================================================================
#  (9) GITHUB ACHIEVEMENTS  -  hex badges, original drawn glyphs
# ========================================================================================
SAMPLE_ACH = [("pull-shark", "Pull Shark", 2), ("quickdraw", "Quickdraw", 1), ("yolo", "YOLO", 1), ("galaxy-brain", "Galaxy Brain", 1),
              ("starstruck", "Starstruck", 1), ("pair-extraordinaire", "Pair Extraordinaire", 1), ("arctic-code-vault-contributor", "Arctic Code Vault", 1),
              ("open-sourcerer", "Open Sourcerer", 1)]


def scrape_achievements(user):
    try:
        req = urllib.request.Request(f"https://github.com/{user}?tab=achievements", headers={"User-Agent": "Mozilla/5.0 profile-cards"})
        with urllib.request.urlopen(req, timeout=25) as r:
            html = r.read().decode("utf-8", "ignore")
    except Exception as e:  # noqa
        print("achievements: scrape failed ->", repr(e)[:100])
        return None
    chunks = re.split(r"achievement=", html)[1:]
    out, seen = [], set()
    for ch in chunks:
        m = re.match(r"([a-z0-9\-]+)", ch)
        if not m:
            continue
        slug = m.group(1)
        if slug in seen:
            continue
        seen.add(slug)
        nm = re.search(r'alt="Achievement: ([^"]+)"', ch[:1500]) or re.search(r"<h3[^>]*>\s*([^<]+?)\s*</h3>", ch[:2500])
        tier = re.search(r">\s*x(\d+)\s*<", ch[:2500])
        out.append((slug, (nm.group(1).strip() if nm else slug.replace("-", " ").title()), int(tier.group(1)) if tier else 1))
    if not out:
        print("achievements: page fetched but no badges parsed (markup change or none earned)")
        return None
    print(f"achievements: scraped {len(out)}")
    return out


def glyph(slug, col, dk):
    s = f'fill="none" stroke="{col}" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"'
    f = f'fill="{col}"'
    g = {
        "pull-shark": f'<path {f} d="M-20 14C-8 14 -3 -2 -5 -18C5 -9 17 3 20 14Z"/><path {s} d="M-22 20q5.5-5 11 0t11 0 11 0"/>',
        "quickdraw": f'<path {f} d="M5 -22L-13 4H-2L-6 22L14 -6H3Z"/>',
        "yolo": f'<polygon {f} points="0,-23 6,-9 21,-12 12,0 21,12 6,9 0,23 -6,9 -21,12 -12,0 -21,-12 -6,-9"/><rect x="-2.6" y="-9" width="5.2" height="11" rx="2.6" fill="{dk}"/><circle cx="0" cy="8" r="3" fill="{dk}"/>',
        "galaxy-brain": f'<path {s} d="M0 0a3.5 3.5 0 1 1 3.5 3.5a7.5 7.5 0 1 1-7.5-7.5a11.5 11.5 0 1 1 11.5 11.5"/><circle cx="-14" cy="-14" r="2" {f}/><circle cx="16" cy="15" r="2" {f}/>',
        "starstruck": f'<polygon {f} points="0,-23 6.6,-7.5 23,-6.4 10.4,4.4 14.3,20.4 0,11.8 -14.3,20.4 -10.4,4.4 -23,-6.4 -6.6,-7.5"/>',
        "pair-extraordinaire": f'<circle cx="-8" cy="0" r="14" {s}/><circle cx="8" cy="0" r="14" {s}/><path {f} d="M0 -6l2 4 4 .6-3 3 .8 4.2-3.8-2-3.8 2 .8-4.2-3-3 4-.6z"/>',
        "arctic-code-vault-contributor": f'<path {s} d="M0 -23V23M-20 -11.5L20 11.5M-20 11.5L20 -11.5M-5 -19L0 -14L5 -19M-5 19L0 14L5 19"/>',
        "mars-2020-helicopter-contributor": f'<circle r="12" {f}/><ellipse rx="23" ry="7" transform="rotate(-24)" {s}/><path {s} d="M-16 -20H16M0 -20V-14"/>',
        "open-sourcerer": f'<circle cx="-10" cy="-14" r="4.5" {s}/><circle cx="-10" cy="14" r="4.5" {s}/><circle cx="12" cy="-4" r="4.5" {s}/><path {s} d="M-10 -9.5V9.5M12 .5C12 9 -10 3 -10 9.5"/>',
        "heart-on-your-sleeve": f'<path {f} d="M0 20C-26 4 -22 -16 -10 -16C-4 -16 0 -11 0 -8C0 -11 4 -16 10 -16C22 -16 26 4 0 20Z"/>',
        "highlight": f'<path {f} d="M-14 12L12 -14L20 -6L-6 20L-18 22Z"/><path {s} d="M-22 26H22"/>',
        "public-sponsor": f'<path {f} d="M0 18C-22 4 -18 -14 -8 -14C-3 -14 0 -10 0 -8C0 -10 3 -14 8 -14C18 -14 22 4 0 18Z"/><circle cx="14" cy="14" r="8" fill="{dk}" stroke="{col}" stroke-width="3"/>',
        "developer-program-member": f'<path {s} d="M-10 -14L-24 0L-10 14M10 -14L24 0L10 14M4 -20L-4 20"/>',
    }
    return g.get(slug, f'<circle r="14" {s}/><path {s} d="M-7 12L-11 24L0 19L11 24L7 12"/>')


def hex_pts(cx, cy, r):
    return " ".join(f"{cx + r * math.cos(math.radians(60 * k - 90)):.1f},{cy + r * math.sin(math.radians(60 * k - 90)):.1f}" for k in range(6))


def build_achievements(D):
    got = scrape_achievements(CFG["user"]) if not STATIC or True else None
    sample = got is None
    ach = got or SAMPLE_ACH
    ach = ach[:8]
    H = 400
    c = Card("achievements", FULL_W, H)
    section_title(c, "GitHub Achievements", "achievements", sample=sample, right="tier chips show x2 / x3")
    n = len(ach)
    slot = 1200 / max(n, 1)
    cols = [TANG, BUTTER, SAGE, BLUSH]
    c.d(f'<linearGradient id="hexg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#23262B"/><stop offset="1" stop-color="#17191C"/></linearGradient>')
    c.style(".hx{transform-box:fill-box;transform-origin:center}")
    for i, (slug, name, tier) in enumerate(ach):
        cx, cy, r = 40 + slot * (i + .5), 212, 62
        col = cols[i % 4]
        body = (f'<polygon points="{hex_pts(cx, cy, r + 6)}" fill="{col}" opacity=".16"/>'
                f'<polygon points="{hex_pts(cx, cy, r)}" fill="url(#hexg)" stroke="{col}" stroke-width="3" stroke-linejoin="round"/>'
                f'<polygon points="{hex_pts(cx, cy, r - 10)}" fill="none" stroke="{col}" stroke-opacity=".28" stroke-width="1.2" stroke-linejoin="round"/>'
                f'<g transform="translate({f1(cx)} {f1(cy)}) scale(1.28)">{glyph(slug, col, "#17191C")}</g>')
        if tier > 1:
            body += (f'<circle cx="{f1(cx + 44)}" cy="{f1(cy - 44)}" r="17" fill="{col}" stroke="{CARD}" stroke-width="3"/>' +
                     c.text(cx + 44, cy - 38.5, f"x{tier}", "b8", 15, DARK, "middle"))
        c.add(f'<g class="hx hx{i}">{body}</g>')
        lines = wrap("b7", name, 16, slot - 18)[:2]
        for k, l in enumerate(lines):
            c.add(c.text(cx, cy + r + 38 + k * 20, l, "b7", 16, TEXT, "middle"))
        c.anim(kf(f"hs{i}", [(0, "opacity:0;transform:rotate(-200deg) scale(.1)"), (9, "opacity:1;transform:rotate(12deg) scale(1.08)"), (13, "transform:rotate(0) scale(1)"),
                            (54, "transform:scaleX(1)"), (58, "transform:scaleX(0)"), (62, "transform:scaleX(1)"), (90, "opacity:1;transform:scaleX(1)"),
                            (96, "opacity:0;transform:rotate(200deg) scale(.1)"), (100, "opacity:0;transform:rotate(200deg) scale(.1)")]) +
               f".hx{i}{{animation:hs{i} 12s cubic-bezier(.3,.8,.3,1) infinite both;animation-delay:{f1(i * .2)}s}}")
    return c


# ========================================================================================
#  (10) 2026 HIGHLIGHTS  (replaces the competitive-programming card)
# ========================================================================================
def wm_glyph(kind, col):
    if kind == "gov":
        return (f'<g fill="{col}"><path d="M-70 -20L0 -70L70 -20Z"/><rect x="-62" y="-12" width="14" height="62"/><rect x="-32" y="-12" width="14" height="62"/>'
                f'<rect x="18" y="-12" width="14" height="62"/><rect x="48" y="-12" width="14" height="62"/><rect x="-76" y="56" width="152" height="14" rx="3"/></g>')
    if kind == "crown":
        return f'<g fill="{col}"><path d="M-70 40L-80 -40L-35 -5L0 -60L35 -5L80 -40L70 40Z"/><rect x="-70" y="48" width="140" height="16" rx="4"/></g>'
    if kind == "brief":
        return (f'<g fill="{col}"><rect x="-72" y="-30" width="144" height="94" rx="14"/></g><path d="M-26 -30V-48A8 8 0 0 1 -18 -56H18A8 8 0 0 1 26 -48V-30" fill="none" stroke="{col}" stroke-width="12"/>')
    return f'<g fill="{col}"><path d="M0 -76C6 -30 30 -6 76 0C30 6 6 30 0 76C-6 30 -30 6 -76 0C-30 -6 -6 -30 0 -76Z"/></g>'


def build_highlights(D):
    H = 360
    c = Card("highlights", FULL_W, H)
    section_title(c, "2026 Highlights", "year-in-review", right="no leaderboard needed")
    n = 4
    gap = 20
    cw = (1200 - gap * (n - 1)) / n
    ch = 230
    y0 = 112
    for i, (title, desc, chip, col, wm) in enumerate(CFG["highlights"]):
        x = 40 + i * (cw + gap)
        cid = f"hc{i}"
        c.d(f'<clipPath id="{cid}"><rect x="{f1(x)}" y="{y0}" width="{f1(cw)}" height="{ch}" rx="20"/></clipPath>')
        shine = ""
        if not STATIC:
            shine = (f'<rect class="shn shn{i}" x="{f1(x - 60)}" y="{y0 - 10}" width="46" height="{ch + 20}" fill="url(#shine2)" transform="skewX(-18)"/>')
        t_lines = wrap("b8", title, 24, cw - 44)
        body = f'<rect x="{f1(x)}" y="{y0}" width="{f1(cw)}" height="{ch}" rx="20" fill="{col}"/>'
        body += f'<g transform="translate({f1(x + cw - 56)} {y0 + ch - 58}) scale(.8)" opacity=".11">{wm_glyph(wm, DARK)}</g>'
        body += c.text(x + 22, y0 + 34, "2026", "m4", 12.5, DARK, ls=1.5, extra='opacity=".7"')
        yy = y0 + 66
        for l in t_lines:
            body += c.text(x + 22, yy, l, "b8", 24, DARK)
            yy += 27
        yy += 8
        for l in wrap("b5", desc, 14.5, cw - 44)[:4]:
            body += c.text(x + 22, yy, l, "b5", 14.5, DARK, extra='opacity=".82"')
            yy += 19
        cwid = W("m4", chip, 11.5, .6) + 22
        body += (f'<rect x="{f1(x + 22)}" y="{y0 + ch - 44}" width="{f1(cwid)}" height="24" rx="12" fill="{DARK}"/>' +
                 c.text(x + 22 + cwid / 2, y0 + ch - 27.5, chip, "m4", 11.5, col, "middle", ls=.6))
        c.add(f'<g class="hfl hfl{i}"><g clip-path="url(#{cid})">{body}{shine}</g></g>')
        c.anim(kf(f"hf{i}", [(0, "transform:translateY(0)"), (50, "transform:translateY(-6px)"), (100, "transform:translateY(0)")]) +
               f".hfl{i}{{animation:hf{i} {f1(4 + i * .4)}s ease-in-out infinite}}")
        c.anim(kf(f"sh{i}", [(0, "transform:translateX(0)"), (55, "transform:translateX(0)"), (80, f"transform:translateX({f1(cw + 160)}px)"), (100, f"transform:translateX({f1(cw + 160)}px)")]) +
               f".shn{i}{{animation:sh{i} {f1(6 + i * .5)}s ease-in-out infinite}}")
    c.d('<linearGradient id="shine2" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".5"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    c.style(".shn{transform-box:view-box}")
    return c


# ========================================================================================
#  (11) PROJECT CARDS  (one SVG each so each can be a link in the README)
# ========================================================================================
def build_project(i, p):
    c = Card(f"project-{i + 1}", HALF_W, 262, frame=False)
    col = p["color"]
    ball_gradients(c)
    c.add(f'<rect width="{HALF_W}" height="262" rx="18" fill="{col}"/>')
    c.add(f'<g transform="translate(470 150) rotate(-12)" opacity=".13"><circle r="92" fill="{DARK}"/></g>')
    c.d(f'<clipPath id="pc"><rect width="{HALF_W}" height="262" rx="18"/></clipPath>')
    # repo icon + name
    c.add(f'<g transform="translate(30 32)" fill="none" stroke="{DARK}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" opacity=".85"><path d="M3 3.5A2.5 2.5 0 0 1 5.5 1H18v16H5.5a2.5 2.5 0 0 0 0 5H18"/><path d="M3 3.5V19"/></g>')
    c.add(c.text(64, 51, p["repo"], "b8", 24, DARK))
    cw = W("m4", p["chip"], 12, .4) + 24
    c.add(f'<rect x="{f1(HALF_W - 30 - cw)}" y="30" width="{f1(cw)}" height="26" rx="13" fill="none" stroke="{DARK}" stroke-width="1.6" opacity=".7"/>' +
          c.text(HALF_W - 30 - cw / 2, 47.5, p["chip"], "m4", 12, DARK, "middle", ls=.4))
    for k, l in enumerate(wrap("b5", p["desc"], 18, HALF_W - 60)[:2]):
        c.add(c.text(30, 98 + k * 26, l, "b5", 18, DARK, extra='opacity=".85"'))
    # language pill
    lw = W("m4", p["lang"], 13) + 40
    c.add(f'<rect x="30" y="156" width="{f1(lw)}" height="30" rx="15" fill="{DARK}"/><circle cx="48" cy="171" r="6" fill="{p["dot"]}"/>' +
          c.text(62, 175.5, p["lang"], "m4", 13, TEXT))
    # tech logo chips
    x = 30
    for k, t in enumerate(p["tech"]):
        gid = ball(c, t, 17, shadow=False)
        c.add(f'<g class="chip" style="animation-delay:{f1(k * .25)}s" transform="translate({f1(x + 17)} 224)"><g class="cp"><use href="#{gid}"/></g></g>')
        x += 44
    c.style(".cp{transform-box:fill-box;transform-origin:center}")
    c.anim(kf("cpb", [(0, "transform:translateY(0)"), (50, "transform:translateY(-4px)"), (100, "transform:translateY(0)")]) + ".cp{animation:cpb 2.4s ease-in-out infinite;animation-delay:inherit}")
    # shine
    if not STATIC:
        c.add(f'<g clip-path="url(#pc)"><rect class="pshine" x="-80" y="-10" width="60" height="290" fill="url(#shine3)" transform="skewX(-18)"/></g>')
        c.d('<linearGradient id="shine3" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".45"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
        c.style(".pshine{transform-box:view-box}")
        c.anim(kf("psh", [(0, "transform:translateX(0)"), (60, "transform:translateX(0)"), (85, "transform:translateX(820px)"), (100, "transform:translateX(820px)")]) + f".pshine{{animation:psh {f1(6 + i)}s ease-in-out infinite}}")
    return c


# ========================================================================================
#  (12) LINK BUTTONS + FOOTER
# ========================================================================================
BUTTONS = [("github", "GitHub", "github", "#F3EEE6"), ("linkedin", "LinkedIn", "linkedin", "#0A66C2"), ("x", "X", "x", "#F3EEE6"),
           ("email", "Email", "gmail", "#EA4335"), ("portfolio", "Portfolio", "globe", BUTTER), ("leetcode", "LeetCode", "leetcode", "#FFA116"),
           ("dove", "Dove Tech", "globe", SAGE)]


def build_button(i, key, label, ik, col):
    c = Card(f"link-{key}", 150, 56)
    c.d(f'<linearGradient id="ug" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{TANG}" stop-opacity="0"/><stop offset=".5" stop-color="{BUTTER}"/><stop offset="1" stop-color="{TANG}" stop-opacity="0"/></linearGradient>')
    c.d('<filter id="ugl" x="-30%" y="-300%" width="160%" height="700%"><feGaussianBlur stdDeviation="3"/></filter>')
    c.add(f'<g transform="translate(15 17) scale({22 / 24:.3f})"><path d="{icon(ik)["path"]}" fill="{col}"/></g>')
    c.add(c.text(46, 33, label, "b7", 16, TEXT))
    c.add(f'<rect class="glow" x="20" y="45" width="110" height="3" rx="1.5" fill="url(#ug)" filter="url(#ugl)"/><rect x="20" y="45" width="110" height="2.2" rx="1.1" fill="url(#ug)"/>')
    c.anim(kf("gl", [(0, "opacity:.35"), (50, "opacity:1"), (100, "opacity:.35")]) + f".glow{{animation:gl 2.6s ease-in-out infinite;animation-delay:{f1(i * .3)}s}}")
    return c


def build_footer():
    c = Card("footer", FULL_W, 96)
    msg = "Thanks for stopping by — let's build something that scales."
    c.add(c.text(60, 58, ">", "m4", 24, TANG))
    c.add(typewriter_mo(c, 60 + W("m4", "> ", 24), 58, [msg], 24, TEXT, slot=11.0, type_s=4.6))
    return c


# ========================================================================================
#  README
# ========================================================================================
def readme():
    L = CFG["links"]
    u = CFG["user"]
    img = lambda n, w="100%": f'<img src="profile/cards/{n}.svg" width="{w}" alt="{n}"/>'
    proj = []
    for i, p in enumerate(CFG["projects"]):
        href = p["url"] or f"https://github.com/{u}?tab=repositories"
        proj.append(f'<a href="{href}">{img(f"project-{i + 1}", "49%")}</a>')
    btn = "".join(f'<a href="{L[k]}">{img(f"link-{k}", "13.4%")}</a>' for k, *_ in BUTTONS)
    return f"""<div align="center">

{img("header")}

<img src="https://komarev.com/ghpvc/?username={u}&label=PROFILE+VIEWS&color=ff8a3d&style=for-the-badge" alt="profile views"/>

{img("about")}

{img("stack")}

{img("stats", "49%")}
{img("langs", "49%")}

{img("streak")}

{img("tetris")}

{img("activity")}

{img("trophies")}

{img("achievements")}

{img("highlights")}

{proj[0]}
{proj[1]}
{proj[2]}
{proj[3]}

{btn}

{img("footer")}

</div>
"""


def workflow():
    return """name: profile-cards

on:
  schedule:
    - cron: "17 3 * * *"        # daily, 03:17 UTC
  workflow_dispatch:
  push:
    paths:
      - "profile/**"

permissions:
  contents: write

jobs:
  render:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install fonttools pillow
      - name: Render cards
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        run: python profile/render.py
      - name: Commit changed cards
        run: |
          git config user.name  "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          git add profile/cards
          if git diff --cached --quiet; then
            echo "cards unchanged"
          else
            git commit -m "chore(profile): refresh cards"
            git push
          fi
"""


# ========================================================================================
#  main
# ========================================================================================
def main():
    print(f"rendering cards -> {OUT}   (STATIC={'1' if STATIC else '0'})")
    D = get_data()
    av, stand = get_avatar(CFG["user"])
    if stand:
        D["sample"] = True
    cards = [build_header(D, av, stand), build_about(D, av, stand), build_stack(D), build_stats(D), build_langs(D),
             build_streak(D), build_tetris(D), build_activity(D), build_trophies(D), build_achievements(D), build_highlights(D)]
    cards += [build_project(i, p) for i, p in enumerate(CFG["projects"])]
    cards += [build_button(i, *b) for i, b in enumerate(BUTTONS)]
    cards.append(build_footer())
    OUT.mkdir(parents=True, exist_ok=True)
    for cd in cards:
        cd.write()
    if "OUT_DIR" not in os.environ:
        (ROOT.parent / "README.md").write_text(readme(), encoding="utf-8")
        wf = ROOT.parent / ".github" / "workflows" / "profile-cards.yml"
        wf.parent.mkdir(parents=True, exist_ok=True)
        wf.write_text(workflow(), encoding="utf-8")
    if _missing:
        print("WARNING characters missing from fonts:", "".join(sorted(_missing)))
    print("done.")


if __name__ == "__main__":
    main()
