# Alpha — free up space on your iPhone

Alpha scans your photo library and tells you what you can delete:

| Category | What Alpha does |
| --- | --- |
| **Duplicate Photos** | Finds exact copies (even resized or re-saved ones), keeps the best copy, marks the rest. |
| **Similar Photos** | Finds near-identical shots taken seconds apart, keeps the best one (favorite first, then highest resolution and detail), marks the rest. |
| **Screenshots** | Lists all screenshots and marks the ones older than 30 days. |
| **Large Videos** | Lists videos over 50 MB, biggest first, so you can choose. |

- One tap **"Free up X GB"** deletes everything Alpha recommends, or open a category to pick items yourself.
- Favorites are never recommended for deletion, and the best photo in each set is always kept.
- iOS shows its own "Allow Alpha to delete…?" confirmation before anything is removed.
- **More ways to free space**: step-by-step guides for things iOS doesn't let apps touch (offloading apps, Messages attachments, WhatsApp media, downloads, Safari cache).
- Everything runs on the phone. Nothing is uploaded.

Deleted items go to **Photos › Recently Deleted**. Empty it to get the space back right away; Alpha reminds you after each clean-up.

## Install on your iPhone

### Option A — with a Mac (Xcode)
1. Open `Alpha/Alpha.xcodeproj` in Xcode 16 or newer.
2. Select the **Alpha** target › **Signing & Capabilities**, choose your Apple ID as the Team, and change the Bundle Identifier to something unique (e.g. `com.yourname.alpha`).
3. Plug in your iPhone, pick it as the run destination, and press ▶︎.
4. On the iPhone: Settings › General › VPN & Device Management › trust your developer certificate. Turn on Developer Mode if asked (Settings › Privacy & Security).

### Option B — without a Mac (Windows or Mac)
1. On GitHub, open **Actions › alpha-ios**, pick the latest green run and download **Alpha-unsigned-ipa**.
2. Unzip it to get `Alpha-unsigned.ipa`.
3. Install it with [Sideloadly](https://sideloadly.io) or [AltStore](https://altstore.io) using your Apple ID.

With a free Apple ID, sideloaded apps expire after 7 days and need to be reinstalled (AltStore can refresh them automatically).

## Requirements
iOS 17 or later, iPhone.

## Project layout
```
Alpha/
  Alpha.xcodeproj
  Alpha/
    AlphaApp.swift            app entry point
    Models/                   storage info, categories, results
    Services/PhotoScanner     finds duplicates, similar shots, screenshots, big videos
    Services/ImageHasher      64-bit image fingerprint used to compare photos
    Services/ScanModel        app state: scanning, deleting, storage
    Views/                    home, storage ring, review grid, tips
```
