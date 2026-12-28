"""Génère stats.svg : l'activité GitHub de Souf-F, grille normale qui se change en ville 3D.

Sources publiques uniquement (calendrier de contributions, liste des dépôts).
Bibliothèque standard seulement. Lancé chaque jour par .github/workflows/stats.yml.

Animation en boucle (14 s) : grille à plat comme sur GitHub, bascule en vue 3D,
les colonnes montent, puis tout redescend. Au survol (SVG ouvert seul), la 3D reste.
"""
import datetime as dt
import html
import json
import math
import os
import re
import urllib.request
from collections import Counter
from pathlib import Path

USER = "Souf-F"
OUT = Path(__file__).resolve().parent.parent / "stats.svg"
W, H = 1200, 440
LOOP = 14  # secondes

# Vue 3D : une semaine vers la droite, un jour vers l'avant (repère de la grille).
UX, UY = 11.6, 2.5
VX, VY = -7.0, 6.2
ORIGIN = (98, 170)
ISO = f"matrix({UX},{UY},{VX},{VY},{ORIGIN[0]},{ORIGIN[1]})"
FLAT = "matrix(12,0,0,12,68,158)"  # la grille telle que GitHub l'affiche
BAR_MAX = 118
GAP = 0.8  # taille d'une case dans la grille (1 = sans espace)

# Couleurs de la carte (mêmes teintes que banner.svg).
C = {
    "bg": ("#0a0a0a", "#111111", "#171717"),
    "halo": "#cfcfcf",
    "empty": "#1e1e1e",
    "bar": ("#3a3a3a", "#bdbdbd", "#ffffff"),  # peu, beaucoup, record
    "accent": "#e6e6e6",
    "lang": ("#ffffff", "#6b6b6b"),
    "text": "#f5f5f5",
    "soft": "#c8c8c8",
}


def get(url, accept="text/html"):
    headers = {"User-Agent": "profile-stats", "Accept": accept}
    token = os.environ.get("GITHUB_TOKEN")
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=20) as r:
        return r.read().decode("utf-8")


def contributions():
    page = get(f"https://github.com/users/{USER}/contributions")
    cells = {
        (int(d), int(w)): date
        for date, d, w in re.findall(
            r'data-date="(\d{4}-\d\d-\d\d)"\s+id="contribution-day-component-(\d+)-(\d+)"', page)
    }
    counts = {
        (int(d), int(w)): 0 if n == "No" else int(n)
        for d, w, n in re.findall(
            r'for="contribution-day-component-(\d+)-(\d+)"[^>]*>(No|\d+) contribution', page)
    }
    if not cells or cells.keys() != counts.keys():
        raise SystemExit("Calendrier de contributions illisible : la page GitHub a changé.")
    return [(cells[k], k[1], k[0], counts[k]) for k in sorted(cells, key=lambda k: cells[k])]


def languages():
    repos = json.loads(get(
        f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner",
        "application/vnd.github+json"))
    own = [r for r in repos if not r["fork"] and r["name"] != USER]
    langs = Counter(r["language"] for r in own if r["language"])
    return len(own), langs


def mix(a, b, t):
    pa = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    pb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(pa, pb))


def shade(c, k):
    return "#" + "".join(f"{round(int(c[i:i + 2], 16) * k):02x}" for i in (1, 3, 5))


def pt(x, y):
    return f"{x:.1f},{y:.1f}"


def tone(c, peak):
    """Couleur d'un jour : la même à plat (case) et en 3D (dessus de la colonne)."""
    if not c:
        return C["empty"]
    t = math.sqrt(c / peak)
    lo, hi, top = C["bar"]
    return mix(lo, hi, t / .8) if t < .8 else mix(hi, top, (t - .8) / .2)


def plane(days, peak):
    """Les cases, dessinées dans le repère de la grille ; c'est leur groupe qui bascule."""
    return "".join(
        f'<rect x="{w}" y="{d}" width="{GAP}" height="{GAP}" rx=".16" fill="{tone(c, peak)}"/>'
        for _, w, d, c in days)


