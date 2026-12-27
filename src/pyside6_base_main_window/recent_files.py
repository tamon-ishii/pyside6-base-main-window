from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QObject, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QMessageBox

from .settings_store import SettingsStore


@dataclass
class RecentFilesTexts:
    menu_title: str
    clear_action: str
    empty_label: str
    missing_title: str
    missing_message: str


class RecentFilesManager(QObject):
    """
    Manages recent file history with customizable wording, .qm localization,
    duplicate filename disambiguation, click-time existence checks, and
    multi-instance sync/merge persistence.
    """

    file_requested = Signal(str)
    files_changed = Signal(list)

    def __init__(
        self,
        store: SettingsStore,
        max_items: int = 10,
        settings_key: str = "recent_files/items",
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._store = store
        self._max_items = max(1, max_items)
        self._settings_key = settings_key
        self._menu: QMenu | None = None
        self._custom_title: str | None = None
        self._custom_texts: RecentFilesTexts | None = None

    @staticmethod
    def _default_texts() -> RecentFilesTexts:
        return RecentFilesTexts(
            menu_title=QCoreApplication.translate("RecentFilesManager", "Recent Files"),
            clear_action=QCoreApplication.translate("RecentFilesManager", "Clear Recent Files"),
            empty_label=QCoreApplication.translate("RecentFilesManager", "(Empty)"),
            missing_title=QCoreApplication.translate("RecentFilesManager", "File Not Found"),
            missing_message=QCoreApplication.translate(
                "RecentFilesManager",
                "The file no longer exists and was removed from history:\n{path}",
            ),
        )

    def _resolve_texts(self) -> RecentFilesTexts:
        texts = self._custom_texts if self._custom_texts is not None else self._default_texts()
        if self._custom_title is not None:
            texts = RecentFilesTexts(
                menu_title=self._custom_title,
                clear_action=texts.clear_action,
                empty_label=texts.empty_label,
                missing_title=texts.missing_title,
                missing_message=texts.missing_message,
            )
        return texts

    def set_menu_title(self, title: str | None) -> None:
        """Customize the submenu title (call inside retranslate_ui() for .qm sync)."""
        self._custom_title = title
        self.rebuild_menu()

    def set_texts(self, texts: RecentFilesTexts | None) -> None:
        """Customize all recent-files strings (pass None to restore .qm defaults)."""
        self._custom_texts = texts
        self.rebuild_menu()

    def get_files(self, *, sync: bool = True) -> list[str]:
        if sync:
            self._store.sync()
        items = self._store.get_json(self._settings_key, [])
        if not isinstance(items, list):
            return []
        return [str(p) for p in items if isinstance(p, str)]

    def add_file(self, file_path: str | Path) -> list[str]:
        """Add or promote a file to the top of history, merging with other instances."""
        path_str = str(Path(file_path).resolve())

        def _merge(current: list) -> list[str]:
            clean = [str(p) for p in current if isinstance(p, str) and str(p) != path_str]
            clean.insert(0, path_str)
            return clean[: self._max_items]

        updated = self._store.update_json(self._settings_key, [], _merge)
        self.rebuild_menu()
        self.files_changed.emit(list(updated))
        return list(updated)

    def remove_file(self, file_path: str | Path) -> list[str]:
        """Remove a file from history, merging with other instances."""
        target = str(file_path)
        target_resolved = str(Path(file_path).resolve())

        def _remove(current: list) -> list[str]:
            return [
                str(p)
                for p in current
                if isinstance(p, str) and str(p) not in (target, target_resolved)
            ]

        updated = self._store.update_json(self._settings_key, [], _remove)
        self.rebuild_menu()
        self.files_changed.emit(list(updated))
        return list(updated)

    def clear(self) -> None:
        self._store.set_json(self._settings_key, [])
        self._store.sync()
        self.rebuild_menu()
        self.files_changed.emit([])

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
        self._menu.aboutToShow.connect(self.rebuild_menu)
        self.rebuild_menu()
        return menu

    def rebuild_menu(self) -> None:
        if self._menu is None:
            return
        texts = self._resolve_texts()
        self._menu.setTitle(texts.menu_title)
        self._menu.clear()

        files = self.get_files(sync=True)
        if not files:
            empty_act = self._menu.addAction(texts.empty_label)
            empty_act.setEnabled(False)
            return

        # Disambiguate duplicate basenames by prefixing parent folder name
        names = [Path(p).name for p in files]
        for idx, file_path in enumerate(files, start=1):
            p = Path(file_path)
            if names.count(p.name) > 1 and p.parent.name:
                label = f"{p.parent.name}/{p.name}"
            else:
                label = p.name
            prefix = f"&{idx}. " if idx <= 9 else f"{idx}. "
            act = self._menu.addAction(f"{prefix}{label}")
            act.setToolTip(file_path)
            act.setStatusTip(file_path)
            act.triggered.connect(lambda _=False, fp=file_path: self._on_item_triggered(fp))

        self._menu.addSeparator()
        clear_act = self._menu.addAction(texts.clear_action)
        clear_act.triggered.connect(self.clear)

    def _on_item_triggered(self, file_path: str) -> None:
        # Check existence on click (not on aboutToShow) to avoid UNC/network drive UI freezes
        if not Path(file_path).exists():
            texts = self._resolve_texts()
            self.remove_file(file_path)
            parent_widget = self._menu.window() if self._menu else None
            QMessageBox.warning(
                parent_widget,
                texts.missing_title,
                texts.missing_message.format(path=file_path),
            )
            return
        self.file_requested.emit(file_path)
