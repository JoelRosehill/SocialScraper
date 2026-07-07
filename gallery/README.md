# Gallery folder

Drop your instructor-provided **mock-profile images** here (`.jpg`, `.jpeg`,
`.png`, `.bmp`, `.webp`). Each image represents one "profile" the matcher will
compare the target face against.

This folder is the *only* source of profile images — the matcher never fetches
anything from the internet.

## Optional: `manifest.json`

Add a `manifest.json` here to attach a platform name and label to each file.
Anything not listed falls back to the filename.

```json
{
  "alice.jpg": { "platform": "MockNet", "label": "alice.doe" },
  "bob.png":   { "platform": "Fakegram", "label": "bob.smith" }
}
```

## Run

```bash
python internet_face_matcher.py target.jpg --gallery ./gallery
```
