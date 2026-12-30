# vinyldb

Personal project for browsing and publishing a Discogs vinyl collection.

`vinyldb` creates a local database and static website from a Discogs collection, enriches each release with metadata, downloads cover art, and publishes a browsable collection through GitHub Pages.

---

## What it does

- Scrapes a Discogs collection using the Discogs API
- Stores the collection in SQLite and CSV formats
- Detects original release year, reissue/repress status, editions, and coloured vinyl variants
- Fetches cover art from Deezer, with Discogs image fallback
- Supports manual cover overrides through `covers_override.json`
- Provides a local Flask viewer
- Browses like a record shop: a colour wall of sleeves, with each record drawn in its real vinyl colour, plus categories, search and a page for each record
- Generates a static `docs/` site for GitHub Pages, with covers shrunk to load fast
- Includes a GitHub Actions workflow for scheduled collection refreshes

---

## Repository structure

```text
.
├── app.py                  # Local Flask viewer
├── build_static.py          # Static site generator
├── scrape_collection.py     # Discogs scraper and metadata enrichment
├── collection.csv           # Exported collection data
├── collection.db            # SQLite database
├── covers/                  # Downloaded cover images
├── covers_override.json     # Manual cover override rules
├── requirements.txt         # Python dependencies
└── README.md
```

---

## Local setup

Install dependencies:

```bash
pip install -r requirements.txt
```

Create a `.env` file with your Discogs credentials:

```env
DISCOGS_TOKEN=your_token_here
DISCOGS_USERNAME=your_username_here
```

Scrape the collection and run the local viewer:

```bash
python scrape_collection.py
python app.py
```

Then open:

```text
http://127.0.0.1:5000
```

---

## Automatic updates

The GitHub Actions workflow keeps the site in sync with Discogs:

- **Several times a day:** asked for every 10 minutes, though GitHub skips many of these runs. Fetches discs added to the collection and drops removed ones. If nothing changed, the site isn't rebuilt.
- **Monthly:** refreshes every disc, to pick up corrections made on Discogs.
- **On changes to the template or build script in `main`:** rebuilds the site.

GitHub may start scheduled runs late. To update right away, use **Run workflow** in the Actions tab, and tick the checkbox there to refresh every disc.

To do the quick update locally:

```bash
python scrape_collection.py --changes-only
```

---

## Refreshing covers

Force a full cover re-fetch after changing sources or override logic:

```bash
python scrape_collection.py --refresh-covers
```

---

## Fixing incorrect covers

Add an entry to `covers_override.json` using the Discogs release ID as the key.

Use either a direct image URL:

```json
{
  "32416002": "https://example.com/correct-cover.jpg"
}
```

Or force the Discogs primary image:

```json
{
  "31128872": "discogs"
}
```

Overrides for discs already in the collection are applied on a full refresh (monthly, or run manually). They take priority over the automatic Deezer → Discogs fallback chain.

---

## Publishing with GitHub Pages

1. Generate the static site:

   ```bash
   python build_static.py
   ```

2. Enable GitHub Pages for the repository:
   - Source: deploy from branch
   - Branch: `main`
   - Folder: `/docs`

3. Add repository secrets for automated scraping:
   - `DISCOGS_TOKEN`
   - `DISCOGS_USERNAME`

Published site:

```text
https://optmstic.github.io/vinyldb/
```

---

## Technologies

`Python` · `Flask` · `SQLite` · `Discogs API` · `GitHub Pages` · `GitHub Actions`
