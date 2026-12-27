from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QLocale
from PySide6.QtWidgets import QMenu

from pyside6_base_main_window import (
    SettingsStorage,
    SettingsStore,
    TranslationManager,
    resolve_resource_path,
)


def test_translation_switching_and_qm_loading(qapp, tmp_path: Path) -> None:
    store = SettingsStore(
        "TestOrg", "I18nApp", storage=SettingsStorage.INI, ini_path=tmp_path / "i18n.ini"
    )
    tm = TranslationManager(store=store)

    # Switch to Japanese -> built-in base_window_ja.qm translates package strings
    assert tm.set_language("ja") == "ja"
    assert tm.language_setting == "ja"
    assert QLocale().name().startswith("ja")
    assert QCoreApplication.translate("RecentFilesManager", "Recent Files") == "最近開いたファイル"
    assert QCoreApplication.translate("LayoutManager", "Layouts") == "レイアウト"
    assert QCoreApplication.translate("ThemeManager", "Theme") == "テーマ"

    # Switch back to English -> source strings used directly
    assert tm.set_language("en") == "en"
    assert QLocale().name().startswith("en")
    assert QCoreApplication.translate("RecentFilesManager", "Recent Files") == "Recent Files"
    assert QCoreApplication.translate("LayoutManager", "Layouts") == "Layouts"


def test_language_fallback_to_english_when_qm_missing(qapp, tmp_path: Path) -> None:
    store = SettingsStore(
        "TestOrg", "I18nFallback", storage=SettingsStorage.INI, ini_path=tmp_path / "fb.ini"
    )
    tm = TranslationManager(store=store)
    assert tm.set_language("zz_NONEXISTENT") == "en"
    assert tm.active_language == "en"


def test_language_menu_and_auto_discovery(qapp, tmp_path: Path) -> None:
    store = SettingsStore(
        "TestOrg", "I18nMenu", storage=SettingsStorage.INI, ini_path=tmp_path / "menu.ini"
    )
    tm = TranslationManager(store=store, auto_discover_languages=True)
    codes = [code for code, _ in tm.available_languages]
    assert "en" in codes
    assert "ja" in codes

    parent_menu = QMenu()
    lang_menu = tm.attach_to_menu(parent_menu)
    tm.set_language("ja")
    assert lang_menu.title() == "言語"
    action_texts = [a.text() for a in lang_menu.actions() if not a.isSeparator()]
    assert action_texts[0] == "システム設定"
    assert "English" in action_texts
    assert "日本語" in action_texts

    tm.set_language("en")
    assert lang_menu.title() == "Language"


def test_resolve_resource_path_pyinstaller(monkeypatch, tmp_path: Path) -> None:
    bundled_dir = tmp_path / "translations"
    bundled_dir.mkdir()
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert resolve_resource_path("translations") == bundled_dir
