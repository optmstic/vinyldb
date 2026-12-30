"""Build the static site that gets published to GitHub Pages.

Reads collection.db, writes docs/index.html + docs/data.json, and shrinks
covers/ into docs/covers/.
"""

import colorsys
import json
import shutil
import sqlite3
import sys
from collections import Counter
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from PIL import Image

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).parent
DB_PATH = ROOT / "collection.db"
COVERS_DIR = ROOT / "covers"
SITE_DIR = ROOT / "docs"
TEMPLATE = ROOT / "templates" / "static.html"
# How a band spells its own name, for bands that Discogs credits in several ways.
# Others that differ only in spaces, capitals or punctuation use their most common spelling.
PREFERRED_ARTISTS = ["GusGus", "Godspeed You! Black Emperor"]
# Records credited to another name of a band: they keep that name but sort and link with the band.
SAME_BAND = {"Ghost B.C.": "Ghost"}
# Titles to show instead of the one on Discogs, by release id.
ALBUM_TITLES = {13636246: "Rammstein"}  # officially untitled, but sold and known under this name
COVER_SIZE = 500  # px; about twice the size shown, for sharp high-density screens


def embed_json(data):
    """JSON that is safe inside a <script> tag, whatever the titles contain."""
    return json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")


def shrink_cover(src, dest):
    try:
        with Image.open(src) as img:
            img = img.convert("RGB")
            img.thumbnail((COVER_SIZE, COVER_SIZE), Image.Resampling.LANCZOS)
            img.save(dest, "JPEG", quality=82, optimize=True, progressive=True)
    except OSError as e:
        print(f"  warning: can't shrink {src.name}, copying it: {e}", file=sys.stderr)
        shutil.copy(src, dest)


@lru_cache(maxsize=None)
def cover_colours(path, _modified):
    """CSS background colours for a cover, for light and dark mode: (day, night).

    They follow the cover's most prominent colour and its brightness. Covers with little
    colour get a grey, so there are many greys rather than one.
    """
    try:
        with Image.open(path) as img:
            img.draft("RGB", (64, 64))
            data = img.convert("RGB").resize((24, 24), Image.Resampling.BOX).tobytes()
    except OSError:
        return None, None
    pixels = [tuple(c / 255 for c in data[i:i + 3]) for i in range(0, len(data), 3)]
    average = [sum(channel) / len(pixels) for channel in zip(*pixels)]
    brightness = 0.299 * average[0] + 0.587 * average[1] + 0.114 * average[2]

    hues = {}  # twelfth of the colour wheel -> [weight, sum of offset * weight, sum of saturation * weight]
    for pixel in pixels:
        h, s, v = colorsys.rgb_to_hsv(*pixel)
        if v > 0.27:
            bucket = round(h * 12)
            entry = hues.setdefault(bucket % 12, [0, 0, 0])
            weight = s * s * v
            entry[0] += weight
            entry[1] += (h * 12 - bucket) * weight
            entry[2] += s * weight
    bucket, (weight, offset, saturation) = max(hues.items(), key=lambda kv: kv[1][0], default=(0, (0, 0, 0)))

    if weight > 8:
        hue = (bucket + offset / weight) / 12 % 1
        saturation /= weight
        return (readable(hue, 0.4 + 0.45 * saturation, 0.66 + 0.16 * brightness, dark_text=True),
                readable(hue, 0.2 + 0.42 * saturation, 0.18 + 0.2 * brightness, dark_text=False))
    hue, cast, _ = colorsys.rgb_to_hsv(*average)
    return (readable(hue, min(cast, 0.16), 0.68 + 0.22 * brightness, dark_text=True),
            readable(hue, min(cast * 0.5, 0.1), 0.12 + 0.27 * brightness, dark_text=False))


def readable(hue, saturation, lightness, dark_text):
    """CSS colour, made lighter or darker if needed so that text on it has a contrast of about 6:1."""
    while True:
        rgb = colorsys.hls_to_rgb(hue, lightness, saturation)
        linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
        luminance = 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
        if luminance > 0.31 if dark_text else luminance < 0.125:
            return "#" + "".join(f"{round(c * 255):02x}" for c in rgb)
        lightness += 0.01 if dark_text else -0.01


def artist_key(name):
    """Name without spaces, capitals or punctuation; None for names like "!!!"."""
    return "".join(c for c in name.casefold() if c.isalnum()) or None


def unify_artists(releases):
    """Give each band one spelling, so its records sort and link together."""
    spellings = {}
    for r in releases:
        spellings.setdefault(artist_key(r["artist"]), Counter())[r["artist"]] += 1
    chosen = {key: names.most_common(1)[0][0] for key, names in spellings.items()}
    chosen.update((artist_key(name), name) for name in PREFERRED_ARTISTS)
    for r in releases:
        key = artist_key(r["artist"])
        if key:
            r["artist"] = chosen[key]
        r["band"] = SAME_BAND.get(r["artist"], r["artist"])


def load_releases():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT release_id, artist, album, genre, style, year, original_year, reissue,
               edition, color, country, date_added, cover_path
        FROM releases
        ORDER BY artist COLLATE NOCASE,
                 COALESCE(original_year, year),
                 album COLLATE NOCASE
        """
    ).fetchall()
    conn.close()
    releases = [dict(r) for r in rows]
    unify_artists(releases)
    for r in releases:
        r["album"] = ALBUM_TITLES.get(r["release_id"], r["album"])
        cover = ROOT / r["cover_path"] if r["cover_path"] else None
        r["day"], r["night"] = cover_colours(cover, cover.stat().st_mtime) if cover and cover.exists() else (None, None)
    return releases


def load_data():
    releases = load_releases()
    return {
        "releases": releases,
        "genres": sorted({g.strip() for r in releases for g in (r["genre"] or "").split(",") if g.strip()}),
        "countries": sorted({r["country"] for r in releases if r["country"]}),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "count": len(releases),
    }


def main():
    if not DB_PATH.exists():
        print("collection.db not found — run scrape_collection.py first", file=sys.stderr)
        sys.exit(1)

    SITE_DIR.mkdir(exist_ok=True)
    data = load_data()
    (SITE_DIR / "data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    html = TEMPLATE.read_text(encoding="utf-8")
    html = html.replace("__EMBEDDED_DATA__", embed_json(data))
    (SITE_DIR / "index.html").write_text(html, encoding="utf-8")

    site_covers = SITE_DIR / "covers"
    if site_covers.exists():
        shutil.rmtree(site_covers)
    if COVERS_DIR.exists():
        site_covers.mkdir()
        for src in sorted(COVERS_DIR.glob("*.jpg")):
            shrink_cover(src, site_covers / src.name)

    favicon = ROOT / "favicon.svg"
    if favicon.exists():
        shutil.copy(favicon, SITE_DIR / "favicon.svg")

    # Jekyll off so dotfiles/underscores in site/ aren't skipped.
    (SITE_DIR / ".nojekyll").write_text("")

    print(f"Built docs/ with {data["count"]} releases.")


if __name__ == "__main__":
    main()
