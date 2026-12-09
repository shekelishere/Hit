import os
import time

import pytest

from alpha import scanner
from alpha.scanner import JunkLocation, Scanner, delete_items, recommended_total, without

MB = 1024 * 1024
DAY = 24 * 3600


def write(path, data=b"", size=None, age_days=0):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
        if size is not None:
            f.truncate(size)  # sparse: big size, no disk use
    if age_days:
        t = time.time() - age_days * DAY
        os.utime(path, (t, t))
    return path


@pytest.fixture(autouse=True)
def small_limits(monkeypatch):
    # Windows doesn't create sparse files, so keep the test files small.
    monkeypatch.setattr(scanner, "LARGE_FILE_SIZE", 8 * MB)
    monkeypatch.setattr(scanner, "OLD_DOWNLOAD_SIZE", 5 * MB)


@pytest.fixture
def home(tmp_path):
    docs, downloads, pics = tmp_path / "Documents", tmp_path / "Downloads", tmp_path / "Pictures"
    photo = os.urandom(2 * MB)
    write(docs / "holiday.jpg", photo, age_days=200)
    write(downloads / "holiday (1).jpg", photo, age_days=10)
    write(pics / "nested" / "holiday copy.jpg", photo, age_days=5)
    os.link(docs / "holiday.jpg", pics / "hardlink.jpg")  # same file, not a copy

    same_size_different = os.urandom(2 * MB)
    write(docs / "other.bin", same_size_different)

    write(downloads / "setup_game.exe", os.urandom(1000), age_days=30)
    write(downloads / "new_setup.msi", os.urandom(1000), age_days=1)
    write(downloads / "movie.mkv", os.urandom(100), size=6 * MB, age_days=120)
    write(downloads / "fresh.zip", os.urandom(100), size=6 * MB, age_days=2)
    write(docs / "backup.vhd", size=9 * MB, age_days=3)
    write(docs / ".hidden" / "ignored.bin", size=9 * MB)
    write(docs / "node_modules" / "ignored.bin", size=9 * MB)

    cache = tmp_path / "cache"
    write(cache / "a" / "old.tmp", os.urandom(5000), age_days=3)
    write(cache / "new.tmp", os.urandom(7000))
    return tmp_path


def run_scan(home, min_age=DAY):
    return {c.key: c for c in Scanner(
        folders=[home / "Documents", home / "Downloads", home / "Pictures"],
        downloads=home / "Downloads",
        junk=[JunkLocation("Test cache", [str(home / "cache")], min_age=min_age)],
        include_recycle_bin=False,
    ).scan()}


def names(category, recommended=None):
    return sorted(i.name for i in category.items if recommended is None or i.recommended == recommended)


def test_duplicates_keep_the_original_outside_downloads(home):
    dupes = run_scan(home)["duplicates"]
    assert names(dupes) == ["holiday (1).jpg", "holiday copy.jpg", "holiday.jpg"]
    kept = [i for i in dupes.items if i.keep]
    assert [i.name for i in kept] == ["holiday.jpg"]
    assert names(dupes, recommended=True) == ["holiday (1).jpg", "holiday copy.jpg"]
    assert all(i.recycle for i in dupes.items)


def test_installers_older_than_a_week_are_recommended(home):
    installers = run_scan(home)["installers"]
    assert names(installers) == ["new_setup.msi", "setup_game.exe"]
    assert names(installers, recommended=True) == ["setup_game.exe"]


def test_big_downloads_older_than_three_months_are_recommended(home):
    downloads = run_scan(home)["downloads"]
    assert names(downloads) == ["fresh.zip", "movie.mkv"]
    assert names(downloads, recommended=True) == ["movie.mkv"]


def test_large_files_skip_hidden_and_dev_folders_and_are_not_recommended(home):
    large = run_scan(home)["large"]
    assert names(large) == ["backup.vhd"]
    assert names(large, recommended=True) == []


def test_junk_counts_only_old_enough_files(home):
    junk = run_scan(home)["junk"]
    assert [(i.name, i.size) for i in junk.items] == [("Test cache", 5000)]
    assert junk.items[0].recommended and not junk.items[0].recycle


def test_recommended_total_counts_each_file_once(home):
    categories = list(run_scan(home).values())
    size, count = recommended_total(categories)
    assert count == 2 + 1 + 1 + 1  # two duplicate copies, one installer, one download, cache
    assert size == 2 * 2 * MB + 1000 + 6 * MB + 5000


def test_deleting_cleans_junk_and_recycles_user_files(home, monkeypatch):
    recycled = []
    monkeypatch.setattr(scanner, "send2trash", lambda p: (recycled.append(p), os.remove(p)))
    found = run_scan(home)
    items = found["junk"].recommended + found["installers"].recommended
    result = delete_items(items)

    assert not result.failed
    assert result.freed == 5000                      # cache: deleted for good
    assert result.recycled == 1000                   # installer: Recycle Bin
    assert recycled == [str(home / "Downloads" / "setup_game.exe")]
    assert not (home / "cache" / "a" / "old.tmp").exists()
    assert not (home / "cache" / "a").exists()       # emptied folder removed
    assert (home / "cache" / "new.tmp").exists()     # too new, kept
    assert (home / "cache").exists()                 # the cache folder itself stays

    after = {c.key: c for c in without(list(found.values()), result.deleted)}
    assert names(after["installers"]) == ["new_setup.msi"]
    assert after["junk"].items == []


def test_deleting_a_file_that_changed_since_the_scan_is_refused(home, monkeypatch):
    monkeypatch.setattr(scanner, "send2trash", os.remove)
    found = run_scan(home)
    item = found["installers"].recommended[0]
    with open(item.path, "ab") as f:
        f.write(b"changed")
    result = delete_items([item])
    assert result.deleted == [] and len(result.failed) == 1
    assert os.path.exists(item.path)


def test_deleting_a_duplicate_removes_the_set_when_one_copy_is_left(home, monkeypatch):
    monkeypatch.setattr(scanner, "send2trash", os.remove)
    found = run_scan(home)
    result = delete_items(found["duplicates"].recommended)
    after = {c.key: c for c in without(list(found.values()), result.deleted)}
    assert after["duplicates"].items == []
    assert (home / "Documents" / "holiday.jpg").exists()


def test_split_uninstall_commands():
    from alpha.system import split_command
    assert split_command('"C:\\Program Files\\App\\unins000.exe" /SILENT') == ("C:\\Program Files\\App\\unins000.exe", "/SILENT")
    assert split_command("MsiExec.exe /X{1234}") == ("MsiExec.exe", "/X{1234}")
    assert split_command("C:\\Program Files\\Thing\\uninstall.exe") == ("C:\\Program Files\\Thing\\uninstall.exe", "")
