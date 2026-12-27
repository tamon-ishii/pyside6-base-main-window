from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QMenu, QMessageBox

from pyside6_base_main_window import RecentFilesManager, SettingsStorage, SettingsStore


def test_recent_files_add_dedup_limit_and_disambiguation(qapp, tmp_path: Path) -> None:
    store = SettingsStore(
        "TestOrg", "RecentApp", storage=SettingsStorage.INI, ini_path=tmp_path / "recent.ini"
    )
    mgr = RecentFilesManager(store=store, max_items=3)

    dir_a = tmp_path / "projA"
    dir_b = tmp_path / "projB"
    dir_a.mkdir()
    dir_b.mkdir()
    f1 = dir_a / "config.json"
    f2 = dir_b / "config.json"
    f3 = tmp_path / "notes.txt"
    f4 = tmp_path / "extra.txt"
    for f in (f1, f2, f3, f4):
        f.write_text("x", encoding="utf-8")

    mgr.add_file(f1)
    mgr.add_file(f2)
    mgr.add_file(f3)
    # Adding f1 again moves it to top without duplicate
    mgr.add_file(f1)
    assert mgr.get_files() == [str(f1.resolve()), str(f3.resolve()), str(f2.resolve())]

    # Adding f4 evicts oldest (f2) due to max_items=3
    mgr.add_file(f4)
    assert mgr.get_files() == [str(f4.resolve()), str(f1.resolve()), str(f3.resolve())]

    # Re-add f2 so f1 and f2 share basename "config.json" -> disambiguated with parent folder
    mgr.add_file(f2)
    parent_menu = QMenu()
    menu = mgr.attach_to_menu(parent_menu)
    labels = [a.text() for a in menu.actions() if not a.isSeparator()]
    assert labels[0] == "&1. projB/config.json"
    assert labels[1] == "&2. extra.txt"
    assert labels[2] == "&3. projA/config.json"


def test_recent_files_click_time_missing_check_and_custom_title(
    qapp, monkeypatch, tmp_path: Path
) -> None:
    store = SettingsStore(
        "TestOrg", "RecentMissing", storage=SettingsStorage.INI, ini_path=tmp_path / "r.ini"
    )
    mgr = RecentFilesManager(store=store)
    mgr.set_menu_title("Recent Projects")

    f_ok = tmp_path / "ok.txt"
    f_gone = tmp_path / "gone.txt"
    f_ok.write_text("ok", encoding="utf-8")
    f_gone.write_text("gone", encoding="utf-8")

    mgr.add_file(f_ok)
    mgr.add_file(f_gone)
    f_gone.unlink()

    parent_menu = QMenu()
    menu = mgr.attach_to_menu(parent_menu)
    assert menu.title() == "Recent Projects"
    # Missing file stays in menu until clicked (avoids UNC freeze on aboutToShow)
    assert len(mgr.get_files()) == 2

    warnings: list[tuple] = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warnings.append(args))
    requested: list[str] = []
    mgr.file_requested.connect(requested.append)

    # Trigger missing file -> warned and removed
    menu.actions()[0].trigger()
    assert len(warnings) == 1
    assert requested == []
    assert mgr.get_files() == [str(f_ok.resolve())]

    # Trigger existing file -> emitted
    menu.actions()[0].trigger()
    assert requested == [str(f_ok.resolve())]


def test_recent_files_multi_instance_merge(qapp, tmp_path: Path) -> None:
    ini = tmp_path / "shared_recent.ini"
    store_a = SettingsStore("TestOrg", "MultiRecent", storage=SettingsStorage.INI, ini_path=ini)
    store_b = SettingsStore("TestOrg", "MultiRecent", storage=SettingsStorage.INI, ini_path=ini)
    mgr_a = RecentFilesManager(store=store_a, max_items=10)
    mgr_b = RecentFilesManager(store=store_b, max_items=10)

    fa = tmp_path / "a.txt"
    fb = tmp_path / "b.txt"
    fa.write_text("a", encoding="utf-8")
    fb.write_text("b", encoding="utf-8")

    mgr_a.add_file(fa)
    mgr_b.add_file(fb)

    assert mgr_a.get_files(sync=True) == [str(fb.resolve()), str(fa.resolve())]
