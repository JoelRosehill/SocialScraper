"""Mock social-media platform for the OSINT teaching demo.

Serves fake profile pages that look and behave like real social sites — Open
Graph tags, Twitter card tags, an avatar <img>, and JSON-LD — so the scraper in
`social_scraper.py` can exercise *real* extraction techniques against a target
you are authorized to hit (your own localhost), instead of live platforms.

Profiles are derived from `gallery/manifest.json`; profile pictures are the
images sitting in `gallery/`. Bound to loopback (127.0.0.1) only.

Run:
    python mock_server.py --gallery ./gallery --port 8000
"""

import argparse
import json
import mimetypes
from pathlib import Path

from flask import Flask, Response, abort, url_for

app = Flask(__name__)

# Populated in main() from the gallery folder.
app.config["GALLERY_DIR"] = Path("gallery")
# Maps (platform, label) -> filename, for profile lookups.
app.config["PROFILES"] = {}


def _load_profiles(gallery_dir: Path) -> dict:
    """Build a {(platform, label): filename} map from manifest.json + files."""
    manifest = {}
    manifest_path = gallery_dir / "manifest.json"
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            manifest = {}

    profiles = {}
    for path in sorted(gallery_dir.iterdir()):
        if not path.is_file() or path.suffix.lower() not in {
            ".jpg",
            ".jpeg",
            ".png",
            ".bmp",
            ".webp",
        }:
            continue
        meta = manifest.get(path.name, {})
        platform = meta.get("platform", "MockNet")
        label = meta.get("label", path.stem)
        profiles[(platform, label)] = path.name
    return profiles


PLATFORM_STYLES = {
    "Facebook": {
        "color": "#1877F2",
        "bg": "#F0F2F5",
        "card_bg": "#FFFFFF",
        "font_family": "Helvetica, Arial, sans-serif",
    },
    "Instagram": {
        "color": "#E4405F",
        "bg": "#FAFAFA",
        "card_bg": "#FFFFFF",
        "font_family": "-apple-system, BlinkMacSystemFont, sans-serif",
    },
    "TikTok": {
        "color": "#000000",
        "bg": "#121212",
        "card_bg": "#1E1E1E",
        "font_family": "Arial, Helvetica, sans-serif",
    },
    "MockNet": {
        "color": "#333333",
        "bg": "#F5F5F5",
        "card_bg": "#FFFFFF",
        "font_family": "Georgia, serif",
    },
    "Fakegram": {
        "color": "#405DE6",
        "bg": "#F8F9FA",
        "card_bg": "#FFFFFF",
        "font_family": "system-ui, sans-serif",
    },
}

BASE_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{label} (@{label}) · {platform}</title>
  <meta property="og:type" content="profile">
  <meta property="og:title" content="{label} on {platform}">
  <meta property="og:image" content="{image_abs}">
  <meta name="twitter:card" content="summary">
  <meta name="twitter:image" content="{image_abs}">
  <script type="application/ld+json">
  {{
    "@context": "https://schema.org",
    "@type": "ProfilePage",
    "mainEntity": {{
      "@type": "Person",
      "name": "{label}",
      "image": {{ "@type": "ImageObject", "contentUrl": "{image_abs}" }}
    }}
  }}
  </script>
  <style>
    * {{ margin: 0; padding: 0; box-sizing: border-box; }}
    body {{
      font-family: {font_family};
      background: {bg};
      color: {text_color};
      min-height: 100vh;
      display: flex;
      justify-content: center;
      padding: 40px 20px;
    }}
    .profile-card {{
      background: {card_bg};
      border-radius: 12px;
      box-shadow: 0 2px 12px rgba(0,0,0,0.08);
      max-width: 600px;
      width: 100%;
      padding: 40px;
      text-align: center;
    }}
    .profile-photo {{
      width: 160px;
      height: 160px;
      border-radius: 50%;
      object-fit: cover;
      border: 4px solid {accent};
      margin-bottom: 16px;
    }}
    .display-name {{
      font-size: 24px;
      font-weight: 700;
      color: {accent};
      margin-bottom: 4px;
    }}
    .handle {{
      font-size: 14px;
      color: {muted};
      margin-bottom: 20px;
    }}
    .platform-badge {{
      display: inline-block;
      background: {accent};
      color: #fff;
      font-size: 12px;
      font-weight: 600;
      padding: 4px 14px;
      border-radius: 20px;
      letter-spacing: 0.5px;
      margin-bottom: 20px;
    }}
    .bio {{
      font-size: 14px;
      color: {muted};
      line-height: 1.6;
      border-top: 1px solid {border_color};
      padding-top: 20px;
    }}
    .meta-row {{
      display: flex;
      justify-content: center;
      gap: 40px;
      margin-bottom: 20px;
      font-size: 14px;
    }}
    .meta-row span {{
      color: {muted};
    }}
    .meta-row strong {{
      display: block;
      color: {text_color};
      font-size: 18px;
    }}
  </style>
