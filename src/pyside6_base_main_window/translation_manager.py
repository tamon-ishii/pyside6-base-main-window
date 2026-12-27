from __future__ import annotations

import logging
import sys
import weakref
from pathlib import Path

from PySide6.QtCore import (
    QCoreApplication,
    QLibraryInfo,
    QLocale,
    QObject,
    QTranslator,
    Signal,
)
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import QApplication, QMenu

from .settings_store import SettingsStore

logger = logging.getLogger(__name__)

PACKAGE_TRANSLATIONS_DIR = Path(__file__).resolve().parent / "translations"
PACKAGE_QM_PREFIX = "base_window"


def resolve_resource_path(path: str | Path) -> Path:
    """
    Resolve a resource path safely in both normal execution and PyInstaller bundles.

    - Absolute paths are returned as-is.
    - When frozen with PyInstaller (sys._MEIPASS), relative paths are checked under _MEIPASS first.
    """
    p = Path(path)
    if p.is_absolute():
        return p
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bundled = Path(meipass) / p
        if bundled.exists():
            return bundled
    return p.resolve()


class TranslationManager(QObject):
    """
    Manages Qt .qm localization files and runtime language switching.

    - Source strings are assumed to be English ("en").
    - Default language setting is "system", following QLocale.system() with fallback to English.
    - Loads Qt base translations (qtbase_*.qm), package translations (base_window_*.qm),
      and user-provided qm_sources in priority order.
    - Synchronizes language state and menu checkmarks across multiple windows in the same process.
    """

    language_changed = Signal(str)  # Active resolved language code (e.g., "ja", "en")
    _installed_translators: list[QTranslator] = []
    _instances: weakref.WeakSet[TranslationManager] = weakref.WeakSet()

    def __init__(
        self,
        store: SettingsStore,
        qm_sources: list[tuple[str, str | Path]] | None = None,
        available_languages: list[tuple[str, str]] | None = None,
        auto_discover_languages: bool = False,
        include_package_translations: bool = True,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._store = store
        self._user_qm_sources: list[tuple[str, Path]] = [
            (prefix, resolve_resource_path(directory))
            for prefix, directory in (qm_sources or [])
        ]
        self._include_package_translations = include_package_translations
        self._translators: list[QTranslator] = []
        self._current_setting: str = "system"
        self._active_lang: str = "en"
        self._menu: QMenu | None = None
        self._custom_title: str | None = None

        if available_languages is not None:
            self._available_languages = list(available_languages)
        elif auto_discover_languages:
            self._available_languages = self.discover_languages()
        else:
            self._available_languages = [
                ("en", "English"),
                ("ja", "日本語"),
            ]

        TranslationManager._instances.add(self)

    def _all_qm_sources(self) -> list[tuple[str, Path]]:
        sources: list[tuple[str, Path]] = []
        if self._include_package_translations and PACKAGE_TRANSLATIONS_DIR.exists():
            sources.append((PACKAGE_QM_PREFIX, PACKAGE_TRANSLATIONS_DIR))
        sources.extend(self._user_qm_sources)
        return sources

    def discover_languages(self) -> list[tuple[str, str]]:
        """Scan configured .qm directories and return [(lang_code, native_name), ...]."""
        found: dict[str, str] = {"en": "English"}
        for prefix, directory in self._all_qm_sources():
            if not directory.is_dir():
                continue
            for qm_file in sorted(directory.glob(f"{prefix}_*.qm")):
                code = qm_file.stem[len(prefix) + 1 :]
                if not code or code in found:
                    continue
                locale = QLocale(code)
                native_name = locale.nativeLanguageName() or code
                found[code] = native_name
        return list(found.items())

    @property
    def available_languages(self) -> list[tuple[str, str]]:
        return list(self._available_languages)

    @property
    def language_setting(self) -> str:
        """Persisted language preference ('system', 'en', 'ja', ...)."""
        return self._current_setting

    @property
    def active_language(self) -> str:
        """Currently active resolved language code (e.g. 'ja', 'en')."""
        return self._active_lang

    def load_saved_language(self) -> str:
        """Load the persisted language preference (defaulting to 'system')."""
        self._store.sync()
        saved = self._store.get_str("i18n/language", "system")
        return self.set_language(saved, save=False)

    def _load_qt_base_translator(self, locale: QLocale) -> QTranslator | None:
        candidate_dirs: list[Path] = []
        qt_dir = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        if qt_dir:
            candidate_dirs.append(Path(qt_dir))
        # Fallback for PyInstaller bundles that place qtbase_*.qm alongside user .qm files
        for _, directory in self._all_qm_sources():
            if directory not in candidate_dirs:
                candidate_dirs.append(directory)

        for directory in candidate_dirs:
            if not directory.is_dir():
                continue
            tr = QTranslator()
            if tr.load(locale, "qtbase", "_", str(directory)):
                return tr
        return None

    def _sync_from_peer(self, lang_setting: str, active_lang: str) -> None:
        """Sync state and menu checkmarks when another window changes the app language."""
        self._current_setting = lang_setting
        self._active_lang = active_lang
        self.rebuild_menu()
        self.language_changed.emit(active_lang)

    def set_language(self, lang: str = "system", save: bool = True) -> str:
        """
        Apply a language at runtime across the entire QApplication.

        Args:
            lang: "system" to follow OS locale, or a language/locale code like "ja", "en", "zh_CN".
            save: Persist the preference into SettingsStore.
        """
        app = QApplication.instance()
        if app is None:
            return "en"

        for tr in TranslationManager._installed_translators:
            app.removeTranslator(tr)
        TranslationManager._installed_translators.clear()
        self._translators.clear()

        self._current_setting = lang
        locale = QLocale.system() if lang == "system" else QLocale(lang)
        lang_code = locale.name().split("_")[0]

        loaded_any = False
        if lang_code != "en":
            # Install lowest priority first -> highest priority last (Qt searches in LIFO order)
            qt_tr = self._load_qt_base_translator(locale)
            if qt_tr is not None:
                app.installTranslator(qt_tr)
                self._translators.append(qt_tr)
                TranslationManager._installed_translators.append(qt_tr)
                loaded_any = True

            for prefix, directory in self._all_qm_sources():
                if not directory.is_dir():
                    continue
                tr = QTranslator()
                if tr.load(locale, prefix, "_", str(directory)):
                    app.installTranslator(tr)
                    self._translators.append(tr)
                    TranslationManager._installed_translators.append(tr)
                    loaded_any = True

        if lang_code == "en" or not loaded_any:
            self._active_lang = "en"
            QLocale.setDefault(QLocale(QLocale.Language.English))
        else:
            self._active_lang = lang_code
            QLocale.setDefault(locale)

        if save:
            self._store.set_str("i18n/language", lang)
            self._store.sync()

        self.rebuild_menu()
        self.language_changed.emit(self._active_lang)

        # Synchronize other open windows in this process
        for peer in list(TranslationManager._instances):
            if peer is self:
                continue
            try:
                peer._sync_from_peer(self._current_setting, self._active_lang)
            except RuntimeError:
                # Underlying Qt C++ object already deleted
                pass

        return self._active_lang

    def set_menu_title(self, title: str | None) -> None:
        self._custom_title = title
        self.rebuild_menu()

    def attach_to_menu(
        self,
        parent_menu: QMenu,
        before_action: QAction | None = None,
    ) -> QMenu:
        menu = QMenu("", parent_menu)
        if before_action is not None:
            parent_menu.insertMenu(before_action, menu)
        else:
            parent_menu.addMenu(menu)
        self._menu = menu
        self.rebuild_menu()
        return menu

    def rebuild_menu(self) -> None:
        if self._menu is None:
            return
        title = self._custom_title or QCoreApplication.translate(
            "TranslationManager", "Language"
        )
        self._menu.setTitle(title)
        self._menu.clear()

        group = QActionGroup(self._menu)
        group.setExclusive(True)

        sys_label = QCoreApplication.translate("TranslationManager", "System Default")
        sys_act = self._menu.addAction(sys_label)
        sys_act.setCheckable(True)
        sys_act.setChecked(self._current_setting == "system")
        group.addAction(sys_act)
        sys_act.triggered.connect(lambda _=False: self.set_language("system"))

        self._menu.addSeparator()

        # Always show native names (endonyms) so users can recover from switching to an unknown language
        for code, native_name in self._available_languages:
            act = self._menu.addAction(native_name)
            act.setCheckable(True)
            act.setChecked(self._current_setting == code)
            group.addAction(act)
            act.triggered.connect(lambda _=False, c=code: self.set_language(c))
