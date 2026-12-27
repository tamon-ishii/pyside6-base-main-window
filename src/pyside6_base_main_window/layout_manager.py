from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QByteArray, QCoreApplication, QObject, Signal
from PySide6.QtGui import QAction, QActionGroup, QGuiApplication
from PySide6.QtWidgets import (
    QDockWidget,
    QFileDialog,
    QInputDialog,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSplitter,
    QToolBar,
)

from .settings_store import SettingsStore

logger = logging.getLogger(__name__)

LAYOUT_EXPORT_FORMAT = "pyside6-base-main-window-layouts"


@dataclass
class LayoutMenuTexts:
    menu_title: str
    docks_menu_title: str
    save_action: str
    delete_action: str
    reset_action: str
    export_action: str
    import_action: str
    empty_label: str
    modified_suffix: str
    builtin_suffix: str
    save_dialog_title: str
    save_dialog_label: str
    overwrite_title: str
    overwrite_message: str
    builtin_protected_title: str
    builtin_protected_message: str
    delete_dialog_title: str
    delete_dialog_label: str
    delete_confirm_message: str
    export_dialog_title: str
    import_dialog_title: str
    json_filter: str
    import_done_title: str
    import_done_message: str
    import_error_title: str
    import_error_message: str


class LayoutManager(QObject):
    """
    Manages window geometry, Dock/ToolBar state, QSplitter sizes,
    named layout presets (save/select/delete/reset/import/export),
    built-in read-only presets, modified-state detection,
    multi-monitor off-screen recovery, and Dock visibility menus.
    """

    layouts_changed = Signal()
    layout_applied = Signal(str)  # Applied layout name ("" on reset to default)
    layout_modified_changed = Signal(bool)

    def __init__(
        self,
        window: QMainWindow,
        store: SettingsStore,
        layout_version: int = 1,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent or window)
        self._window = window
        self._store = store
        self._version = layout_version
        self._splitters: dict[str, QSplitter] = {}
        self._builtin_presets: dict[str, dict] = {}
        self._default_snapshot: dict | None = None
        self._active_layout: str = ""
        self._is_modified: bool = False
        self._applying: bool = False
        self._pending_geometry: QByteArray | None = None
        self._watched_ids: set[int] = set()

        self._menu: QMenu | None = None
        self._docks_menu: QMenu | None = None
        self._custom_title: str | None = None
        self._custom_docks_title: str | None = None
        self._custom_texts: LayoutMenuTexts | None = None

    @staticmethod
    def _default_texts() -> LayoutMenuTexts:
        return LayoutMenuTexts(
            menu_title=QCoreApplication.translate("LayoutManager", "Layouts"),
            docks_menu_title=QCoreApplication.translate("LayoutManager", "Docks"),
            save_action=QCoreApplication.translate("LayoutManager", "Save Current Layout..."),
            delete_action=QCoreApplication.translate("LayoutManager", "Delete Layout..."),
            reset_action=QCoreApplication.translate("LayoutManager", "Reset to Default"),
            export_action=QCoreApplication.translate("LayoutManager", "Export Layouts..."),
            import_action=QCoreApplication.translate("LayoutManager", "Import Layouts..."),
            empty_label=QCoreApplication.translate("LayoutManager", "(No Saved Layouts)"),
            modified_suffix=QCoreApplication.translate("LayoutManager", " (Modified)"),
            builtin_suffix=QCoreApplication.translate("LayoutManager", " [Built-in]"),
            save_dialog_title=QCoreApplication.translate("LayoutManager", "Save Layout"),
            save_dialog_label=QCoreApplication.translate("LayoutManager", "Layout name:"),
            overwrite_title=QCoreApplication.translate("LayoutManager", "Overwrite Layout"),
            overwrite_message=QCoreApplication.translate(
                "LayoutManager", "Layout '{name}' already exists. Overwrite?"
            ),
            builtin_protected_title=QCoreApplication.translate("LayoutManager", "Built-in Layout"),
            builtin_protected_message=QCoreApplication.translate(
                "LayoutManager",
                "Layout '{name}' is a built-in layout and cannot be overwritten.",
            ),
            delete_dialog_title=QCoreApplication.translate("LayoutManager", "Delete Layout"),
            delete_dialog_label=QCoreApplication.translate(
                "LayoutManager", "Select layout to delete:"
            ),
            delete_confirm_message=QCoreApplication.translate(
                "LayoutManager", "Delete layout '{name}'?"
            ),
            export_dialog_title=QCoreApplication.translate("LayoutManager", "Export Layouts"),
            import_dialog_title=QCoreApplication.translate("LayoutManager", "Import Layouts"),
            json_filter=QCoreApplication.translate("LayoutManager", "JSON Files (*.json)"),
            import_done_title=QCoreApplication.translate("LayoutManager", "Import Layouts"),
            import_done_message=QCoreApplication.translate(
                "LayoutManager", "Imported {count} layout(s)."
            ),
            import_error_title=QCoreApplication.translate("LayoutManager", "Import Error"),
            import_error_message=QCoreApplication.translate(
                "LayoutManager", "Failed to import layouts:\n{error}"
            ),
        )

    def _resolve_texts(self) -> LayoutMenuTexts:
        texts = self._custom_texts if self._custom_texts is not None else self._default_texts()
        if self._custom_title is not None or self._custom_docks_title is not None:
            texts = LayoutMenuTexts(
                menu_title=self._custom_title or texts.menu_title,
                docks_menu_title=self._custom_docks_title or texts.docks_menu_title,
                save_action=texts.save_action,
                delete_action=texts.delete_action,
                reset_action=texts.reset_action,
                export_action=texts.export_action,
                import_action=texts.import_action,
                empty_label=texts.empty_label,
                modified_suffix=texts.modified_suffix,
                builtin_suffix=texts.builtin_suffix,
                save_dialog_title=texts.save_dialog_title,
                save_dialog_label=texts.save_dialog_label,
                overwrite_title=texts.overwrite_title,
                overwrite_message=texts.overwrite_message,
                builtin_protected_title=texts.builtin_protected_title,
                builtin_protected_message=texts.builtin_protected_message,
                delete_dialog_title=texts.delete_dialog_title,
                delete_dialog_label=texts.delete_dialog_label,
                delete_confirm_message=texts.delete_confirm_message,
                export_dialog_title=texts.export_dialog_title,
                import_dialog_title=texts.import_dialog_title,
                json_filter=texts.json_filter,
                import_done_title=texts.import_done_title,
                import_done_message=texts.import_done_message,
                import_error_title=texts.import_error_title,
                import_error_message=texts.import_error_message,
            )
        return texts

    def set_menu_title(self, title: str | None) -> None:
        self._custom_title = title
        self.rebuild_menu()

    def set_docks_menu_title(self, title: str | None) -> None:
        self._custom_docks_title = title
        self.rebuild_docks_menu()

    def set_texts(self, texts: LayoutMenuTexts | None) -> None:
        self._custom_texts = texts
        self.rebuild_menu()
        self.rebuild_docks_menu()

    # --- Splitter registration & widget diagnostics ---
    def register_splitter(self, splitter: QSplitter, key: str | None = None) -> None:
        name = key or splitter.objectName()
        if not name:
            raise ValueError("QSplitter requires either objectName or explicit key.")
        self._splitters[name] = splitter
        self._watch_splitter(splitter)

    def _collect_splitters(self) -> dict[str, QSplitter]:
        result = dict(self._splitters)
        for sp in self._window.findChildren(QSplitter):
            if sp.objectName() and sp.objectName() not in result:
                result[sp.objectName()] = sp
        return result

    def _warn_unnamed_widgets(self) -> None:
        for dock in self._window.findChildren(QDockWidget):
            if not dock.objectName():
                logger.warning("QDockWidget missing objectName: %s", dock.windowTitle())
        for tb in self._window.findChildren(QToolBar):
            if not tb.objectName():
                logger.warning("QToolBar missing objectName: %s", tb.windowTitle())

    # --- Modified (dirty) state tracking ---
    @property
    def is_modified(self) -> bool:
        return self._is_modified

    def _set_modified(self, value: bool) -> None:
        if self._is_modified == value:
            return
        self._is_modified = value
        self.rebuild_menu()
        self.layout_modified_changed.emit(value)

    def _on_layout_mutated(self, *_args) -> None:
        if self._applying:
            return
        if self._active_layout:
            self._set_modified(True)

    def _watch_splitter(self, splitter: QSplitter) -> None:
        obj_id = id(splitter)
        if obj_id in self._watched_ids:
            return
        self._watched_ids.add(obj_id)
        splitter.splitterMoved.connect(self._on_layout_mutated)

    def connect_modification_watchers(self) -> None:
        """Connect signals on Docks, ToolBars, and Splitters to detect user layout changes."""
        for dock in self._window.findChildren(QDockWidget):
            obj_id = id(dock)
            if obj_id not in self._watched_ids:
                self._watched_ids.add(obj_id)
                dock.dockLocationChanged.connect(self._on_layout_mutated)
                dock.topLevelChanged.connect(self._on_layout_mutated)
                dock.visibilityChanged.connect(self._on_layout_mutated)
        for tb in self._window.findChildren(QToolBar):
            obj_id = id(tb)
            if obj_id not in self._watched_ids:
                self._watched_ids.add(obj_id)
                tb.topLevelChanged.connect(self._on_layout_mutated)
                tb.visibilityChanged.connect(self._on_layout_mutated)
        for sp in self._collect_splitters().values():
            self._watch_splitter(sp)

    # --- Snapshots ---
    def capture_snapshot(self) -> dict:
        self._warn_unnamed_widgets()
        state_b64 = bytes(self._window.saveState(self._version).toBase64()).decode("ascii")
        splitters_b64 = {
            name: bytes(sp.saveState().toBase64()).decode("ascii")
            for name, sp in self._collect_splitters().items()
        }
        return {
            "version": self._version,
            "state": state_b64,
            "splitters": splitters_b64,
        }

    def _apply_snapshot(self, snapshot: dict) -> bool:
        if snapshot.get("version") != self._version:
            logger.warning(
                "Layout version mismatch: saved=%s, current=%s",
                snapshot.get("version"),
                self._version,
            )
            return False

        self._applying = True
        try:
            state_b64 = snapshot.get("state", "")
            if state_b64:
                self._window.restoreState(
                    QByteArray.fromBase64(state_b64.encode("ascii")),
                    self._version,
                )

            saved_splitters = snapshot.get("splitters", {})
            if isinstance(saved_splitters, dict):
                for name, sp in self._collect_splitters().items():
                    b64 = saved_splitters.get(name)
                    if isinstance(b64, str) and b64:
                        sp.restoreState(QByteArray.fromBase64(b64.encode("ascii")))
            return True
        finally:
            self._applying = False

    # --- Built-in read-only presets ---
    def register_builtin_layout(self, name: str, snapshot: dict | None = None) -> None:
        """
        Register a read-only built-in layout preset.
        If snapshot is omitted, captures the window's current layout.
        """
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Built-in layout name must not be empty.")
        self._builtin_presets[clean_name] = (
            dict(snapshot) if snapshot is not None else self.capture_snapshot()
        )
        self.rebuild_menu()
        self.layouts_changed.emit()

    def list_builtin_layouts(self) -> list[str]:
        return list(self._builtin_presets.keys())

    # --- Default state & last-session persistence ---
    def capture_default_layout(self) -> None:
        self._default_snapshot = self.capture_snapshot()

    def reset_to_default(self) -> bool:
        if self._default_snapshot is None:
            return False
        if not self._apply_snapshot(self._default_snapshot):
            return False
        self._active_layout = ""
        self._store.set_str("layouts/active", "")
        self._store.sync()
        self._set_modified(False)
        self.rebuild_menu()
        self.layout_applied.emit("")
        return True

    def save_last_state(self) -> None:
        self._store.set_bytes("window/geometry", self._window.saveGeometry())
        self._store.set_json("window/last_layout", self.capture_snapshot())
        self._store.sync()

    def restore_last_state(self, *, defer_geometry: bool = False) -> None:
        if self._default_snapshot is None:
            self.capture_default_layout()

        self._store.sync()
        geom = self._store.get_bytes("window/geometry")
        if geom is not None:
            if defer_geometry:
                self._pending_geometry = geom
            else:
                self._window.restoreGeometry(geom)
                self._ensure_on_screen()

        last_layout = self._store.get_json("window/last_layout", None)
        if isinstance(last_layout, dict):
            self._apply_snapshot(last_layout)

        self._active_layout = self._store.get_str("layouts/active", "")
        self._set_modified(False)
        self.rebuild_menu()

    def apply_pending_geometry(self) -> None:
        """Apply deferred geometry on first showEvent for accurate multi-DPI positioning."""
        if self._pending_geometry is None:
            return
        geom = self._pending_geometry
        self._pending_geometry = None
        self._window.restoreGeometry(geom)
        self._ensure_on_screen()

    def _ensure_on_screen(self) -> None:
        frame = self._window.frameGeometry()
        for screen in QGuiApplication.screens():
            if screen.availableGeometry().intersects(frame):
                return
        primary = QGuiApplication.primaryScreen()
        if primary is not None:
            avail = primary.availableGeometry()
            self._window.move(
                avail.center().x() - self._window.width() // 2,
                avail.center().y() - self._window.height() // 2,
            )

    # --- User presets CRUD (multi-instance sync & merge) ---
    def _load_user_presets(self, *, sync: bool = True) -> dict[str, dict]:
        if sync:
            self._store.sync()
        data = self._store.get_json("layouts/presets", {})
        if not isinstance(data, dict):
            return {}
        return {str(k): v for k, v in data.items() if isinstance(v, dict)}

    def list_user_layouts(self, *, sync: bool = True) -> list[str]:
        return list(self._load_user_presets(sync=sync).keys())

    def list_layouts(self, *, sync: bool = True) -> list[str]:
        """Return all layout names (built-in first, then user-saved)."""
        builtins = self.list_builtin_layouts()
        users = [name for name in self.list_user_layouts(sync=sync) if name not in self._builtin_presets]
        return builtins + users

    @property
    def active_layout(self) -> str:
        return self._active_layout

    def save_layout(self, name: str) -> bool:
        clean_name = name.strip()
        if not clean_name or clean_name in self._builtin_presets:
            return False
        snapshot = self.capture_snapshot()

        def _upsert(current: dict) -> dict:
            presets = dict(current) if isinstance(current, dict) else {}
            presets[clean_name] = snapshot
            return presets

        self._store.update_json("layouts/presets", {}, _upsert)
        self._active_layout = clean_name
        self._store.set_str("layouts/active", clean_name)
        self._store.sync()
        self._set_modified(False)
        self.rebuild_menu()
        self.layouts_changed.emit()
        return True

    def load_layout(self, name: str) -> bool:
        snapshot = self._builtin_presets.get(name)
        if snapshot is None:
            snapshot = self._load_user_presets(sync=True).get(name)
        if not isinstance(snapshot, dict):
            return False
        if not self._apply_snapshot(snapshot):
            return False
        self._active_layout = name
        self._store.set_str("layouts/active", name)
        self._store.sync()
        self._set_modified(False)
        self.rebuild_menu()
        self.layout_applied.emit(name)
        return True

    def delete_layout(self, name: str) -> bool:
        if name in self._builtin_presets:
            return False
        removed = False

        def _delete(current: dict) -> dict:
            nonlocal removed
            presets = dict(current) if isinstance(current, dict) else {}
            if name in presets:
                del presets[name]
                removed = True
            return presets

        self._store.update_json("layouts/presets", {}, _delete)
        if not removed:
            return False
        if self._active_layout == name:
            self._active_layout = ""
            self._store.set_str("layouts/active", "")
            self._store.sync()
            self._set_modified(False)
        self.rebuild_menu()
        self.layouts_changed.emit()
        return True

    # --- JSON Export / Import ---
    def export_layouts(
        self,
        file_path: str | Path,
        names: list[str] | None = None,
    ) -> list[str]:
        """Export user layouts to a JSON file. Returns the list of exported names."""
        user_presets = self._load_user_presets(sync=True)
        if names is None:
            selected = user_presets
        else:
            selected = {n: user_presets[n] for n in names if n in user_presets}

        payload = {
            "format": LAYOUT_EXPORT_FORMAT,
            "version": self._version,
            "presets": selected,
        }
        target = Path(file_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return list(selected.keys())

    def import_layouts(
        self,
        file_path: str | Path,
        *,
        overwrite: bool = False,
    ) -> list[str]:
        """Import layouts from a JSON file and merge into user presets."""
        raw = json.loads(Path(file_path).read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("Invalid layout JSON root.")
        if raw.get("format") != LAYOUT_EXPORT_FORMAT:
            raise ValueError("Unsupported layout file format.")
        incoming = raw.get("presets")
        if not isinstance(incoming, dict):
            raise ValueError("Missing 'presets' object in layout file.")

        imported: list[str] = []

        def _merge(current: dict) -> dict:
            presets = dict(current) if isinstance(current, dict) else {}
            for name, snap in incoming.items():
                clean_name = str(name).strip()
                if not clean_name or clean_name in self._builtin_presets:
                    continue
                if not isinstance(snap, dict) or snap.get("version") != self._version:
                    continue
                if not overwrite and clean_name in presets:
                    continue
                presets[clean_name] = snap
                imported.append(clean_name)
            return presets

        self._store.update_json("layouts/presets", {}, _merge)
        if imported:
            self.rebuild_menu()
            self.layouts_changed.emit()
        return imported

    # --- Menus & Interactive Dialogs ---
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

    def attach_docks_menu(
        self,
        parent_menu: QMenu,
        before_action: QAction | None = None,
    ) -> QMenu:
        menu = QMenu("", parent_menu)
        if before_action is not None:
            parent_menu.insertMenu(before_action, menu)
        else:
            parent_menu.addMenu(menu)
        self._docks_menu = menu
        self._docks_menu.aboutToShow.connect(self.rebuild_docks_menu)
        self.rebuild_docks_menu()
        return menu

    def rebuild_docks_menu(self) -> None:
        if self._docks_menu is None:
            return
        texts = self._resolve_texts()
        self._docks_menu.setTitle(texts.docks_menu_title)
        self._docks_menu.clear()

        docks = self._window.findChildren(QDockWidget)
        if not docks:
            empty_act = self._docks_menu.addAction(texts.empty_label)
            empty_act.setEnabled(False)
            return

        for dock in docks:
            self._docks_menu.addAction(dock.toggleViewAction())

    def rebuild_menu(self) -> None:
        if self._menu is None:
            return
        texts = self._resolve_texts()
        self._menu.setTitle(texts.menu_title)
        self._menu.clear()

        builtins = self.list_builtin_layouts()
        users = [n for n in self.list_user_layouts(sync=True) if n not in self._builtin_presets]

        group = QActionGroup(self._menu)
        group.setExclusive(True)

        if builtins or users:
            for name in builtins:
                label = f"{name}{texts.builtin_suffix}"
                if name == self._active_layout and self._is_modified:
                    label = f"{label}{texts.modified_suffix}"
                act = self._menu.addAction(label)
                act.setCheckable(True)
                act.setChecked(name == self._active_layout)
                group.addAction(act)
                act.triggered.connect(lambda _=False, n=name: self.load_layout(n))

            if builtins and users:
                self._menu.addSeparator()

            for name in users:
                label = name
                if name == self._active_layout and self._is_modified:
                    label = f"{label}{texts.modified_suffix}"
                act = self._menu.addAction(label)
                act.setCheckable(True)
                act.setChecked(name == self._active_layout)
                group.addAction(act)
                act.triggered.connect(lambda _=False, n=name: self.load_layout(n))
        else:
            empty_act = self._menu.addAction(texts.empty_label)
            empty_act.setEnabled(False)

        self._menu.addSeparator()

        save_act = self._menu.addAction(texts.save_action)
        save_act.triggered.connect(self.prompt_save_layout)

        del_act = self._menu.addAction(texts.delete_action)
        del_act.setEnabled(bool(users))
        del_act.triggered.connect(self.prompt_delete_layout)

        reset_act = self._menu.addAction(texts.reset_action)
        reset_act.setEnabled(self._default_snapshot is not None)
        reset_act.triggered.connect(self.reset_to_default)

        self._menu.addSeparator()

        export_act = self._menu.addAction(texts.export_action)
        export_act.setEnabled(bool(users))
        export_act.triggered.connect(self.prompt_export_layouts)

        import_act = self._menu.addAction(texts.import_action)
        import_act.triggered.connect(self.prompt_import_layouts)

    def prompt_save_layout(self) -> bool:
        texts = self._resolve_texts()
        initial = (
            self._active_layout
            if self._active_layout and self._active_layout not in self._builtin_presets
            else ""
        )
        name, ok = QInputDialog.getText(
            self._window,
            texts.save_dialog_title,
            texts.save_dialog_label,
            text=initial,
        )
        clean_name = name.strip()
        if not ok or not clean_name:
            return False

        if clean_name in self._builtin_presets:
            QMessageBox.warning(
                self._window,
                texts.builtin_protected_title,
                texts.builtin_protected_message.format(name=clean_name),
            )
            return False

        if clean_name in self.list_user_layouts(sync=True):
            ans = QMessageBox.question(
                self._window,
                texts.overwrite_title,
                texts.overwrite_message.format(name=clean_name),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return False

        return self.save_layout(clean_name)

    def prompt_delete_layout(self) -> bool:
        names = self.list_user_layouts(sync=True)
        if not names:
            return False
        texts = self._resolve_texts()
        default_idx = names.index(self._active_layout) if self._active_layout in names else 0
        name, ok = QInputDialog.getItem(
            self._window,
            texts.delete_dialog_title,
            texts.delete_dialog_label,
            names,
            default_idx,
            False,
        )
        if not ok or not name:
            return False

        ans = QMessageBox.question(
            self._window,
            texts.delete_dialog_title,
            texts.delete_confirm_message.format(name=name),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return False

        return self.delete_layout(name)

    def prompt_export_layouts(self) -> list[str]:
        texts = self._resolve_texts()
        path, _ = QFileDialog.getSaveFileName(
            self._window,
            texts.export_dialog_title,
            "layouts.json",
            texts.json_filter,
        )
        if not path:
            return []
        return self.export_layouts(path)

    def prompt_import_layouts(self) -> list[str]:
        texts = self._resolve_texts()
        path, _ = QFileDialog.getOpenFileName(
            self._window,
            texts.import_dialog_title,
            "",
            texts.json_filter,
        )
        if not path:
            return []
        try:
            imported = self.import_layouts(path, overwrite=True)
        except Exception as exc:
            QMessageBox.warning(
                self._window,
                texts.import_error_title,
                texts.import_error_message.format(error=str(exc)),
            )
            return []
        QMessageBox.information(
            self._window,
            texts.import_done_title,
            texts.import_done_message.format(count=len(imported)),
        )
        return imported
