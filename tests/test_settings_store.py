from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QByteArray

from pyside6_base_main_window import SettingsStorage, SettingsStore


def test_ini_typed_getters_and_setters(qapp, tmp_path: Path) -> None:
    ini = tmp_path / "app.ini"
    store = SettingsStore("TestOrg", "TestApp", storage=SettingsStorage.INI, ini_path=ini)
    assert store.storage == SettingsStorage.INI
    assert Path(store.storage_path) == ini

    store.set_str("k/str", "hello")
    store.set_bool("k/bool_false", False)
    store.set_bool("k/bool_true", True)
    store.set_int("k/int", 42)
    store.set_bytes("k/bytes", QByteArray(b"\x00\x01\x02hello"))
    store.set_json("k/json", {"日本語/キー": [1]})
    store.sync()

    # Re-open from disk to verify INI string-to-type conversion
    store2 = SettingsStore("TestOrg", "TestApp", storage=SettingsStorage.INI, ini_path=ini)
    assert store2.get_str("k/str") == "hello"
    assert store2.get_bool("k/bool_false", default=True) is False
    assert store2.get_bool("k/bool_true", default=False) is True
    assert store2.get_int("k/int") == 42
    assert store2.get_bytes("k/bytes") == QByteArray(b"\x00\x01\x02hello")
    assert store2.get_json("k/json", {}) == {"日本語/キー": [1]}


def test_auto_portable_detects_ini_file(qapp, tmp_path: Path) -> None:
    portable_ini = tmp_path / "PortableApp.ini"
    portable_ini.write_text("", encoding="utf-8")

    store_portable = SettingsStore(
        "TestOrg",
        "PortableApp",
        storage=SettingsStorage.AUTO_PORTABLE,
        portable_dir=tmp_path,
    )
    assert store_portable.storage == SettingsStorage.INI
    assert Path(store_portable.storage_path) == portable_ini

    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    store_native = SettingsStore(
        "TestOrg",
        "PortableApp",
        storage=SettingsStorage.AUTO_PORTABLE,
        portable_dir=empty_dir,
    )
    assert store_native.storage == SettingsStorage.NATIVE


def test_update_json_merges_across_instances(qapp, tmp_path: Path) -> None:
    ini = tmp_path / "shared.ini"
    store_a = SettingsStore("TestOrg", "SharedApp", storage=SettingsStorage.INI, ini_path=ini)
    store_b = SettingsStore("TestOrg", "SharedApp", storage=SettingsStorage.INI, ini_path=ini)

    store_a.update_json("items", {}, lambda d: {**d, "from_a": 1})
    store_b.update_json("items", {}, lambda d: {**d, "from_b": 2})

    store_a.sync()
    assert store_a.get_json("items", {}) == {"from_a": 1, "from_b": 2}


def test_qlockfile_exclusive_lock_for_ini(qapp, tmp_path: Path) -> None:
    ini = tmp_path / "locked.ini"
    store_a = SettingsStore("TestOrg", "LockApp", storage=SettingsStorage.INI, ini_path=ini)
    store_b = SettingsStore("TestOrg", "LockApp", storage=SettingsStorage.INI, ini_path=ini)

    assert store_a.lock_file_path == Path(f"{ini}.merge.lock")

    with store_a.locked() as acquired_a:
        assert acquired_a is True
        assert store_a.lock_file_path.exists()
        with store_b.locked(timeout_ms=0) as acquired_b:
            assert acquired_b is False

    # Lock released after exiting context
    with store_b.locked(timeout_ms=100) as acquired_b_after:
        assert acquired_b_after is True

