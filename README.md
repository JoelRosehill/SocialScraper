```
  ╔═══════════════════════════════════════════════════════╗
  ║                                                       ║
  ║     ███████╗ ██████╗  ██████╗██╗ █████╗ ██╗         ║
  ║     ██╔════╝██╔═══██╗██╔════╝██║██╔══██╗██║         ║
  ║     ███████╗██║   ██║██║     ██║███████║██║         ║
  ║     ╚════██║██║   ██║██║     ██║██╔══██║██║         ║
  ║     ███████║╚██████╔╝╚██████╗██║██║  ██║███████╗    ║
  ║     ╚══════╝ ╚═════╝  ╚═════╝╚═╝╚═╝  ╚═╝╚══════╝    ║
  ║                                                       ║
  ║     ███████╗ ██████╗██████╗  █████╗ ██████╗          ║
  ║     ██╔════╝██╔════╝██╔══██╗██╔══██╗██╔══██╗         ║
  ║     ███████╗██║     ██████╔╝███████║██████╔╝         ║
  ║     ╚════██║██║     ██╔══██╗██╔══██║██╔═══╝          ║
  ║     ███████║╚██████╗██║  ██║██║  ██║██║              ║
  ║     ╚══════╝ ╚═════╝╚═╝  ╚═╝╚═╝  ╚═╝╚═╝              ║
  ║                                                       ║
  ║  OSINT Face Match Teaching Demo                       ║
  ║  Find who a face belongs to across social platforms   ║
  ║                                                       ║
  ╚═══════════════════════════════════════════════════════╝
```

