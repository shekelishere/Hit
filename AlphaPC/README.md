# Alpha for PC — free up space on Windows

Alpha scans your PC and tells you what you can delete:

| Category | What Alpha does |
| --- | --- |
| **Temporary & Cache Files** | Windows temp files, old Windows Update downloads, crash dumps, and caches from Chrome, Edge, Brave, Firefox, Opera, Discord, Spotify, Steam, VS Code and graphics drivers. All marked; deleted permanently (they rebuild themselves). |
| **Recycle Bin** | Shows how much it holds and empties it. |
| **Old Installers** | Setup files (`.exe`, `.msi`, `.iso`…) in Downloads; ones older than a week are marked. |
| **Duplicate Files** | Identical files anywhere in your Desktop, Documents, Downloads, Pictures, Music and Videos. Keeps the original (outside Downloads) and marks the copies. |
| **Big Downloads** | Files over 50 MB in Downloads; ones untouched for 3 months are marked. |
| **Large Files** | Everything over 500 MB, biggest first, for you to decide. |
| **Installed programs** | Programs sorted by size, with Uninstall. |
| **More ways to free space** | Storage Sense, old Windows updates (Windows.old), hibernation file, System Restore, games, OneDrive, with buttons that open the right Windows page. |

- **"Free up X GB"** deletes everything recommended, or open a category to pick yourself.
- Your own files go to the **Recycle Bin**, so you can get them back. Alpha then offers to empty it.
- Alpha never reads OneDrive files that are only in the cloud (that would download them), and skips hidden and system folders.
- Everything runs on your PC. Nothing is uploaded.

## Install
1. Open the repository's **Releases** page and pick **Alpha for PC (latest build)**.
2. Download **Alpha.exe** and double-click it. No installation needed.
3. If Windows shows *"Windows protected your PC"*, click **More info**, then **Run anyway**. This appears because the app isn't code-signed.

Works on Windows 10 and 11. It also runs on macOS and Linux from source (with fewer clean-up locations).

## Run from source
```
cd AlphaPC
pip install -r requirements.txt
python -m alpha
```
Tests: `pip install pytest && python -m pytest tests`

## Project layout
```
AlphaPC/
  alpha/scanner.py   finds junk, installers, duplicates, downloads, large files; deletes them
  alpha/system.py    Windows specifics: drives, user folders, Recycle Bin, installed programs
  alpha/app.py       the window (Qt / PySide6)
  alpha_main.py      entry point for the packaged Alpha.exe
  tests/             scanner tests
```
