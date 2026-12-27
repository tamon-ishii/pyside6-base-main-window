from __future__ import annotations

import json
import logging
import sys
from contextlib import contextmanager
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Iterator, TypeVar

from PySide6.QtCore import QByteArray, QLockFile, QSettings, QStandardPaths

logger = logging.getLogger(__name__)

T = TypeVar("T")


class SettingsStorage(Enum):
    """Storage backend for QSettings."""

    NATIVE = "native"
    """OS native storage (Windows Registry / macOS plist / Linux conf)."""

    INI = "ini"
    """INI file storage (explicit ini_path or OS AppConfigLocation)."""

    AUTO_PORTABLE = "auto_portable"
    """Use INI beside the executable/portable_dir if '<application>.ini' exists; otherwise NATIVE."""


def default_portable_dir() -> Path:
    """Return the directory beside the frozen executable or main script."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    argv0 = sys.argv[0] if sys.argv else ""
    if argv0:
        return Path(argv0).resolve().parent
    return Path.cwd()


class SettingsStore:
    """Thin, type-safe wrapper over QSettings supporting Native/INI/Portable backends."""

    def __init__(
        self,
        organization: str,
        application: str,
        storage: SettingsStorage = SettingsStorage.NATIVE,
        ini_path: str | Path | None = None,
        portable_dir: str | Path | None = None,
        lock_timeout_ms: int = 3000,
    ) -> None:
        self.organization = organization
        self.application = application
        self.requested_storage = storage
        self._lock_timeout_ms = max(0, lock_timeout_ms)

        resolved_storage = storage
        resolved_ini: Path | None = Path(ini_path) if ini_path is not None else None

        if storage == SettingsStorage.AUTO_PORTABLE:
            candidate_dir = (
                Path(portable_dir) if portable_dir is not None else default_portable_dir()
            )
            candidate_ini = candidate_dir / f"{application}.ini"
            if candidate_ini.exists():
                resolved_storage = SettingsStorage.INI
                resolved_ini = candidate_ini
            else:
                resolved_storage = SettingsStorage.NATIVE

        self.storage = resolved_storage

        if resolved_storage == SettingsStorage.INI:
            if resolved_ini is None:
                base_dir = Path(
                    QStandardPaths.writableLocation(
                        QStandardPaths.StandardLocation.AppConfigLocation
                    )
                )
                base_dir.mkdir(parents=True, exist_ok=True)
                resolved_ini = base_dir / f"{application}.ini"
            else:
                resolved_ini.parent.mkdir(parents=True, exist_ok=True)
            self.settings = QSettings(str(resolved_ini), QSettings.Format.IniFormat)
        else:
            self.settings = QSettings(
                QSettings.Format.NativeFormat,
                QSettings.Scope.UserScope,
                organization,
                application,
            )

    @property
    def storage_path(self) -> str:
        """Return the underlying file path or registry path used by QSettings."""
        return self.settings.fileName()

    @property
    def lock_file_path(self) -> Path | None:
        """Return the QLockFile path when using INI storage, or None for Native storage.

        Uses '.merge.lock' rather than '.lock' because QSettings(IniFormat) uses '<path>.lock'
        internally during sync().
        """
        if self.storage != SettingsStorage.INI:
            return None
        return Path(f"{self.storage_path}.merge.lock")

    @contextmanager
    def locked(self, timeout_ms: int | None = None) -> Iterator[bool]:
        """
        Acquire a short-lived cross-process QLockFile when using INI storage.

        Yields True if the lock was acquired (or not needed for NATIVE storage),
        False if lock acquisition timed out.
        """
        lock_path = self.lock_file_path
        if lock_path is None:
            yield True
            return

        lock = QLockFile(str(lock_path))
        lock.setStaleLockTime(10_000)
        wait = self._lock_timeout_ms if timeout_ms is None else max(0, timeout_ms)
        acquired = lock.tryLock(wait)
        if not acquired:
            logger.warning(
                "Timed out acquiring settings lock (%s); proceeding without lock.",
                lock_path,
            )
        try:
            yield acquired
        finally:
            if acquired:
                lock.unlock()

    def sync(self) -> None:
        """Flush pending changes and reload any updates written by other instances."""
        self.settings.sync()

    def get_str(self, key: str, default: str = "") -> str:
        val = self.settings.value(key, default)
        return default if val is None else str(val)

    def set_str(self, key: str, value: str) -> None:
        self.settings.setValue(key, value)

    def get_bool(self, key: str, default: bool = False) -> bool:
        val = self.settings.value(key, None)
        if val is None:
            return default
        if isinstance(val, bool):
            return val
        if isinstance(val, (int, float)):
            return bool(val)
        text = str(val).strip().lower()
        if text in ("true", "1", "yes", "on"):
            return True
        if text in ("false", "0", "no", "off", ""):
            return False
        return default

    def set_bool(self, key: str, value: bool) -> None:
        self.settings.setValue(key, bool(value))

    def get_int(self, key: str, default: int = 0) -> int:
        val = self.settings.value(key, None)
        if val is None:
            return default
        try:
            return int(val)
        except (TypeError, ValueError):
            return default

    def set_int(self, key: str, value: int) -> None:
        self.settings.setValue(key, int(value))

    def get_bytes(self, key: str) -> QByteArray | None:
        raw = self.get_str(key, "")
        if not raw:
            return None
        return QByteArray.fromBase64(raw.encode("ascii"))

    def set_bytes(self, key: str, data: QByteArray) -> None:
        self.settings.setValue(key, bytes(data.toBase64()).decode("ascii"))

    def get_json(self, key: str, default: T) -> Any:
        raw = self.get_str(key, "")
        if not raw:
            return default
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            logger.warning("Failed to parse JSON setting: key=%s", key)
            return default

    def set_json(self, key: str, data: Any) -> None:
        self.settings.setValue(key, json.dumps(data, ensure_ascii=False))

    def update_json(
        self,
        key: str,
        default: T,
        updater: Callable[[Any], Any],
    ) -> Any:
        """
        Multi-instance safe JSON update:
        acquires QLockFile (for INI), syncs latest state, applies updater, saves, and syncs.
        """
        with self.locked():
            self.sync()
            current = self.get_json(key, default)
            updated = updater(current)
            self.set_json(key, updated)
            self.sync()
            return updated

    def remove(self, key: str) -> None:
        self.settings.remove(key)
