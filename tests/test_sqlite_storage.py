import json
import sqlite3

from vidaa.config.database import SQLiteDatabase
from vidaa.config.loader import load_config, reload_config
from vidaa.config.storage import TokenStorage


def test_config_and_preferences_are_persisted_in_sqlite(monkeypatch, tmp_path):
    database_path = tmp_path / "vidaa.db"
    monkeypatch.setenv("VIDAA_DB_PATH", str(database_path))

    storage = SQLiteDatabase()
    storage.save_config({"tvs": {"den": {"host": "192.0.2.10"}}})
    storage.set_setting("volume_lock.target", 18)

    assert storage.load_config() == {"tvs": {"den": {"host": "192.0.2.10"}}}
    assert storage.get_setting("volume_lock.target") == 18
    assert database_path.exists()
    assert database_path.stat().st_mode & 0o777 == 0o600


def test_token_storage_uses_sqlite_and_imports_legacy_json(monkeypatch, tmp_path):
    database_path = tmp_path / "vidaa.db"
    legacy_path = tmp_path / "tokens.json"
    monkeypatch.setenv("VIDAA_DB_PATH", str(database_path))
    monkeypatch.chdir(tmp_path)
    legacy_token = {
        "device_id": "device-1",
        "access_token": "secret",
        "access_token_expires_at": 4_000_000_000,
        "refresh_token_expires_at": 4_000_000_000,
        "host": "192.0.2.10",
        "port": 36669,
    }
    legacy_path.write_text(json.dumps({"device-1": legacy_token}))

    storage = TokenStorage(legacy_path)

    assert storage._load_all() == {"device-1": legacy_token}
    assert storage.storage_path == database_path
    assert storage.get_token(device_id="device-1")["access_token"] == "secret"
    assert legacy_path.exists()
    with sqlite3.connect(database_path) as connection:
        assert connection.execute("SELECT token_key FROM auth_tokens").fetchone() == (
            "device-1",
        )


def test_yaml_config_is_imported_once_into_database(monkeypatch, tmp_path):
    database_path = tmp_path / "vidaa.db"
    yaml_path = tmp_path / "config.yaml"
    yaml_path.write_text("default_tv: den\ntvs:\n  den:\n    host: 192.0.2.20\n")
    monkeypatch.setenv("VIDAA_DB_PATH", str(database_path))
    monkeypatch.setattr("vidaa.config.loader.CONFIG_SEARCH_PATHS", [yaml_path])
    monkeypatch.setattr(
        "vidaa.config.loader.LEGACY_CLI_CONFIG", tmp_path / "missing.json"
    )
    monkeypatch.setattr("vidaa.config.loader.LEGACY_BRIDGE_CONFIGS", [])
    reload_config()

    imported = load_config(use_cache=False)
    yaml_path.write_text("default_tv: changed\n")
    reloaded = load_config(use_cache=False)

    assert imported["default_tv"] == "den"
    assert reloaded["default_tv"] == "den"
    assert reloaded["tvs"]["den"]["host"] == "192.0.2.20"


def test_bridge_legacy_yaml_uses_shared_sqlite_config(monkeypatch, tmp_path):
    database_path = tmp_path / "vidaa.db"
    yaml_path = tmp_path / "bridge.yaml"
    yaml_path.write_text(
        "mqtt:\n  host: broker.local\ntv:\n  host: 192.0.2.30\n"
        '  uuid: "001122334455"\n  name: Den TV\n'
    )
    monkeypatch.setenv("VIDAA_DB_PATH", str(database_path))
    monkeypatch.setattr("vidaa.config.loader.CONFIG_SEARCH_PATHS", [])
    monkeypatch.setattr(
        "vidaa.config.loader.LEGACY_CLI_CONFIG", tmp_path / "missing.json"
    )
    monkeypatch.setattr("vidaa.config.loader.LEGACY_BRIDGE_CONFIGS", [])
    reload_config()

    from vidaa2mqtt.config import load_config as load_bridge_config

    bridge_config = load_bridge_config(str(yaml_path))

    assert bridge_config["mqtt"]["host"] == "broker.local"
    assert bridge_config["tv"]["host"] == "192.0.2.30"
    assert bridge_config["tv"]["uuid"] == "001122334455"
    assert (
        SQLiteDatabase().get_setting("vidaa2mqtt.config")["tv"]["uuid"]
        == "001122334455"
    )


def test_bridge_falls_back_to_main_sqlite_config(monkeypatch, tmp_path):
    database_path = tmp_path / "vidaa.db"
    monkeypatch.setenv("VIDAA_DB_PATH", str(database_path))
    monkeypatch.setattr("vidaa2mqtt.config.CONFIG_SEARCH_PATHS", [])
    SQLiteDatabase().save_config(
        {
            "mqtt": {"host": "broker.local"},
            "default_tv": "den",
            "tvs": {"den": {"host": "192.0.2.40", "uuid": "tv-uuid"}},
        }
    )

    from vidaa2mqtt.config import load_config as load_bridge_config

    bridge_config = load_bridge_config()

    assert bridge_config["mqtt"]["host"] == "broker.local"
    assert bridge_config["tv"]["host"] == "192.0.2.40"
    assert bridge_config["tv"]["uuid"] == "tv-uuid"