[![Python](https://img.shields.io/badge/python-3.13-blue?logo=python)](https://python.org)
[![Face Recognition](https://img.shields.io/badge/face_recognition-dlib-green)](https://github.com/ageitgey/face_recognition)
[![Ollama](https://img.shields.io/badge/ollama-llava%20%7C%20gemma4-purple?logo=ollama)](https://ollama.ai)
[![Playwright](https://img.shields.io/badge/playwright-headless-red?logo=playwright)](https://playwright.dev)
[![License](https://img.shields.io/badge/license-Educational-lightgrey)](LICENSE)

---

## 🎯 What it does

Take a photo of someone → it scrapes social platform profiles → finds matching
faces → generates a full OSINT report with AI analysis.

```
                   ┌──────────────┐
                   │  Your photo  │
                   └──────┬───────┘
                          ▼
              ┌─────────────────────┐
              │  Face recognition   │
              │   (128-d embedding) │
              └──────────┬──────────┘
                         ▼
     ┌───────────────────────────────────┐
     │  Scrape profiles from platforms   │
     │  ┌──────┐ ┌─────────┐ ┌────────┐ │
     │  │Facebook││Instagram││ TikTok │ │
     │  └──────┘ └─────────┘ └────────┘ │
     └───────────────────────────────────┘
                         ▼
              ┌─────────────────────┐
              │  Compare embeddings │
              │  via cosine distance │
              └──────────┬──────────┘
                         ▼
              ┌─────────────────────┐
              │   AI-written report │
              │  + side-by-side GUI │
              └─────────────────────┘
```

---

## 🚀 Quick demo

### 1. Start the mock server

```bash
python3 mock_server.py
```

```
Serving 5 mock profile(s) from gallery/
  http://127.0.0.1:8000/Facebook/charlie.wilson
  http://127.0.0.1:8000/Instagram/diana.ryder
  http://127.0.0.1:8000/TikTok/eve.storm
  http://127.0.0.1:8000/MockNet/alice.doe
  http://127.0.0.1:8000/Fakegram/bob.smith
```

### 2. Run the face matcher

```bash
python3 internet_face_matcher.py target.jpg --source scrape
```

```
Target image: target.jpg
Scraping http://127.0.0.1:8000/Facebook/charlie.wilson ...
   found image URL: http://127.0.0.1:8000/media/charlie.jpg
   MATCH  distance=0.297
Scraping http://127.0.0.1:8000/Instagram/diana.ryder ...
   found image URL: http://127.0.0.1:8000/media/diana.jpg
   No face found in scraped image.
Scraping http://127.0.0.1:8000/TikTok/eve.storm ...
   found image URL: http://127.0.0.1:8000/media/eve.jpg
   No face found in scraped image.
Found 1 matching profile(s).
Generating report with gemma4:12b ...
Report saved to report.md
```

### 3. View side-by-side faces

```bash
python3 internet_face_matcher.py target.jpg --source scrape --show-faces
```

Pops up a GUI window:

```
┌──────────────────────────────────────────────┐
│  TARGET           Facebook                    │
│  ┌──────┐         ┌──────┐                    │
│  │  🧑  │         │  🧑  │                    │
│  └──────┘         └──────┘                    │
│                   distance: 0.297              │
└──────────────────────────────────────────────┘
```

### 4. Open the report

```bash
open report.md
```

The report includes embedded images, a face description from llava, and an
analysis written by Gemma 4.

---

## 📄 Example report output

```
# OSINT Report (Classroom Exercise)

## Target

A woman with gray hair, glasses, wearing a green jacket ...

![](report_images/target.png)

## Matches

| Platform | Label | Face distance | Picture |
| -------- | ----- | ------------- | ------- |
| MockNet  | alice.doe | 0.297 | ![](report_images/match_0_MockNet_alice.doe.jpg) |

## Analysis

**OSINT Analysis Exercise: Preliminary Facial Recognition Review**

Based on the provided target description and the resulting match from the
MockNet database, an investigator can infer that "alice.doe" is a high-priority
lead for further verification. The visual characteristics described—specifically
the age demographic, gray hair, and eyewear—align with the profile results.
However, in an OSINT context, it is critical to distinguish between *visual
similarity* and *identity confirmation*...
```

---

## 🧪 How it works

### Pipeline

| Step | Component | What happens |
|------|-----------|-------------|
| 1 | `load_image_array()` | Loads your photo as RGB numpy array |
| 2 | `get_face_embedding()` | `face_recognition`/dlib generates 128-d embedding |
| 3 | `fetch_profile_picture()` | HTTP GET to profile URL (loopback-restricted by default) |
| 4 | `extract_image_url()` | Parses HTML for OG → Twitter → JSON-LD → avatar class |
| 5 | `download_image()` | Streams image, checks Content-Type, caps at 15 MB |
| 6 | `face_distance()` | Cosine distance between target and candidate embeddings |
| 7 | `describe_face()` | **llava** vision model describes the target face |
| 8 | `generate_report()` | **Gemma 4** writes an OSINT analyst narrative |

### Platforms supported

| Platform | Adapter | Method |
|----------|---------|--------|
| Facebook | `platforms/facebook.py` | Cookie auth + JS rendering via Playwright |
| Instagram | `platforms/instagram.py` | `window._sharedData` + `__NEXT_DATA__` JSON |
| TikTok | `platforms/tiktok.py` | `SIGI_STATE` + `__NEXT_DATA__` JSON |
| MockNet | `mock_server.py` | Local HTML with OG tags + JSON-LD |
| Fakegram | `mock_server.py` | Local HTML with OG tags + JSON-LD |

### Safety

```
ensure_loopback() ─── blocks real URLs by default
         │
         ▼
  --source live  ─── deliberately bypasses the guard
                    requires auth tokens for real platforms
```

---

## 🛠️ Setup

```bash
# Core
pip3 install requests beautifulsoup4 flask pillow numpy

# Face recognition (uses dlib)
pip3 install face_recognition

# Headless browser for Instagram/TikTok
pip3 install playwright && python3 -m playwright install chromium

# AI report (optional)
pip3 install ollama
ollama pull llava:7b-v1.5-q4_K_M
ollama pull gemma4:12b
```

---

## 📁 File structure

```
SocialScraper/
├── social_scraper.py          # Scraping engine (HTTP + HTML parsing)
├── internet_face_matcher.py   # Main entry point (CLI)
├── mock_server.py             # Local mock social platform
├── platforms/
│   ├── base.py                # Base scraper class
│   ├── facebook.py            # Facebook adapter
│   ├── instagram.py           # Instagram adapter
│   └── tiktok.py              # TikTok adapter
├── gallery/                   # Profile images + manifest
├── profiles.json              # Mock profile URLs
├── profiles_live.json         # Real platform URLs
└── test_matcher.py            # 8 offline tests
```

---

## 🧪 Tests

```bash
python3 test_matcher.py
```

```
PASS test_generate_report_no_matches_needs_no_ollama
PASS test_iter_gallery_images_skips_non_images
PASS test_load_image_array_reads_and_rejects
PASS test_load_manifest_ok_and_missing
PASS test_match_gallery_with_stubbed_faces
PASS test_scraper_extract_image_url_jsonld_and_avatar_fallback
PASS test_scraper_extract_image_url_prefers_og
PASS test_scraper_loopback_guard

8 passed
```

---

## ⚠️ Legal

This tool is a **classroom exercise**. The loopback guard (`ensure_loopback()`)
blocks all real external traffic by default. Live mode (`--source live`)
requires deliberate opt-in and valid auth tokens — using it against real
platforms without authorization may violate Terms of Service and laws such as
the **US CFAA** or **EU GDPR**.

---

*Built for educational purposes. Not a real-world deanonymization tool.*
