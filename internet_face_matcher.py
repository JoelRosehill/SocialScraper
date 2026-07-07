"""
Face-match OSINT teaching demo with live-platform scraping support.

Two sources:
  * gallery  (default) — match against a local folder of images.
  * scrape            — scrape the local mock server (loopback-restricted).
  * live              — scrape real Facebook / Instagram / TikTok profiles
                       using platform-specific adapters. Requires --live flag
                       and auth tokens for protected platforms.

Usage (safe — local mock server):
    python internet_face_matcher.py target.jpg --profiles profiles.json
    python internet_face_matcher.py target.jpg --source scrape

Usage (live — real platforms, educational use only):
    python internet_face_matcher.py target.jpg --source live     \\
        --auth-facebook "your_facebook_token"                     \\
        --auth-instagram "your_instagram_sessionid"               \\
        --profiles profiles_live.json
"""

import argparse
import json
import logging
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, UnidentifiedImageError, ImageTk

try:
    import face_recognition
except ImportError:
    import types as _types

    _HINT = (
        "Missing dependency 'face_recognition'. Install with:\n"
        "    pip install face_recognition\n"
    )

    def _missing(*_args, **_kwargs):
        raise RuntimeError(_HINT)

    face_recognition = _types.SimpleNamespace(
        face_encodings=_missing, face_distance=_missing
    )

try:
    import requests as _requests
except ImportError:
    _requests = None


log = logging.getLogger("face_matcher")

DEFAULT_GALLERY = "gallery"
MANIFEST_NAME = "manifest.json"
DEFAULT_THRESHOLD = 0.6

MAX_IMAGE_BYTES = 25 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000

DEFAULT_VISION_MODEL = "llava:13b"
DEFAULT_REPORT_MODEL = "gemma4:12b"

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def load_image_array(path: Path):
    try:
        size = path.stat().st_size
    except OSError as exc:
        log.warning("Cannot stat %s: %s", path.name, exc)
        return None
    if size > MAX_IMAGE_BYTES:
        log.warning("Skipping %s: file too large (%.1f MB)", path.name, size / 1e6)
        return None
    try:
        with Image.open(path) as img:
            width, height = img.size
            if width * height > MAX_IMAGE_PIXELS:
                log.warning("Skipping %s: image too large (%dx%d)", path.name, width, height)
                return None
            return np.array(img.convert("RGB"))
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        log.warning("Could not read image %s: %s", path.name, exc)
        return None


def load_image_array_from_bytes(data: bytes, source: str = "<bytes>"):
    from io import BytesIO
    if len(data) > MAX_IMAGE_BYTES:
        log.warning("Skipping %s: image too large (%.1f MB)", source, len(data) / 1e6)
        return None
    try:
        with Image.open(BytesIO(data)) as img:
            width, height = img.size
            if width * height > MAX_IMAGE_PIXELS:
                log.warning("Skipping %s: image too large (%dx%d)", source, width, height)
                return None
            return np.array(img.convert("RGB"))
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        log.warning("Could not decode image %s: %s", source, exc)
        return None


def get_face_embedding(image_array):
    if image_array is None:
        return None
    try:
        encodings = face_recognition.face_encodings(image_array)
    except Exception as exc:
        log.warning("Face detection failed: %s", exc)
        return None
    if not encodings:
        return None
    return encodings[0]


def load_manifest(gallery_dir: Path) -> dict:
    manifest_path = gallery_dir / MANIFEST_NAME
    if not manifest_path.exists():
        return {}
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        log.warning("Ignoring unreadable %s: %s", manifest_path.name, exc)
        return {}
    if not isinstance(data, dict):
        log.warning("Ignoring %s: expected a JSON object", manifest_path.name)
        return {}
    return data


def iter_gallery_images(gallery_dir: Path):
    for path in sorted(gallery_dir.iterdir()):
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES:
            yield path


