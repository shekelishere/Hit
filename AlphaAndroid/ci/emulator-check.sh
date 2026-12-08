#!/usr/bin/env bash
# Installs Alpha on a running emulator with some test files, opens it, and
# records what's on screen (screenshots + visible text) in ci-out/.
set -x
APK="$1"
PKG=app.alpha.storagecleaner
OUT=ci-out
mkdir -p "$OUT"

adb install -r "$APK"
adb shell pm grant $PKG android.permission.READ_MEDIA_IMAGES
adb shell pm grant $PKG android.permission.READ_MEDIA_VIDEO
adb shell appops set $PKG MANAGE_EXTERNAL_STORAGE allow
adb shell appops set $PKG GET_USAGE_STATS allow

# Test files: a photo, an exact copy, a resized copy, an old screenshot, a leftover APK.
convert -size 1200x900 plasma:fractal "$OUT/a.jpg"
convert -size 1080x2340 gradient:navy-skyblue "$OUT/shot.png"
convert "$OUT/a.jpg" -resize 50% "$OUT/c.jpg"
adb shell mkdir -p /sdcard/Pictures/Screenshots /sdcard/Download
adb push "$OUT/a.jpg" /sdcard/Pictures/IMG_0001.jpg
adb push "$OUT/a.jpg" /sdcard/Pictures/IMG_0001_copy.jpg
adb push "$OUT/c.jpg" /sdcard/Pictures/IMG_0001_small.jpg
adb push "$OUT/shot.png" /sdcard/Pictures/Screenshots/Screenshot_20250101.png
adb shell touch -t 202501010000 /sdcard/Pictures/Screenshots/Screenshot_20250101.png
adb push "$APK" /sdcard/Download/some-game-installer.apk
adb shell content call --method scan_volume --uri content://media --arg external_primary
sleep 5

adb logcat -c
adb shell am start -W -n $PKG/.MainActivity
sleep 25

dump() {
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null
  adb pull /sdcard/ui.xml "$OUT/$1.xml" >/dev/null
  echo "=== Visible text: $1 ==="
  grep -o 'text="[^"]*"' "$OUT/$1.xml" | grep -v 'text=""' | sed 's/text=//'
  adb exec-out screencap -p > "$OUT/$1.png"
}

dump home

# Open Duplicate Photos.
B=$(grep -o 'text="Duplicate Photos"[^>]*bounds="\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]"' "$OUT/home.xml" | grep -o '\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]' | head -1)
if [ -n "$B" ]; then
  read X1 Y1 X2 Y2 <<<"$(echo "$B" | tr '[],' '   ')"
  adb shell input tap $(( (X1 + X2) / 2 )) $(( (Y1 + Y2) / 2 ))
  sleep 4
  dump duplicates
  adb shell input keyevent KEYCODE_BACK
  sleep 2
fi

# Scroll down on home for the rest of the cards.
adb shell input swipe 540 1800 540 600 400
sleep 2
dump home-scrolled

echo "=== Crashes ==="
adb logcat -d | grep -E "FATAL EXCEPTION|AndroidRuntime" -A 15 || echo "none"

# Small previews in the log, for reviewers who can't download artifacts.
for f in home duplicates home-scrolled; do
  [ -f "$OUT/$f.png" ] || continue
  convert "$OUT/$f.png" -resize 360x -quality 70 "$OUT/$f-small.jpg"
  echo "=== PREVIEW $f ==="
  base64 -w0 "$OUT/$f-small.jpg"
  echo
done
