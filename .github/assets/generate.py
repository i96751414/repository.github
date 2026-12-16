"""Generate repository.github artwork: icon.png, fanart.jpg and the README banners/social preview in this folder.

Dev only (lives under .github, which is export-ignored). Needs cairosvg and Pillow, plus the Space Grotesk and
IBM Plex Sans fonts installed locally:

    pip install cairosvg pillow
    python .github/assets/generate.py
"""
import io
import os
import subprocess

import cairosvg
from PIL import Image, ImageFont

PLEX = ImageFont.truetype(subprocess.check_output(
    ["fc-match", "-f", "%{file}", "IBM Plex Sans:regular"]).decode(), 100)

ASSETS = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(ASSETS))

DARK = dict(bg1="#0B1626", bg2="#16324F", text="#F2F6FA", muted="#9FB3C8", chip="#1C3A5A", chip_text="#CFE3F2",
            ghost="#3DD6C6", grid="#FFFFFF")
LIGHT = dict(bg1="#F7FAFC", bg2="#E3EEF6", text="#0B1626", muted="#4A6178", chip="#FFFFFF", chip_text="#1E4D6B",
             ghost="#1E9E94", grid="#0B1626")

FONT = "Space Grotesk"
BODY = "IBM Plex Sans"


def mark(cx, cy, r, ghost="#3DD6C6", ghost_opacity=0.55):
    """Isometric package (cube) with a branch glyph, inside a dashed 'virtual' hexagon."""
    h = r * 0.8660254  # cos(30)
    p = {
        "t": (cx, cy - r), "ur": (cx + h, cy - r / 2), "lr": (cx + h, cy + r / 2),
        "b": (cx, cy + r), "ll": (cx - h, cy + r / 2), "ul": (cx - h, cy - r / 2), "c": (cx, cy),
    }

    def poly(*keys):
        return " ".join("{:.1f},{:.1f}".format(*p[k]) for k in keys)

    gr = r * 1.32
    gh = gr * 0.8660254
    ghost_pts = [(cx, cy - gr), (cx + gh, cy - gr / 2), (cx + gh, cy + gr / 2), (cx, cy + gr), (cx - gh, cy + gr / 2),
                 (cx - gh, cy - gr / 2)]
    ghost_poly = " ".join("{:.1f},{:.1f}".format(*q) for q in ghost_pts)
    sw = r * 0.035
    # Right face local frame: u along c->ur, v downwards, both in units of r/100. Points are mapped to screen
    # space so the circles stay round and the stroke uniform.
    k = r / 100.0

    def tp(u, v):
        return "{:.1f},{:.1f}".format(cx + h / 100.0 * u, cy - (r / 2) / 100.0 * u + k * v)

    def circle(u, v):
        x, y = (float(n) for n in tp(u, v).split(","))
        return '<circle cx="{:.1f}" cy="{:.1f}" r="{:.1f}" fill="#FFFFFF"/>'.format(x, y, 8.5 * k)

    glyph = (
        '<g fill="none" stroke="#FFFFFF" stroke-width="{sw:.1f}" stroke-linecap="round">'
        '<path d="M{a} L{b}"/><path d="M{c} C{d} {e} {f}"/></g>{c1}{c2}{c3}'
    ).format(sw=7 * k, a=tp(32, 26), b=tp(32, 80), c=tp(32, 66), d=tp(32, 46), e=tp(68, 54), f=tp(68, 32),
             c1=circle(32, 24), c2=circle(32, 82), c3=circle(68, 30))
    return (
        '<g>'
        '<polygon points="{ghost}" fill="none" stroke="{gc}" stroke-opacity="{go}" stroke-width="{gsw:.1f}" '
        'stroke-dasharray="{d1:.1f} {d2:.1f}" stroke-linejoin="round" stroke-linecap="round"/>'
        '<polygon points="{top}" fill="#8BEBE1"/>'
        '<polygon points="{left}" fill="#2DB8AC"/>'
        '<polygon points="{right}" fill="#1A8A82"/>'
        '<polyline points="{edge}" fill="none" stroke="#FFFFFF" stroke-opacity="0.45" stroke-width="{sw:.1f}" '
        'stroke-linejoin="round"/>'
        '{glyph}'
        '</g>'
    ).format(ghost=ghost_poly, gc=ghost, go=ghost_opacity, gsw=r * 0.045, d1=r * 0.12, d2=r * 0.09,
             top=poly("t", "ur", "c", "ul"), edge=poly("ul", "c", "ur"), left=poly("ul", "c", "b", "ll"),
             right=poly("c", "ur", "lr", "b"), sw=sw, glyph=glyph)