def match_gallery(target_embedding, gallery_dir: Path, threshold: float):
    manifest = load_manifest(gallery_dir)
    matches = []
    for path in iter_gallery_images(gallery_dir):
        meta = manifest.get(path.name, {})
        platform = meta.get("platform", "Unknown")
        label = meta.get("label", path.stem)
        log.info("Checking %s (%s / %s)", path.name, platform, label)
        embedding = get_face_embedding(load_image_array(path))
        if embedding is None:
            log.info("   No face found in %s", path.name)
            continue
        distance = float(
            face_recognition.face_distance([embedding], target_embedding)[0]
        )
        if distance < threshold:
            log.info("   MATCH  distance=%.3f", distance)
            matches.append({
                "platform": platform, "label": label, "file": path.name,
                "face_distance": round(distance, 3),
            })
        else:
            log.info("   no match  distance=%.3f", distance)
    return matches


def load_profiles_file(profiles_path: Path) -> list:
    try:
        data = json.loads(profiles_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        log.error("Could not read profiles file %s: %s", profiles_path, exc)
        return []
    if not isinstance(data, list):
        log.error("Profiles file %s must contain a JSON list", profiles_path)
        return []
    return data


def match_profiles(target_embedding, profiles: list, threshold: float,
                   img_dir: Path | None = None):
    import social_scraper
    session = social_scraper._make_session()
    matches = []
    try:
        for i, profile in enumerate(profiles):
            platform = profile.get("platform", "Unknown")
            label = profile.get("label", "?")
            url = profile.get("url")
            if not url:
                log.warning("Skipping profile with no url: %r", profile)
                continue
            log.info("Scraping %s (%s / %s)", url, platform, label)
            try:
                img_bytes = social_scraper.fetch_profile_picture(url, session=session)
            except social_scraper.ScrapeError as exc:
                log.warning("   %s", exc)
                continue
            embedding = get_face_embedding(load_image_array_from_bytes(img_bytes, url))
            if embedding is None:
                log.info("   No face found in scraped image.")
                continue
            distance = float(
                face_recognition.face_distance([embedding], target_embedding)[0]
            )
            if distance < threshold:
                log.info("   MATCH  distance=%.3f", distance)
                entry = {
                    "platform": platform, "label": label, "file": url,
                    "face_distance": round(distance, 3),
                }
                if img_dir:
                    fname = f"match_{i}_{platform}_{label}.jpg"
                    (img_dir / fname).write_bytes(img_bytes)
                    entry["img_file"] = fname
                matches.append(entry)
            else:
                log.info("   no match  distance=%.3f", distance)
    finally:
        session.close()
    return matches


def match_live_profiles(target_embedding, profiles: list, threshold: float,
                        auth_tokens: dict[str, str], headless: bool,
                        img_dir: Path | None = None):
    import social_scraper
    social_scraper.LIVE_MODE = True
    session = social_scraper._make_session()
    matches = []
    try:
        for i, profile in enumerate(profiles):
            platform = profile.get("platform", "Unknown")
            label = profile.get("label", "?")
            username = profile.get("username") or label
            log.info("Live-scraping %s / %s", platform, username)
            try:
                img_bytes = social_scraper.fetch_profile_picture_live(
                    platform=platform,
                    username=username,
                    auth_token=auth_tokens.get(platform.lower()),
                    headless=headless,
                    session=session,
                )
            except social_scraper.ScrapeError as exc:
                log.warning("   %s", exc)
                continue
            embedding = get_face_embedding(load_image_array_from_bytes(img_bytes, username))
            if embedding is None:
                log.info("   No face found in scraped image.")
                continue
            distance = float(
                face_recognition.face_distance([embedding], target_embedding)[0]
            )
            if distance < threshold:
                log.info("   MATCH  distance=%.3f", distance)
                entry = {
                    "platform": platform,
                    "label": label,
                    "file": f"{platform}/{username}",
                    "face_distance": round(distance, 3),
                }
                if img_dir:
                    fname = f"match_{i}_{platform}_{username}.jpg"
                    (img_dir / fname).write_bytes(img_bytes)
                    entry["img_file"] = fname
                matches.append(entry)
            else:
                log.info("   no match  distance=%.3f", distance)
    finally:
        session.close()
    return matches


def _ollama_chat(model: str, prompt: str, ollama_host: str,
                 image_path: str | None = None) -> str:
    url = f"{ollama_host.rstrip('/')}/api/chat"
    msg = {"role": "user", "content": prompt}
    if image_path:
        import base64
        with open(image_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        msg["images"] = [b64]
    try:
        resp = _requests.post(
            url,
            json={"model": model, "messages": [msg], "stream": False},
            timeout=60,
        )
        resp.raise_for_status()
        return resp.json()["message"]["content"]
    except Exception as exc:
        log.warning("Ollama request failed: %s", exc)
        raise


def describe_face(image_path: str, model: str,
                  ollama_host: str = "http://localhost:11434") -> str:
    if _requests is None:
        return "(Ollama not installed; face description omitted.)"
    try:
        return _ollama_chat(
            model,
            "Describe the person in this image in detail "
            "(approximate age, gender presentation, hair, clothing, "
            "notable features).",
            ollama_host,
            image_path=image_path,
        )
    except Exception as exc:
        log.warning("Vision model unavailable: %s", exc)
        return "(Vision model not available; face description omitted.)"


def _matches_table(matches, img_dir: str = "") -> str:
    header = "| Platform | Label | Face distance | Picture |\n"
    header += "| --- | --- | --- | --- |\n"
    rows = ""
    for m in matches:
        img_tag = ""
        if m.get("img_file"):
            img_tag = f"![]({img_dir}/{m['img_file']})"
        rows += (
            f"| {m['platform']} | {m['label']} "
            f"| {m['face_distance']} | {img_tag} |\n"
        )
    return header + rows


def generate_report(target_description: str, matches, model: str,
                    ollama_host: str = "http://localhost:11434",
                    target_img_file: str | None = None,
                    img_dir: str = "report_images") -> str:
    target_img_md = ""
    if target_img_file:
        target_img_md = f"![]({img_dir}/{target_img_file})"

    narrative = "(No matching profiles found.)"
    if matches:
        profiles_text = "\n".join(
            f"- {m['platform']} / {m['label']} "
            f"(distance {m['face_distance']})"
            for m in matches
        )
        prompt = f"""You are an OSINT analyst writing for a classroom exercise.
All data below is mock/instructor-created sample data, not real people.

Target face description:
"{target_description}"

Matching sample profiles found:
{profiles_text}

Write a short educational analysis (2-3 paragraphs) explaining what an
investigator might infer from these matches and how face-distance scores
support or weaken that inference. Keep it factual and measured."""
        narrative = _run_report_model(prompt, model, ollama_host)

    parts = [
        "# OSINT Report (Classroom Exercise)",
        "",
        "> Generated from local mock data. Not a real-world identification.",
        "",
        "## Target",
        "",
        target_description,
        "",
        target_img_md,
        "",
        "## Matches",
        "",
        _matches_table(matches, img_dir) if matches else "_No matches._",
        "## Analysis",
        "",
        narrative,
        "",
    ]
    return "\n".join(parts)


def _run_report_model(prompt: str, model: str,
                      ollama_host: str = "http://localhost:11434") -> str:
    if _requests is None:
        return "(Ollama not installed; narrative omitted.)"
    try:
        return _ollama_chat(model, prompt, ollama_host)
    except Exception as exc:
        log.warning("Report model unavailable: %s", exc)
        return "(Report model not available; narrative omitted.)"


def show_faces_gui(target_path: str, matches: list, img_dir: str | Path):
    try:
        import tkinter as tk
        from tkinter import ttk
    except ImportError:
        log.warning("tkinter not available; cannot show GUI")
        return

    root = tk.Tk()
    root.title("Face Match Results")
    root.configure(bg="#1e1e1e")

    try:
        target_img = Image.open(target_path).resize((200, 200), Image.LANCZOS)
        target_tk = ImageTk.PhotoImage(target_img)
    except Exception:
        target_tk = None

    cols = min(len(matches) + 1, 4)
    rows = (len(matches) + 1 + cols - 1) // cols if matches else 1

    main_frame = ttk.Frame(root, padding=20)
    main_frame.pack()

    tk.Label(main_frame, text="TARGET", font=("Segoe UI", 12, "bold"),
             fg="#cccccc", bg="#1e1e1e").grid(row=0, column=0, pady=(0, 8))
    if target_tk:
        tk.Label(main_frame, image=target_tk, bg="#2a2a2a",
                 relief="solid", bd=1).grid(row=1, column=0, padx=6, pady=4)

    for i, m in enumerate(matches):
        col = i + 1
        plat_label = tk.Label(main_frame, text=f"{m['platform']}\n{m['label']}",
                              font=("Segoe UI", 10, "bold"), fg="#cccccc",
                              bg="#1e1e1e", justify="center")
        plat_label.grid(row=0, column=col, pady=(0, 8))

        if img_dir and m.get("img_file"):
            try:
                img_path = Path(img_dir) / m["img_file"]
                if img_path.exists():
                    img = Image.open(img_path).resize((200, 200), Image.LANCZOS)
                    tk_img = ImageTk.PhotoImage(img)
                    lbl = tk.Label(main_frame, image=tk_img, bg="#2a2a2a",
                                   relief="solid", bd=1)
                    lbl.image = tk_img
                    lbl.grid(row=1, column=col, padx=6, pady=4)
            except Exception:
                pass

        dist_label = tk.Label(main_frame, text=f"distance: {m['face_distance']}",
                              font=("Segoe UI", 9), fg="#888888", bg="#1e1e1e")
        dist_label.grid(row=2, column=col, pady=(4, 0))

    if not matches:
        tk.Label(main_frame, text="No matches found",
                 font=("Segoe UI", 11), fg="#888888", bg="#1e1e1e"
                 ).grid(row=1, column=1, padx=20, pady=20)

    tk.Button(root, text="Close", command=root.destroy,
              bg="#333333", fg="#ffffff", font=("Segoe UI", 10),
              padx=20, pady=4).pack(pady=12)

    root.mainloop()


def run(args) -> int:
    target_path = Path(args.target_image)
    gallery_dir = Path(args.gallery)

    if not target_path.is_file():
        log.error("Target image not found: %s", target_path)
        return 1

    if args.source in ("gallery",) and not gallery_dir.is_dir():
        log.error("Gallery folder not found: %s", gallery_dir)
        return 1
    if args.source in ("scrape", "live") and not Path(args.profiles).is_file():
        log.error("Profiles file not found: %s", args.profiles)
        return 1

    log.info("Target image: %s", target_path)
    target_embedding = get_face_embedding(load_image_array(target_path))
    if target_embedding is None:
        log.error("No face detected in target image.")
        return 1

    img_dir = None
    target_img_file = None
    out_path = Path(args.out)
    if not args.no_report:
        img_dir = out_path.with_suffix("") / "report_images"
        img_dir.mkdir(parents=True, exist_ok=True)
        ext = target_path.suffix or ".jpg"
        target_img_file = f"target{ext}"
        (img_dir / target_img_file).write_bytes(target_path.read_bytes())

    ollama_host = args.ollama_host or os.environ.get("OLLAMA_HOST", "http://localhost:11434")

    description = "(description skipped)"
    if not args.no_report:
        log.info("Describing target face with %s ...", args.vision_model)
        description = describe_face(str(target_path), args.vision_model, ollama_host)
        log.info("Description: %s", description[:150].replace("\n", " "))

    if args.source == "live":
        import social_scraper
        social_scraper.LIVE_MODE = True
        auth_tokens = {}
        if args.auth_facebook:
            auth_tokens["facebook"] = args.auth_facebook
        if args.auth_instagram:
            auth_tokens["instagram"] = args.auth_instagram
        if args.auth_tiktok:
            auth_tokens["tiktok"] = args.auth_tiktok
        log.info("Live-scraping profiles from: %s", args.profiles)
        profiles = load_profiles_file(Path(args.profiles))
        matches = match_live_profiles(
            target_embedding, profiles, args.threshold,
            auth_tokens, headless=not args.no_headless,
            img_dir=img_dir,
        )
    elif args.source == "scrape":
        log.info("Scraping profiles from: %s", args.profiles)
        profiles = load_profiles_file(Path(args.profiles))
        matches = match_profiles(
            target_embedding, profiles, args.threshold, img_dir=img_dir,
        )
    else:
        log.info("Searching local gallery: %s", gallery_dir)
        matches = match_gallery(target_embedding, gallery_dir, args.threshold)

    log.info("Found %d matching profile(s).", len(matches))

    if args.show_faces and matches:
        log.info("Opening face comparison GUI ...")
        show_faces_gui(str(target_path), matches, img_dir)

    if args.no_report:
        return 0

    log.info("Generating report with %s ...", args.report_model)
    report = generate_report(
        description, matches, args.report_model, ollama_host,
        target_img_file=target_img_file,
        img_dir=img_dir.name if img_dir else "",
    )

    out_path.write_text(report, encoding="utf-8")
    log.info("Report saved to %s", out_path)
    print("\n" + report)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Face-match OSINT demo (gallery, mock scrape, or live platforms)."
    )
    parser.add_argument("target_image", help="Path to the target face image.")

    parser.add_argument(
        "--source",
        choices=["gallery", "scrape", "live"],
        default="gallery",
        help="Match source: local gallery, mock server scrape, or live platform scrape. "
        "Default: gallery.",
    )
    parser.add_argument(
        "--profiles",
        default="profiles.json",
        help="JSON list of profiles to scrape (used with --source scrape or live).",
    )
    parser.add_argument(
        "--gallery",
        default=DEFAULT_GALLERY,
        help=f"Folder of gallery images (default: {DEFAULT_GALLERY}).",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=DEFAULT_THRESHOLD,
        help=f"Face-distance match threshold (default: {DEFAULT_THRESHOLD}).",
    )

    parser.add_argument(
        "--auth-facebook",
        default=None,
        help="Facebook auth token or cookie for live scraping.",
    )
    parser.add_argument(
        "--auth-instagram",
        default=None,
        help="Instagram sessionid cookie value for live scraping.",
    )
    parser.add_argument(
        "--auth-tiktok",
        default=None,
        help="TikTok sessionid cookie value for live scraping.",
    )
    parser.add_argument(
        "--no-headless",
        action="store_true",
        help="Disable headless browser (use plain HTTP requests for live mode).",
    )

    parser.add_argument(
        "--ollama-host",
        default=None,
        help="Ollama API host (default: http://localhost:11434).",
    )
    parser.add_argument(
        "--vision-model",
        default=DEFAULT_VISION_MODEL,
        help=f"Ollama vision model (default: {DEFAULT_VISION_MODEL}).",
    )
    parser.add_argument(
        "--report-model",
        default=DEFAULT_REPORT_MODEL,
        help=f"Ollama text model (default: {DEFAULT_REPORT_MODEL}).",
    )
    parser.add_argument(
        "--out", default="report.md", help="Report output path (default: report.md)."
    )
    parser.add_argument(
        "--no-report",
        action="store_true",
        help="Only run matching; skip Ollama description and report.",
    )
    parser.add_argument(
        "--show-faces",
        action="store_true",
        help="Open a GUI window showing target and matched faces side by side.",
    )
    return parser


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    args = build_parser().parse_args(argv)
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
