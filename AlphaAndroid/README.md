# Alpha for Android — free up space on your phone

Alpha scans your phone and tells you what you can delete:

| Category | What Alpha does |
| --- | --- |
| **Duplicate Photos** | Finds exact copies (even resized or re-saved ones), keeps the best copy, marks the rest. |
| **Similar Photos** | Finds near-identical shots taken seconds apart, keeps the best one, marks the rest. |
| **Screenshots** | Lists screenshots and marks the ones older than 30 days. |
| **Large Videos** | Lists videos over 50 MB, biggest first, so you can choose. |
| **Installer Files (APK)** | Finds leftover app installers. All marked: apps keep working without them. *(needs All files access)* |
| **Big Downloads** | Files over 20 MB in Download; marks ones older than 3 months. *(needs All files access)* |
| **Apps you don't use** | Apps not opened in 30+ days, with how much space each takes, and one-tap uninstall. *(needs Usage access)* |
| **Clear app caches** | Clears every app's temporary files at once using Android's own cache cleaner. *(needs All files access)* |

- **"Free up X GB"** deletes everything Alpha recommends, or open a category to choose yourself.
- Favorites are never recommended, and the best photo in each set is always kept.
- Android (or Alpha, if it has All files access) asks you to confirm before anything is deleted.
- **More ways to free space**: step-by-step guides for Telegram, WhatsApp, Google Photos, streaming apps, Chrome and more.
- Everything runs on the phone. Nothing is uploaded. The app has no internet permission.

Deletes are permanent (Android's delete doesn't use a Recently Deleted folder), so check before you confirm.

## Install (straight from the phone)
1. On your Android phone, open the repository's **Releases** page and tap **Alpha for Android (latest build)**.
2. Tap **Alpha.apk** to download it, then open the downloaded file.
3. The first time, Android asks you to allow installing apps from your browser: tap **Settings**, turn on **Allow from this source**, go back and tap **Install**.
4. Open Alpha and tap **Scan my phone**.

Play Protect may warn that the app is unknown because it isn't from the Play Store. Tap **More details › Install anyway**.

Requires Android 11 or newer.

## Build it yourself
```
cd AlphaAndroid
./gradlew assembleRelease
```
The APK is at `app/build/outputs/apk/release/app-release.apk`. Builds are signed with
`app/alpha-sideload.keystore`, a key that is public in this repo, so each build installs
over the last one. Use your own key before publishing to the Play Store.

## Project layout
```
AlphaAndroid/app/src/main/java/app/alpha/storagecleaner/
  MainActivity.kt      navigation, permissions, system dialogs
  AlphaViewModel.kt    app state: scanning, deleting, apps
  MediaScanner.kt      duplicates, similar shots, screenshots, videos, APKs, downloads
  ImageHasher.kt       64-bit image fingerprint used to compare photos
  AppScanner.kt        unused apps and their sizes
  Storage.kt           storage info and formatting
  ui/                  home, review, apps and tips screens
```
