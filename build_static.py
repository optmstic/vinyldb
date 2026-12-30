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
def cover_hue(path, _modified):
    """Hue (0-359) of the most prominent colour on a cover, or None if it has little colour."""
    try:
        with Image.open(path) as img:
            img.draft("RGB", (64, 64))
            pixels = img.convert("RGB").resize((24, 24), Image.Resampling.BOX).tobytes()
    except OSError:
        return None
    weights = {}
    for i in range(0, len(pixels), 3):
        h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in pixels[i:i + 3]))
        if v > 0.27:
            weights[round(h * 12) % 12] = weights.get(round(h * 12) % 12, 0) + s * s * v
    hue, weight = max(weights.items(), key=lambda kv: kv[1], default=(0, 0))
    return hue * 30 if weight > 8 else None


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
        cover = ROOT / r["cover_path"] if r["cover_path"] else None
        r["tone"] = cover_hue(cover, cover.stat().st_mtime) if cover and cover.exists() else None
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
