from __future__ import annotations

from enum import Enum
from typing import Callable

from PySide6.QtCore import QCoreApplication, QObject, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QGuiApplication
from PySide6.QtWidgets import QMenu

from .settings_store import SettingsStore


class ThemeMode(Enum):
    SYSTEM = "system"
    LIGHT = "light"
    DARK = "dark"


ThemeApplier = Callable[[ThemeMode], None]


class ThemeManager(QObject):
    """
    Manages System / Light / Dark color scheme via Qt 6.5+ QStyleHints,
    with an optional custom theme applier hook for Fusion / QPalette / QSS
    (e.g., integrating with pyside6-dark-theme on Windows).
    """

    theme_changed = Signal(ThemeMode)

    def __init__(
        self,
        store: SettingsStore,
        applier: ThemeApplier | None = None,
        use_qt_color_scheme: bool = True,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._store = store
        self._mode: ThemeMode = ThemeMode.SYSTEM
        self._applier: ThemeApplier | None = applier
        self._use_qt_color_scheme: bool = use_qt_color_scheme
        self._menu: QMenu | None = None
        self._custom_title: str | None = None

    @property
    def mode(self) -> ThemeMode:
        return self._mode

    def resolve_color_scheme(self) -> Qt.ColorScheme:
        """Return the effective Qt.ColorScheme (resolving SYSTEM via QStyleHints)."""
        if self._mode == ThemeMode.LIGHT:
            return Qt.ColorScheme.Light
        if self._mode == ThemeMode.DARK:
            return Qt.ColorScheme.Dark
        hints = QGuiApplication.styleHints()
        if hints is not None and hasattr(hints, "colorScheme"):
            return hints.colorScheme()
        return Qt.ColorScheme.Unknown

    def is_dark(self) -> bool:
        """Return True if the effective theme is Dark."""
        return self.resolve_color_scheme() == Qt.ColorScheme.Dark

    def set_theme_applier(
        self,
        applier: ThemeApplier | None,
        *,
        use_qt_color_scheme: bool = True,
        apply_immediately: bool = True,
    ) -> None:
        """
        Register a custom callback invoked whenever the theme changes.

        Useful for applying Fusion style, QSS, or a custom QPalette
        (such as pyside6-dark-theme) in addition to or instead of Qt's setColorScheme.
        """
        self._applier = applier
        self._use_qt_color_scheme = use_qt_color_scheme
        if apply_immediately:
            self._apply_current_mode()

    def _apply_current_mode(self) -> None:
        if self._use_qt_color_scheme:
            hints = QGuiApplication.styleHints()
            if hints is not None and hasattr(hints, "setColorScheme"):
                scheme_map = {
                    ThemeMode.SYSTEM: Qt.ColorScheme.Unknown,
                    ThemeMode.LIGHT: Qt.ColorScheme.Light,
                    ThemeMode.DARK: Qt.ColorScheme.Dark,
                }
                hints.setColorScheme(scheme_map[self._mode])

        if self._applier is not None:
            self._applier(self._mode)

    def load_saved_theme(self) -> ThemeMode:
        self._store.sync()
        raw = self._store.get_str("appearance/theme", ThemeMode.SYSTEM.value)
        try:
            mode = ThemeMode(raw)
        except ValueError:
            mode = ThemeMode.SYSTEM
        return self.set_theme(mode, save=False)

    def set_theme(self, mode: ThemeMode | str, save: bool = True) -> ThemeMode:
        resolved = mode if isinstance(mode, ThemeMode) else ThemeMode(mode)
        self._mode = resolved
        self._apply_current_mode()

        if save:
            self._store.set_str("appearance/theme", resolved.value)
            self._store.sync()

        self.rebuild_menu()
        self.theme_changed.emit(resolved)
        return resolved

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
        title = self._custom_title or QCoreApplication.translate("ThemeManager", "Theme")
        self._menu.setTitle(title)
        self._menu.clear()

        group = QActionGroup(self._menu)
        group.setExclusive(True)

        entries = [
            (ThemeMode.SYSTEM, QCoreApplication.translate("ThemeManager", "System Default")),
            (ThemeMode.LIGHT, QCoreApplication.translate("ThemeManager", "Light")),
            (ThemeMode.DARK, QCoreApplication.translate("ThemeManager", "Dark")),
        ]
        for mode, label in entries:
            act = self._menu.addAction(label)
            act.setCheckable(True)
            act.setChecked(self._mode == mode)
            group.addAction(act)
            act.triggered.connect(lambda _=False, m=mode: self.set_theme(m))