</head>
<body>
  <div class="profile-card">
    <img class="profile-photo" src="{image_rel}" alt="{label} avatar" width="160">
    <h1 class="display-name">{label}</h1>
    <p class="handle">@{label}</p>
    <div class="platform-badge">{platform}</div>
    <div class="meta-row">
      <span><strong>1,247</strong> Followers</span>
      <span><strong>842</strong> Following</span>
      <span><strong>96</strong> Posts</span>
    </div>
    <section class="bio">
      <p>Mock profile served locally for a classroom OSINT exercise.<br>
      This page simulates a {platform} profile for educational purposes.</p>
    </section>
  </div>
</body>
</html>
"""


def _style_for(platform: str) -> dict:
    style = PLATFORM_STYLES.get(platform, PLATFORM_STYLES["MockNet"]).copy()
    style["text_color"] = "#FFFFFF" if platform == "TikTok" else "#1C1E21"
    style["muted"] = "#AAAAAA" if platform == "TikTok" else "#65676B"
    style["border_color"] = "#333333" if platform == "TikTok" else "#E4E6EB"
    style["accent"] = style["color"]
    return style


@app.route("/")
def index():
    items = "".join(
        f'<li><a href="{url_for("profile", platform=p, label=l)}">'
        f"{p} / {l}</a></li>"
        for (p, l) in sorted(app.config["PROFILES"])
    )
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>Mock Social Platform</title></head><body>"
        "<h1>Mock Social Platform</h1><p>Fake profiles for a local OSINT demo.</p>"
        f"<ul>{items}</ul></body></html>"
    )


@app.route("/<platform>/<label>")
def profile(platform, label):
    filename = app.config["PROFILES"].get((platform, label))
    if filename is None:
        abort(404)
    image_abs = url_for("media", filename=filename, _external=True)
    image_rel = url_for("media", filename=filename)
    s = _style_for(platform)
    return BASE_TEMPLATE.format(
        platform=platform,
        label=label,
        image_abs=image_abs,
        image_rel=image_rel,
        **s,
    )


@app.route("/api/<platform>/<label>")
def profile_api(platform, label):
    """A JSON endpoint, mimicking a platform's public profile API."""
    filename = app.config["PROFILES"].get((platform, label))
    if filename is None:
        abort(404)
    return {
        "platform": platform,
        "username": label,
        "avatar_url": url_for("media", filename=filename, _external=True),
    }


@app.route("/media/<path:filename>")
def media(filename):
    gallery_dir: Path = app.config["GALLERY_DIR"]
    file_path = (gallery_dir / filename).resolve()
    # Prevent path traversal outside the gallery folder.
    if gallery_dir.resolve() not in file_path.parents or not file_path.is_file():
        abort(404)
    content_type = mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"
    return Response(file_path.read_bytes(), mimetype=content_type)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Mock social platform (loopback only).")
    parser.add_argument("--gallery", default="gallery", help="Folder of profile images.")
    parser.add_argument("--port", type=int, default=8000, help="Port (default 8000).")
    args = parser.parse_args(argv)

    gallery_dir = Path(args.gallery)
    app.config["GALLERY_DIR"] = gallery_dir
    app.config["PROFILES"] = _load_profiles(gallery_dir)

    print(f"Serving {len(app.config['PROFILES'])} mock profile(s) from {gallery_dir}/")
    for platform, label in sorted(app.config["PROFILES"]):
        print(f"  http://127.0.0.1:{args.port}/{platform}/{label}")
    # Loopback host only — never bind to 0.0.0.0.
    app.run(host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
