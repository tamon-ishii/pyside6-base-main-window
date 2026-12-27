from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QDockWidget,
    QFileDialog,
    QSplitter,
    QTextEdit,
    QToolBar,
)

from pyside6_base_main_window import BaseMainWindow, SettingsStorage


class DemoEditorWindow(BaseMainWindow):
    """Example application demonstrating BaseMainWindow features."""

    def __init__(self) -> None:
        translations_dir = Path(__file__).resolve().parent / "translations"
        super().__init__(
            organization="ExampleOrg",
            application="DemoEditor",
            storage=SettingsStorage.AUTO_PORTABLE,
            qm_sources=[("demo_editor", translations_dir)],
            available_languages=[
                ("en", "English"),
                ("ja", "日本語"),
            ],
            max_recent_files=10,
            defer_geometry_restore=True,
        )
        self.resize(1100, 720)

        # Central splitter
        self.main_splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.main_splitter.setObjectName("main_splitter")
        self.editor_left = QTextEdit(self)
        self.editor_right = QTextEdit(self)
        self.main_splitter.addWidget(self.editor_left)
        self.main_splitter.addWidget(self.editor_right)
        self.main_splitter.setSizes([600, 400])
        self.setCentralWidget(self.main_splitter)
        self.register_splitter(self.main_splitter)

        # Toolbar (objectName required for saveState/restoreState)
        self.main_toolbar = QToolBar(self)
        self.main_toolbar.setObjectName("main_toolbar")
        self.addToolBar(self.main_toolbar)

        # Docks (objectName required for saveState/restoreState)
        self.dock_explorer = QDockWidget(self)
        self.dock_explorer.setObjectName("dock_explorer")
        self.dock_explorer.setWidget(QTextEdit(self))
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.dock_explorer)

        self.dock_inspector = QDockWidget(self)
        self.dock_inspector.setObjectName("dock_inspector")
        self.dock_inspector.setWidget(QTextEdit(self))
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock_inspector)

        self.dock_output = QDockWidget(self)
        self.dock_output.setObjectName("dock_output")
        self.dock_output.setWidget(QTextEdit(self))
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.dock_output)

        # Register a built-in read-only preset ("Focus" hides side docks)
        self.dock_explorer.hide()
        self.dock_inspector.hide()
        self.dock_output.hide()
        self.register_builtin_layout("Focus")

        # Restore default dock visibility before finalize_setup captures default snapshot
        self.dock_explorer.show()
        self.dock_inspector.show()
        self.dock_output.show()

        # Menus (titles populated in retranslate_ui())
        self.file_menu = self.menuBar().addMenu("")
        self.open_action = self.file_menu.addAction("")
        self.open_action.triggered.connect(self._prompt_open_file)
        self.main_toolbar.addAction(self.open_action)

        self.attach_recent_files_menu(self.file_menu)
        self.recent_file_requested.connect(self.open_file)

        self.file_menu.addSeparator()
        self.exit_action = self.file_menu.addAction("")
        self.exit_action.triggered.connect(self.close)

        self.view_menu = self.menuBar().addMenu("")
        self.attach_docks_menu(self.view_menu)
        self.attach_toolbars_menu(self.view_menu)
        self.attach_layout_menu(self.view_menu)

        self.settings_menu = self.menuBar().addMenu("")
        self.attach_language_menu(self.settings_menu)
        self.attach_theme_menu(self.settings_menu)

        self.layout_applied.connect(self._on_layout_applied)

        # Finalize: runs initial retranslate_ui(), captures default layout, restores last state
        self.finalize_setup()

    def retranslate_ui(self) -> None:
        self.setWindowTitle(self.tr("Demo Editor"))
        self.main_toolbar.setWindowTitle(self.tr("Main Toolbar"))
        self.dock_explorer.setWindowTitle(self.tr("Explorer"))
        self.dock_inspector.setWindowTitle(self.tr("Inspector"))
        self.dock_output.setWindowTitle(self.tr("Output"))

        self.file_menu.setTitle(self.tr("&File"))
        self.open_action.setText(self.tr("&Open..."))
        self.exit_action.setText(self.tr("E&xit"))

        self.view_menu.setTitle(self.tr("&View"))
        self.settings_menu.setTitle(self.tr("&Settings"))

        # Example of customizing Recent Files menu title while keeping .qm translation
        self.recent_files.set_menu_title(self.tr("Recent Documents"))

    def _prompt_open_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, self.tr("Open File"))
        if path:
            self.open_file(path)

    def open_file(self, path: str) -> None:
        p = Path(path)
        try:
            self.editor_left.setPlainText(p.read_text(encoding="utf-8", errors="replace"))
        except OSError as exc:
            self.show_status_message(self.tr("Failed to open file: {error}").format(error=exc))
            return
        self.add_recent_file(p)
        self.show_status_message(self.tr("Opened: {name}").format(name=p.name))

    def _on_layout_applied(self, name: str) -> None:
        if name:
            self.show_status_message(self.tr("Applied layout: {name}").format(name=name))
        else:
            self.show_status_message(self.tr("Reset layout to default"))


def main() -> int:
    app = QApplication(sys.argv)
    window = DemoEditorWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
