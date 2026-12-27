from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QMenu

from pyside6_base_main_window import SettingsStorage, SettingsStore, ThemeManager, ThemeMode


def test_theme_manager_persistence_and_menu(qapp, tmp_path: Path) -> None:
    ini = tmp_path / "theme.ini"
    store = SettingsStore("TestOrg", "ThemeApp", storage=SettingsStorage.INI, ini_path=ini)
    mgr = ThemeManager(store=store)

    parent = QMenu()
    menu = mgr.attach_to_menu(parent)
    assert mgr.mode == ThemeMode.SYSTEM
    assert len(menu.actions()) == 3

    changed: list[ThemeMode] = []
    mgr.theme_changed.connect(changed.append)

    assert mgr.set_theme(ThemeMode.DARK) == ThemeMode.DARK
    assert changed == [ThemeMode.DARK]

    # Reload in new instance
    store2 = SettingsStore("TestOrg", "ThemeApp", storage=SettingsStorage.INI, ini_path=ini)
    mgr2 = ThemeManager(store=store2)
    assert mgr2.load_saved_theme() == ThemeMode.DARK

    # Reset back to system so other tests aren't affected
    mgr2.set_theme(ThemeMode.SYSTEM)


def test_theme_custom_applier_hook(qapp, tmp_path: Path) -> None:
    ini = tmp_path / "theme_hook.ini"
    store = SettingsStore("TestOrg", "ThemeHookApp", storage=SettingsStorage.INI, ini_path=ini)
    applied: list[ThemeMode] = []

    mgr = ThemeManager(store=store)
    mgr.set_theme_applier(applied.append, apply_immediately=True)
    assert applied == [ThemeMode.SYSTEM]

    mgr.set_theme(ThemeMode.DARK)
    assert applied == [ThemeMode.SYSTEM, ThemeMode.DARK]
    assert mgr.is_dark() is True

    mgr.set_theme(ThemeMode.LIGHT)
    assert applied == [ThemeMode.SYSTEM, ThemeMode.DARK, ThemeMode.LIGHT]
    assert mgr.is_dark() is False

    mgr.set_theme(ThemeMode.SYSTEM)

