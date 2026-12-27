from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDockWidget, QMainWindow, QMenu, QSplitter, QTextEdit, QToolBar

from pyside6_base_main_window import LayoutManager, SettingsStorage, SettingsStore


def _make_window(tmp_path: Path, ini_name: str = "layout.ini"):
    win = QMainWindow()
    win.resize(900, 600)
    splitter = QSplitter(Qt.Orientation.Horizontal, win)
    splitter.setObjectName("main_splitter")
    splitter.addWidget(QTextEdit())
    splitter.addWidget(QTextEdit())
    splitter.setSizes([500, 400])
    win.setCentralWidget(splitter)

    dock_a = QDockWidget("Explorer", win)
    dock_a.setObjectName("dock_explorer")
    dock_a.setWidget(QTextEdit())
    win.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock_a)

    dock_b = QDockWidget("Output", win)
    dock_b.setObjectName("dock_output")
    dock_b.setWidget(QTextEdit())
    win.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock_b)

    store = SettingsStore(
        "TestOrg", "LayoutApp", storage=SettingsStorage.INI, ini_path=tmp_path / ini_name
    )
    mgr = LayoutManager(window=win, store=store, layout_version=1)
    mgr.register_splitter(splitter)
    return win, splitter, dock_a, dock_b, store, mgr


def test_layout_preset_crud_reset_and_builtin(qapp, tmp_path: Path) -> None:
    win, _splitter, dock_a, dock_b, _store, mgr = _make_window(tmp_path)
    win.show()
    qapp.processEvents()

    # Register a built-in preset with docks hidden
    dock_a.hide()
    dock_b.hide()
    mgr.register_builtin_layout("Focus")

    # Restore visible state as default
    dock_a.show()
    dock_b.show()
    mgr.capture_default_layout()
    mgr.connect_modification_watchers()

    # Save user preset with Japanese & slash characters
    dock_b.hide()
    assert mgr.save_layout("編集/ミニマル") is True
    assert mgr.active_layout == "編集/ミニマル"
    assert mgr.is_modified is False
    assert "Focus" in mgr.list_layouts()
    assert "編集/ミニマル" in mgr.list_user_layouts()

    # Built-in preset cannot be overwritten or deleted
    assert mgr.save_layout("Focus") is False
    assert mgr.delete_layout("Focus") is False

    # Mutating dock marks active preset as modified
    dock_b.show()
    qapp.processEvents()
    assert mgr.is_modified is True

    # Load built-in preset -> hides both docks & clears modified flag
    assert mgr.load_layout("Focus") is True
    assert mgr.is_modified is False
    assert dock_a.isHidden() is True
    assert dock_b.isHidden() is True

    # Load user preset -> restores dock_a visible, dock_b hidden
    assert mgr.load_layout("編集/ミニマル") is True
    assert dock_a.isHidden() is False
    assert dock_b.isHidden() is True

    # Reset to default -> restores both visible
    assert mgr.reset_to_default() is True
    assert mgr.active_layout == ""
    assert dock_a.isHidden() is False
    assert dock_b.isHidden() is False

    # Delete user preset
    assert mgr.delete_layout("編集/ミニマル") is True
    assert "編集/ミニマル" not in mgr.list_user_layouts()
    win.close()


def test_layout_export_import_and_multi_instance_merge(qapp, tmp_path: Path) -> None:
    win_a, _, _, _, _, mgr_a = _make_window(tmp_path, ini_name="shared_layout.ini")
    win_b, _, _, _, _, mgr_b = _make_window(tmp_path, ini_name="shared_layout.ini")

    assert mgr_a.save_layout("FromA") is True
    assert mgr_b.save_layout("FromB") is True

    # Multi-instance merge preserves both presets
    assert set(mgr_a.list_user_layouts(sync=True)) == {"FromA", "FromB"}

    export_file = tmp_path / "exported_layouts.json"
    exported = mgr_a.export_layouts(export_file)
    assert set(exported) == {"FromA", "FromB"}

    # Import into a fresh store
    win_c, _, _, _, _, mgr_c = _make_window(tmp_path, ini_name="fresh.ini")
    imported = mgr_c.import_layouts(export_file)
    assert set(imported) == {"FromA", "FromB"}
    assert set(mgr_c.list_user_layouts()) == {"FromA", "FromB"}

    win_a.close()
    win_b.close()
    win_c.close()


