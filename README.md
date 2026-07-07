# SocialScraper — OSINT Face-Match Demo

A face-recognition tool that checks if a person's photo matches any profile
pictures across social platforms. Built for a cybersecurity class demonstration.

---

## Quick start

### 1. Install everything

Run these commands one at a time:

```bash
pip3 install requests beautifulsoup4 flask pillow numpy
pip3 install playwright && python3 -m playwright install chromium
pip3 install face_recognition
pip3 install ollama
```

If `face_recognition` fails to install, use conda instead:

```bash
conda install -c conda-forge dlib
pip3 install face_recognition
```

### 2. Run the demo (safe mode — no real internet)

Open **two terminals**.

**Terminal 1 — start the mock server:**

```bash
cd /Users/joelsrozkalns/Documents/Code\ Projects/SocialScraper
python3 mock_server.py
```

You'll see:

```
Serving 5 mock profile(s) from gallery/
  http://127.0.0.1:8000/Facebook/charlie.wilson
  http://127.0.0.1:8000/Instagram/diana.ryder
  http://127.0.0.1:8000/TikTok/eve.storm
  http://127.0.0.1:8000/MockNet/alice.doe
  http://127.0.0.1:8000/Fakegram/bob.smith
```

**Terminal 2 — run the face matcher:**

First put a real face photo (`.jpg` or `.png`) in the project folder, then:

```bash
cd /Users/joelsrozkalns/Documents/Code\ Projects/SocialScraper
python3 internet_face_matcher.py your_photo.jpg --source scrape
```

It will:
1. Scrape each mock profile page (Facebook, Instagram, TikTok, etc.)
2. Download the profile picture
3. Run face recognition to compare against your photo
4. Save a report to `report.md`

### 3. Open the report

```bash
open report.md
```

You'll see which profiles matched, the face distance scores, and an AI-written
analysis paragraph.

**See the matched faces side by side:**
```bash
python3 internet_face_matcher.py your_photo.jpg --source scrape --show-faces
```

A window pops up showing the target face next to each match with distance
scores.

---

## How it works (for your professor)

### Safe mode (`--source scrape`)

| Step | What happens |
|------|-------------|
| 1 | Reads `profiles.json` — lists mock profiles on `127.0.0.1:8000` |
| 2 | Fetches each profile's HTML from the local mock server |
| 3 | Extracts the profile image using **real** techniques: Open Graph tags, Twitter cards, JSON-LD, avatar CSS classes |
| 4 | Downloads the image with size + type checks |
| 5 | Runs `face_recognition` (dlib) to get a 128-number face embedding |
| 6 | Compares against your target photo using cosine distance |
| 7 | Writes a Markdown report with matches + AI analysis |

The **loopback guard** in `social_scraper.py:46-68` blocks any request to a real
website. The scraper can only talk to `127.0.0.1` (your own machine).

### Live mode (`--source live`)

Same pipeline but hits **real** Facebook/Instagram/TikTok. Requires:

```bash
python3 internet_face_matcher.py target.jpg \
    --source live \
    --profiles profiles_live.json \
    --auth-facebook "your_token" \
    --auth-instagram "your_sessionid"
```

The loopback guard is bypassed when you use `--source live`. The platform
scrapers in `platforms/` use:
- Facebook: cookie injection + JS rendering via Playwright
- Instagram: `window._sharedData` JSON parsing
- TikTok: `SIGI_STATE` JSON parsing

You need valid auth tokens from each platform (your professor can explain how).

---

## Files you need to know

| File | Purpose |
|------|---------|
| `social_scraper.py` | The scraping engine — HTTP, HTML parsing, image download |
| `platforms/facebook.py` | Facebook-specific scraper (URL format, auth, data extraction) |
| `platforms/instagram.py` | Instagram-specific scraper |
| `platforms/tiktok.py` | TikTok-specific scraper |
| `mock_server.py` | Local fake social platform for the safe demo |
| `profiles.json` | Profile list for the safe demo (points at localhost) |
| `profiles_live.json` | Profile list for the live demo (points at real URLs) |
| `gallery/manifest.json` | Maps image files to platform usernames |

---

## Run with Ollama (AI report)

Add `--ollama-host` to use a remote Ollama server:

```bash
python3 internet_face_matcher.py target.jpg \
    --source scrape \
    --ollama-host http://84.15.193.24:11434
```

Without Ollama, the report still generates but skips the AI description.

---

## Test it

```bash
python3 test_matcher.py
```

All 8 tests should pass.

---

## Safety reminder

The loopback guard is always ON by default. Switching to `--source live`
bypasses it — this is the deliberate action that makes it real. Only do this
in an authorized exercise with valid credentials.