def bars(days, peak):
    ox, oy = ORIGIN
    out = []
    best = max(days, key=lambda d: d[3])
    # Peintre : du plus loin au plus proche de l'œil.
    for date, w, d, c in sorted(days, key=lambda d: -VX * d[1] + UX * d[2]):
        if not c:
            continue
        x0, y0 = ox + w * UX + d * VX, oy + w * UY + d * VY
        ux, uy, vx, vy = UX * GAP, UY * GAP, VX * GAP, VY * GAP
        h = 4 + math.sqrt(c / peak) * BAR_MAX
        top = tone(c, peak)
        a, b = (x0, y0), (x0 + ux, y0 + uy)
        cc, dd = (x0 + ux + vx, y0 + uy + vy), (x0 + vx, y0 + vy)
        up = lambda p: (p[0], p[1] - h)
        bx, by = (b[0] + dd[0]) / 2, cc[1]
        cls = ' class="best"' if (date, c) == (best[0], best[3]) else ""
        out.append(
            f'<g class="bar" style="transform-origin:{bx:.1f}px {by:.1f}px;animation-delay:{w * .02 + d * .04:.2f}s">'
            f'<polygon points="{pt(*dd)} {pt(*cc)} {pt(*up(cc))} {pt(*up(dd))}" fill="{shade(top, .62)}"/>'
            f'<polygon points="{pt(*b)} {pt(*cc)} {pt(*up(cc))} {pt(*up(b))}" fill="{shade(top, .46)}"/>'
            f'<polygon{cls} points="{pt(*up(a))} {pt(*up(b))} {pt(*up(cc))} {pt(*up(dd))}" fill="{top}"/>'
            f'<title>{date} : {c} contribution{"s" if c > 1 else ""}</title></g>')
    return "\n".join(out)


def odometer(text, x, y, size):
    """Chiffres qui défilent comme un compteur jusqu'à la bonne valeur."""
    adv, space, line = size * .56, size * .26, size * 1.1
    out, cx, i = [], x, 0
    for ch in text:
        if not ch.isdigit():
            cx += space
            continue
        strip = "".join(f'<text x="{cx:.1f}" y="{y + k * line:.1f}">{k % 10}</text>' for k in range(20))
        out.append(f'<g class="roll" style="transform:translateY({-(10 + int(ch)) * line:.1f}px);'
                   f'animation-delay:{.4 + i * .12:.2f}s">{strip}</g>')
        cx += adv
        i += 1
    clip = f'<clipPath id="digits"><rect x="{x - 6}" y="{y - size * .82:.1f}" width="{cx - x + 12:.1f}" height="{size:.1f}"/></clipPath>'
    return clip, f'<g clip-path="url(#digits)" class="big">{"".join(out)}</g>'


def fr(n):
    return f"{n:,}".replace(",", " ")


def render(days, repos, langs):
    total = sum(d[3] for d in days)
    active = sum(1 for d in days if d[3])
    peak = max(d[3] for d in days) or 1
    top = langs.most_common(3)
    rest = sum(langs.values()) - sum(n for _, n in top)
    if rest:
        top.append(("Autres", rest))
    all_langs = sum(n for _, n in top) or 1

    rows = []
    for i, (name, n) in enumerate(top):
        y = 308 + i * 24
        pct = n / all_langs
        rows.append(
            f'<text x="796" y="{y}" class="s">{html.escape(name)}</text>'
            f'<text x="1124" y="{y}" class="s n" text-anchor="end">{round(pct * 100)} %</text>'
            f'<rect x="916" y="{y - 6}" width="150" height="3" rx="1.5" fill="#ffffff" fill-opacity=".08"/>'
            f'<rect class="lang" x="916" y="{y - 6}" width="{max(3, 150 * pct):.1f}" height="3" rx="1.5" '
            f'fill="{mix(*C["lang"], i / 3)}" style="animation-delay:{1.2 + i * .12:.2f}s"/>')

    small = [(fr(active), "jours actifs"), (fr(peak), "record sur un jour"), (fr(repos), "dépôts publics")]
    cells = "".join(
        f'<g class="rise" style="animation-delay:{.9 + i * .1:.1f}s">'
        f'<text x="{796 + i * 118}" y="232" class="k">{v}</text>'
        f'<text x="{796 + i * 118}" y="252" class="s" style="font-size:13px">{l}</text></g>'
        for i, (v, l) in enumerate(small))
    clip, counter = odometer(fr(total), 796, 166, 84)
    today = dt.date.today().strftime("%d/%m/%Y")

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="{fr(total)} contributions GitHub sur les 12 derniers mois">
<defs>
  <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{C["bg"][0]}"/><stop offset=".6" stop-color="{C["bg"][1]}"/><stop offset="1" stop-color="{C["bg"][2]}"/></linearGradient>
  <radialGradient id="halo" cx=".32" cy=".62" r=".5"><stop offset="0" stop-color="{C["halo"]}" stop-opacity=".1"/><stop offset="1" stop-color="{C["halo"]}" stop-opacity="0"/></radialGradient>
  <clipPath id="card"><rect width="{W}" height="{H}" rx="18"/></clipPath>
  {clip}