def test_layout_docks_menu_and_unnamed_dock_warning(qapp, caplog, tmp_path: Path) -> None:
    win, _, _, _, _, mgr = _make_window(tmp_path)
    unnamed = QDockWidget("Unnamed", win)
    win.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, unnamed)

    parent_menu = QMenu()
    docks_menu = mgr.attach_docks_menu(parent_menu)
    texts = [a.text() for a in docks_menu.actions()]
    assert "Explorer" in texts
    assert "Output" in texts
    assert "Unnamed" in texts

    with caplog.at_level(logging.WARNING):
        mgr.capture_snapshot()
    assert any("QDockWidget missing objectName" in rec.message for rec in caplog.records)
    win.close()


def test_layout_version_mismatch_is_skipped(qapp, tmp_path: Path) -> None:
    win, _, _, _, store, mgr_v1 = _make_window(tmp_path)
    mgr_v1.save_layout("OldPreset")

    mgr_v2 = LayoutManager(window=win, store=store, layout_version=2)
    assert mgr_v2.load_layout("OldPreset") is False
    win.close()


def test_ensure_on_screen_recovers_offscreen_window(qapp, tmp_path: Path) -> None:
    win, _, _, _, _, mgr = _make_window(tmp_path)
    win.move(99999, 99999)
    mgr._ensure_on_screen()
    assert win.x() < 50000
    assert win.y() < 50000
    win.close()


def test_layout_update_active_and_rename(qapp, tmp_path: Path) -> None:
    win, _, dock_a, dock_b, _, mgr = _make_window(tmp_path)
    win.show()
    qapp.processEvents()

    mgr.register_builtin_layout("Builtin")
    mgr.capture_default_layout()
    mgr.connect_modification_watchers()

    # Save preset "Work" with dock_b visible, then hide dock_b and update in place
    assert mgr.save_layout("Work") is True
    dock_b.hide()
    qapp.processEvents()
    assert mgr.is_modified is True

    assert mgr.update_active_layout() is True
    assert mgr.is_modified is False

    # Reset -> dock_b visible, reload "Work" -> dock_b hidden (updated snapshot took effect)
    mgr.reset_to_default()
    assert dock_b.isHidden() is False
    assert mgr.load_layout("Work") is True
    assert dock_b.isHidden() is True

    # Rename "Work" -> "Coding" updates active_layout and preserves preset
    assert mgr.rename_layout("Work", "Coding") is True
    assert mgr.active_layout == "Coding"
    assert mgr.list_user_layouts() == ["Coding"]

    # Built-in names cannot be overwritten or renamed
    assert mgr.rename_layout("Coding", "Builtin") is False
    assert mgr.rename_layout("Builtin", "Other") is False
    win.close()


def test_incompatible_layouts_disabled_in_menu_and_purge(qapp, tmp_path: Path) -> None:
    win, _, _, _, store, mgr_v1 = _make_window(tmp_path)
    mgr_v1.save_layout("LegacyV1")

    mgr_v2 = LayoutManager(window=win, store=store, layout_version=2)
    mgr_v2.save_layout("CurrentV2")

    parent_menu = QMenu()
    menu = mgr_v2.attach_to_menu(parent_menu)
    actions = {a.text(): a for a in menu.actions() if not a.isSeparator()}
    legacy_act = next(a for text, a in actions.items() if text.startswith("LegacyV1"))
    assert legacy_act.isEnabled() is False
    assert "(Incompatible)" in legacy_act.text()

    purged = mgr_v2.purge_incompatible_layouts()
    assert purged == ["LegacyV1"]
    assert mgr_v2.list_user_layouts() == ["CurrentV2"]
    win.close()


def test_toolbars_menu_and_maximized_offscreen_guard(qapp, tmp_path: Path) -> None:
    win, _, _, _, _, mgr = _make_window(tmp_path)
    tb = QToolBar("Main Toolbar", win)
    tb.setObjectName("main_toolbar")
    win.addToolBar(tb)

    parent_menu = QMenu()
    tb_menu = mgr.attach_toolbars_menu(parent_menu)
    assert [a.text() for a in tb_menu.actions()] == ["Main Toolbar"]

    # Maximized window should not be moved by _ensure_on_screen
    win.setWindowState(Qt.WindowState.WindowMaximized)
    pos_before = win.pos()
    mgr._ensure_on_screen()
    assert win.pos() == pos_before
    win.close()