def background(w, h, t, dots=True):
    out = (
        '<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="{bg1}"/><stop offset="1" stop-color="{bg2}"/></linearGradient>'
        '<pattern id="dots" width="32" height="32" patternUnits="userSpaceOnUse">'
        '<circle cx="2" cy="2" r="1.4" fill="{grid}" fill-opacity="0.07"/></pattern></defs>'
        '<rect width="{w}" height="{h}" fill="url(#bg)"/>'
    ).format(w=w, h=h, **t)
    if dots:
        out += '<rect width="{w}" height="{h}" fill="url(#dots)"/>'.format(w=w, h=h)
    return out


def svg(w, h, body):
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">{b}</svg>'
            .format(w=w, h=h, b=body))


def chips(x, y, labels, t, size=22):
    out, cx = "", x
    for label in labels:
        width = PLEX.getlength(label) * size / 100.0 + size * 1.6
        out += ('<rect x="{x:.0f}" y="{y}" width="{w:.0f}" height="{hh:.0f}" rx="{rx:.0f}" fill="{chip}" '
                'stroke="{ghost}" stroke-opacity="0.35"/>'
                '<text x="{tx:.0f}" y="{ty:.0f}" font-family="{f}" font-size="{s}" fill="{ct}">{l}</text>').format(
            x=cx, y=y, w=width, hh=size * 1.9, rx=size * 0.95, chip=t["chip"], ghost=t["ghost"], tx=cx + size * 0.8,
            ty=y + size * 1.28, f=BODY, s=size, ct=t["chip_text"], l=label)
        cx += width + size * 0.6
    return out


def icon():
    t = DARK
    body = background(512, 512, t, dots=False) + mark(256, 262, 150, t["ghost"])
    return svg(512, 512, body)


def banner(t, w=1280, h=400):
    body = background(w, h, t)
    body += mark(200, h / 2, 118, t["ghost"])
    body += ('<text x="400" y="{y1}" font-family="{f}" font-weight="700" font-size="76" fill="{text}" '
             'letter-spacing="-1">repository.github</text>').format(y1=h / 2 - 22, f=FONT, **t)
    body += ('<text x="402" y="{y2}" font-family="{f}" font-size="30" fill="{muted}">'
             'A virtual Kodi add-on repository, served straight from GitHub</text>').format(y2=h / 2 + 30, f=BODY, **t)
    body += chips(402, h / 2 + 64, ["No zip hosting", "Per-platform zips", "Private repos"], t)
    return svg(w, h, body)


def social():
    t, w, h = DARK, 1280, 640
    body = background(w, h, t)
    body += mark(w / 2, 220, 120, t["ghost"])
    body += ('<text x="{cx}" y="448" text-anchor="middle" font-family="{f}" font-weight="700" font-size="84" '
             'fill="{text}" letter-spacing="-1">repository.github</text>').format(cx=w / 2, f=FONT, **t)
    body += ('<text x="{cx}" y="504" text-anchor="middle" font-family="{f}" font-size="32" fill="{muted}">'
             'A virtual Kodi add-on repository, served straight from GitHub</text>').format(cx=w / 2, f=BODY, **t)
    labels = ["No zip hosting", "Per-platform zips", "Private repos"]
    size = 22
    total = sum(PLEX.getlength(lb) * size / 100.0 + size * 1.6 for lb in labels) + size * 0.6 * (len(labels) - 1)
    body += chips((w - total) / 2, 544, labels, t, size)
    return svg(w, h, body)


def fanart():
    t, w, h = DARK, 1920, 1080
    body = background(w, h, t)
    body += '<g opacity="0.22">' + mark(1420, 560, 330, t["ghost"], 0.8) + '</g>'
    return svg(w, h, body)


def write(name, content):
    path = os.path.join(ASSETS, name)
    with open(path, "w") as f:
        f.write(content)
    return path


def png(content, path, scale=1):
    cairosvg.svg2png(bytestring=content.encode(), write_to=path, scale=scale)


artwork = {
    "icon.svg": icon(),
    "banner-dark.svg": banner(DARK),
    "banner-light.svg": banner(LIGHT),
    "social-preview.svg": social(),
    "fanart.svg": fanart(),
}
for name, content in artwork.items():
    write(name, content)

png(artwork["icon.svg"], os.path.join(REPO, "icon.png"))
png(artwork["banner-dark.svg"], os.path.join(ASSETS, "banner-dark.png"))
png(artwork["banner-light.svg"], os.path.join(ASSETS, "banner-light.png"))
png(artwork["social-preview.svg"], os.path.join(ASSETS, "social-preview.png"))
buf = io.BytesIO()
cairosvg.svg2png(bytestring=artwork["fanart.svg"].encode(), write_to=buf)
fanart = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
fanart.save(os.path.join(REPO, "fanart.jpg"), quality=88, optimize=True, progressive=True)
