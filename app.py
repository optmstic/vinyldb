"""Local web viewer for the Discogs collection DB.

Uses the same static template as the GitHub Pages build; data is injected
inline on each request so edits to the DB or template appear on refresh.
"""

from pathlib import Path

from flask import Flask, send_from_directory

from build_static import embed_json, load_data

ROOT = Path(__file__).parent
COVERS_DIR = ROOT / "covers"
TEMPLATE = ROOT / "templates" / "static.html"

app = Flask(__name__)


@app.route("/")
def index():
    html = TEMPLATE.read_text(encoding="utf-8")
    return html.replace("__EMBEDDED_DATA__", embed_json(load_data()))


@app.route("/covers/<path:name>")
def covers(name):
    return send_from_directory(COVERS_DIR, name)


@app.route("/favicon.svg")
def favicon():
    return send_from_directory(ROOT, "favicon.svg")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
