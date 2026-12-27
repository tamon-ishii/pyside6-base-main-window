from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, Signal
from PySide6.QtGui import QAction, QCloseEvent, QShowEvent
from PySide6.QtWidgets import QMainWindow, QMenu, QSplitter, QWidget

from .layout_manager import LayoutManager
from .recent_files import RecentFilesManager
from .settings_store import SettingsStorage, SettingsStore
from .theme_manager import ThemeApplier, ThemeManager, ThemeMode
from .translation_manager import TranslationManager


class BaseMainWindow(QMainWindow):
    """
    Reusable QMainWindow base class providing:
      - Localization (.qm) with English source default, System Locale auto-selection,
        and multi-window state synchronization
      - Registry / INI / Auto-Portable QSettings persistence with QLockFile locking
      - Window geometry, state, Dock, ToolBar, and QSplitter persistence
      - Named & built-in Dock/Splitter layout presets
        (save/update/rename/load/delete/reset/import/export)
      - Dock & ToolBar visibility menus
      - Recent files menu with customizable wording and multi-instance sync/merge
      - Theme switching (System / Light / Dark) with custom theme applier hook
    """

    recent_file_requested = Signal(str)
    language_changed = Signal(str)
    layouts_changed = Signal()
    layout_applied = Signal(str)
    layout_modified_changed = Signal(bool)
    theme_changed = Signal(ThemeMode)

    LAYOUT_VERSION = 1

    def __init__(
        self,
        organization: str,
        application: str,
        *,
        storage: SettingsStorage = SettingsStorage.NATIVE,
        ini_path: str | Path | None = None,
        portable_dir: str | Path | None = None,
        qm_sources: list[tuple[str, str | Path]] | None = None,
        available_languages: list[tuple[str, str]] | None = None,
        auto_discover_languages: bool = False,
        include_package_translations: bool = True,
        max_recent_files: int = 10,
        defer_geometry_restore: bool = False,
        theme_applier: ThemeApplier | None = None,
        use_qt_color_scheme: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._ui_initialized = False
        self._defer_geometry_restore = defer_geometry_restore
        self._first_show_handled = False

        self.store = SettingsStore(
            organization=organization,
            application=application,
            storage=storage,
            ini_path=ini_path,
            portable_dir=portable_dir,
        )
        self.translator = TranslationManager(
            store=self.store,
            qm_sources=qm_sources,
            available_languages=available_languages,
            auto_discover_languages=auto_discover_languages,
            include_package_translations=include_package_translations,
            parent=self,
        )
        self.recent_files = RecentFilesManager(
            store=self.store,
            max_items=max_recent_files,
            parent=self,
        )
        self.layouts = LayoutManager(
            window=self,
            store=self.store,
            layout_version=self.LAYOUT_VERSION,
            parent=self,
        )
        self.theme = ThemeManager(
            store=self.store,
            applier=theme_applier,
            use_qt_color_scheme=use_qt_color_scheme,
            parent=self,
        )

        # Forward manager signals
        self.recent_files.file_requested.connect(self.recent_file_requested)
        self.translator.language_changed.connect(self._on_language_changed)
        self.layouts.layouts_changed.connect(self.layouts_changed)
        self.layouts.layout_applied.connect(self.layout_applied)
        self.layouts.layout_modified_changed.connect(self.layout_modified_changed)
        self.theme.theme_changed.connect(self.theme_changed)

        # Apply saved language (defaults to system locale) and theme
        self.translator.load_saved_language()
        self.theme.load_saved_theme()

    # --- Lifecycle ---
    def finalize_setup(self) -> None:
        """
        Call once at the end of subclass __init__ after creating all Docks,
        ToolBars, Splitters, and Menus.

        Order:
          1. Mark UI initialized and run initial retranslate_ui()
          2. Capture default layout snapshot and restore previous session state
          3. Attach Dock/ToolBar/Splitter modification watchers
        """
        self._ui_initialized = True
        self._retranslate_all()
        self.layouts.restore_last_state(defer_geometry=self._defer_geometry_restore)
        self.layouts.connect_modification_watchers()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._first_show_handled:
            self._first_show_handled = True
            self.layouts.apply_pending_geometry()

    # --- Localization ---
    def set_language(self, lang: str = "system") -> str:
        return self.translator.set_language(lang)

    def attach_language_menu(
        self,
        parent_menu: QMenu,
        before_action: QAction | None = None,
    ) -> QMenu:
        return self.translator.attach_to_menu(parent_menu, before_action)

    def _retranslate_all(self) -> None:
        if not self._ui_initialized:
            return
        self.retranslate_ui()
        self.translator.rebuild_menu()
        self.theme.rebuild_menu()
        self.recent_files.rebuild_menu()
        self.layouts.rebuild_menu()
        self.layouts.rebuild_docks_menu()
        self.layouts.rebuild_toolbars_menu()

    def _on_language_changed(self, active_lang: str) -> None:
        self._retranslate_all()
        self.language_changed.emit(active_lang)

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_all()

    def retranslate_ui(self) -> None:
        """Override in subclasses to update all UI strings via self.tr(...)."""

    # --- Theme ---
    def set_theme(self, mode: ThemeMode | str) -> ThemeMode:
        return self.theme.set_theme(mode)

    def set_theme_applier(
        self,
        applier: ThemeApplier | None,
        *,
        use_qt_color_scheme: bool = True,
        apply_immediately: bool = True,
    ) -> None:
        self.theme.set_theme_applier(
            applier,
            use_qt_color_scheme=use_qt_color_scheme,
            apply_immediately=apply_immediately,
        )

    def attach_theme_menu(
        self,
        parent_menu: QMenu,
        before_action: QAction | None = None,
    ) -> QMenu:
        return self.theme.attach_to_menu(parent_menu, before_action)

    # --- Layout, Docks & Toolbars ---
    def register_splitter(self, splitter: QSplitter, key: str | None = None) -> None:
        self.layouts.register_splitter(splitter, key)

    def register_builtin_layout(self, name: str, snapshot: dict | None = None) -> None:
        self.layouts.register_builtin_layout(name, snapshot)

    def update_active_layout(self) -> bool:
        return self.layouts.update_active_layout()

    def rename_layout(self, old_name: str, new_name: str) -> bool:
        return self.layouts.rename_layout(old_name, new_name)

    def attach_layout_menu(
        self,
        parent_menu: QMenu,
        before_action: QAction | None = None,
    ) -> QMenu:
        return self.layouts.attach_to_menu(parent_menu, before_action)

    def attach_docks_menu(
        self,
        parent_menu: QMenu,
        before_action: QAction | None = None,
    ) -> QMenu:
        return self.layouts.attach_docks_menu(parent_menu, before_action)

    def attach_toolbars_menu(
        self,
        parent_menu: QMenu,
        before_action: QAction | None = None,
    ) -> QMenu:
        return self.layouts.attach_toolbars_menu(parent_menu, before_action)

    # --- Recent Files ---
    def attach_recent_files_menu(
        self,
        parent_menu: QMenu,
        before_action: QAction | None = None,
    ) -> QMenu:
        return self.recent_files.attach_to_menu(parent_menu, before_action)

    def add_recent_file(self, file_path: str | Path) -> list[str]:
        return self.recent_files.add_file(file_path)

    # --- Status bar helper ---
    def show_status_message(self, message: str, timeout_ms: int = 3000) -> None:
        self.statusBar().showMessage(message, timeout_ms)

    # --- Close hook ---
    def can_close(self) -> bool:
        """Override in subclasses to intercept closing (e.g. unsaved changes prompt)."""
        return True

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self.can_close():
            event.ignore()
            return
        self.layouts.save_last_state()
        self.store.sync()
        super().closeEvent(event)
