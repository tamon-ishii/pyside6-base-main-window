from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDockWidget, QSplitter, QTextEdit, QToolBar

from pyside6_base_main_window import BaseMainWindow, SettingsStorage, ThemeMode


class SampleWindow(BaseMainWindow):
    def __init__(self, ini_path: Path, *, allow_close: bool = True, defer_geom: bool = False):
        self.allow_close = allow_close
        self.retranslate_calls = 0
        super().__init__(
            organization="TestOrg",
            application="SampleApp",
            storage=SettingsStorage.INI,
            ini_path=ini_path,
            defer_geometry_restore=defer_geom,
        )
        self.resize(800, 500)

        self.splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.splitter.setObjectName("main_splitter")
        self.splitter.addWidget(QTextEdit())
        self.splitter.addWidget(QTextEdit())
        self.setCentralWidget(self.splitter)
        self.register_splitter(self.splitter)

        self.toolbar = QToolBar(self)
        self.toolbar.setObjectName("main_toolbar")
        self.addToolBar(self.toolbar)

        self.dock = QDockWidget(self)
        self.dock.setObjectName("dock_main")
        self.dock.setWidget(QTextEdit())
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.dock)

        self.file_menu = self.menuBar().addMenu("")
        self.recent_menu = self.attach_recent_files_menu(self.file_menu)

        self.view_menu = self.menuBar().addMenu("")
        self.docks_menu = self.attach_docks_menu(self.view_menu)
        self.toolbars_menu = self.attach_toolbars_menu(self.view_menu)
        self.layouts_menu = self.attach_layout_menu(self.view_menu)

        self.settings_menu = self.menuBar().addMenu("")
        self.lang_menu = self.attach_language_menu(self.settings_menu)
        self.theme_menu = self.attach_theme_menu(self.settings_menu)

        self.finalize_setup()

    def retranslate_ui(self) -> None:
        self.retranslate_calls += 1
        self.setWindowTitle(self.tr("Sample App"))
        self.toolbar.setWindowTitle(self.tr("Main Toolbar"))
        self.dock.setWindowTitle(self.tr("Main Dock"))
        self.file_menu.setTitle(self.tr("&File"))
        self.view_menu.setTitle(self.tr("&View"))
        self.settings_menu.setTitle(self.tr("&Settings"))

    def can_close(self) -> bool:
        return self.allow_close


def test_base_main_window_lifecycle_and_dynamic_i18n(qapp, tmp_path: Path) -> None:
    ini = tmp_path / "sample.ini"
    win = SampleWindow(ini)
    # retranslate_ui was not called prematurely before finalize_setup
    assert win.retranslate_calls >= 1

    # Switch to Japanese dynamically -> built-in menus update via base_window_ja.qm
    win.set_language("ja")
    qapp.processEvents()
    assert win.recent_menu.title() == "最近開いたファイル"
    assert win.layouts_menu.title() == "レイアウト"
    assert win.docks_menu.title() == "ドック"
    assert win.toolbars_menu.title() == "ツールバー"
    assert win.lang_menu.title() == "言語"
    assert win.theme_menu.title() == "テーマ"

    # Switch back to English -> built-in menus revert to English
    win.set_language("en")
    qapp.processEvents()
    assert win.recent_menu.title() == "Recent Files"
    assert win.layouts_menu.title() == "Layouts"
    assert win.docks_menu.title() == "Docks"
    assert win.toolbars_menu.title() == "Toolbars"
    assert win.lang_menu.title() == "Language"
    assert win.theme_menu.title() == "Theme"

    win.close()


def test_base_main_window_can_close_and_state_persistence(qapp, tmp_path: Path) -> None:
    ini = tmp_path / "persist.ini"
    win = SampleWindow(ini, allow_close=False)
    win.show()
    qapp.processEvents()

    # can_close=False prevents closing
    assert win.close() is False
    assert win.isVisible() is True

    # Allow closing, hide dock, change theme & language, close -> saved
    win.allow_close = True
    win.dock.hide()
    win.set_theme(ThemeMode.DARK)
    win.set_language("ja")
    assert win.close() is True

    # Re-open with deferred geometry restore -> state restored
    win2 = SampleWindow(ini, defer_geom=True)
    win2.show()
    qapp.processEvents()
    assert win2.dock.isHidden() is True
    assert win2.theme.mode == ThemeMode.DARK
    assert win2.translator.active_language == "ja"

    win2.set_theme(ThemeMode.SYSTEM)
    win2.set_language("en")
    win2.close()


def test_base_main_window_multi_window_sync_and_theme_applier(qapp, tmp_path: Path) -> None:
    win1 = SampleWindow(tmp_path / "w1.ini")
    win2 = SampleWindow(tmp_path / "w2.ini")

    seen_themes: list[ThemeMode] = []
    win1.set_theme_applier(seen_themes.append)
    win1.set_theme(ThemeMode.DARK)
    assert seen_themes[-1] == ThemeMode.DARK

    win1.set_language("ja")
    qapp.processEvents()
    assert win2.layouts_menu.title() == "レイアウト"
    assert win2.lang_menu.title() == "言語"

    win1.set_language("en")
    win1.set_theme(ThemeMode.SYSTEM)
    win1.close()
    win2.close()