</defs>
<style>
  @keyframes tilt{{0%,18%{{transform:{FLAT}}}26%,84%{{transform:{ISO}}}92%,100%{{transform:{FLAT}}}}}
  @keyframes grow{{0%,27%{{transform:scaleY(0);opacity:0}}36%,68%{{transform:scaleY(1);opacity:1}}74%,100%{{transform:scaleY(0);opacity:0}}}}
  @keyframes rise{{from{{opacity:0;transform:translateY(12px)}}to{{opacity:1;transform:none}}}}
  @keyframes roll{{from{{transform:translateY(0)}}}}
  @keyframes draw{{from{{transform:scaleX(0)}}to{{transform:scaleX(1)}}}}
  @keyframes glow{{0%,100%{{fill-opacity:1}}50%{{fill-opacity:.55}}}}
  text{{font-family:-apple-system,BlinkMacSystemFont,"SF Pro Display","Segoe UI",Helvetica,Arial,sans-serif}}
  .m{{font-family:ui-monospace,"SF Mono",Menlo,Consolas,monospace;font-size:13px;letter-spacing:3.5px;fill:{C["accent"]};fill-opacity:.8}}
  .s{{font-size:15px;fill:{C["soft"]};fill-opacity:.62}}
  .n{{font-variant-numeric:tabular-nums}}
  .k{{font-size:26px;font-weight:300;fill:{C["text"]}}}
  .big{{font-size:84px;font-weight:200;fill:{C["text"]};font-variant-numeric:tabular-nums}}
  .plane{{transform:{FLAT};animation:tilt {LOOP}s cubic-bezier(.65,0,.35,1) infinite}}
  .bar{{animation:grow {LOOP}s cubic-bezier(.2,.8,.2,1) infinite both}}
  .best{{animation:glow 2.6s ease-in-out infinite}}
  .roll{{animation:roll 1.6s cubic-bezier(.16,1,.3,1) both}}
  .rise{{animation:rise 1s cubic-bezier(.2,.8,.2,1) both}}
  .lang{{transform-box:fill-box;transform-origin:left center;animation:draw 1.1s cubic-bezier(.2,.8,.2,1) both}}
  svg:hover .plane{{animation:none;transform:{ISO}}}
  svg:hover .bar{{animation:none;transform:none;opacity:1}}
  @media (prefers-reduced-motion: reduce){{
    *{{animation:none!important}}
    .plane{{transform:{ISO}}}
  }}
</style>
<rect width="{W}" height="{H}" rx="18" fill="url(#bg)"/>
<rect width="{W}" height="{H}" rx="18" fill="url(#halo)"/>
<g clip-path="url(#card)">
<g class="plane">{plane(days, peak)}</g>
<g class="bars">
{bars(days, peak)}
</g>
<line x1="760" y1="60" x2="760" y2="380" stroke="#ffffff" stroke-opacity=".07"/>
<g class="rise" style="animation-delay:.2s"><text x="796" y="84" class="m">ACTIVITÉ GITHUB</text></g>
{counter}
<g class="rise" style="animation-delay:.6s"><text x="796" y="192" class="s">contributions sur les 12 derniers mois</text></g>
{cells}
<g class="rise" style="animation-delay:1s"><text x="796" y="284" class="m" style="font-size:11px">LANGAGES DES DÉPÔTS</text></g>
{"".join(rows)}
<text x="796" y="{H - 28}" class="s" style="font-size:12px;fill-opacity:.38">Mis à jour le {today}</text>
</g>
<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="17.5" fill="none" stroke="#ffffff" stroke-opacity=".08"/>
</svg>
'''


if __name__ == "__main__":
    days = contributions()
    repos, langs = languages()
    OUT.write_text(render(days, repos, langs), encoding="utf-8")
    print(f"{OUT.name} : {sum(d[3] for d in days)} contributions, {repos} dépôts")
