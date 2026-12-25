"""Configuration management for vidaa2mqtt."""

import copy
import os
from pathlib import Path
from typing import Optional

import yaml

from vidaa.config.database import SQLiteDatabase

DEFAULT_CONFIG = {
    "mqtt": {
        "host": "localhost",
        "port": 1883,
        "username": None,
        "password": None,
        "discovery_prefix": "homeassistant",
        "client_id": "vidaa2mqtt",
    },
    "tv": {
        "host": None,  # Required
        "port": 36669,
        "mac": None,  # For WoL
        "uuid": None,  # Required - paired UUID
        "name": "Vidaa TV",
        "brand": "his",
    },
    "options": {
        "poll_interval": 30,
        "wake_on_lan": True,
        "discovery": True,
        "reconnect_interval": 30,
        "log_level": "INFO",
    },
}

CONFIG_SEARCH_PATHS = [
    Path("config.yaml"),
    Path("/app/config.yaml"),
    Path.home() / ".config" / "vidaa2mqtt" / "config.yaml",
    Path("/etc/vidaa2mqtt/config.yaml"),
]
BRIDGE_CONFIG_KEY = "vidaa2mqtt.config"


def deep_merge(base: dict, override: dict) -> dict:
    """Deep merge two dictionaries."""
    result = base.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def _apply_shared_config(config: dict, shared_config: dict) -> dict:
    """Use common VIDAA settings when no separate bridge config was imported."""
    mqtt = shared_config.get("mqtt", {})
    config["mqtt"].update(
        {key: value for key, value in mqtt.items() if value is not None}
    )
    config["options"] = deep_merge(config["options"], shared_config.get("options", {}))

    tvs = shared_config.get("tvs", {})
    default_tv_id = shared_config.get("default_tv")
    tv_config = tvs.get(default_tv_id) if default_tv_id else None
    if tv_config is None and default_tv_id:
        tv_config = next(
            (tv for tv in tvs.values() if tv.get("alias") == default_tv_id), None
        )
    if tv_config is None:
        tv_config = next(iter(tvs.values()), None)
    if tv_config is not None:
        config["tv"] = deep_merge(config["tv"], tv_config)
    return config


def load_config(config_path: Optional[str] = None) -> dict:
    """Load bridge settings from SQLite, importing legacy YAML when needed.

    Args:
        config_path: Optional legacy YAML path to import.

    Returns:
        Merged configuration dict
    """
    database = SQLiteDatabase()
    stored_config = database.get_setting(BRIDGE_CONFIG_KEY)
    config = copy.deepcopy(DEFAULT_CONFIG)
    config_path_loaded = None

    if stored_config is not None:
        config = deep_merge(config, stored_config)
        config_path_loaded = database.path
    else:
        search_paths = (
            [Path(config_path)] if config_path else []
        ) + CONFIG_SEARCH_PATHS
        found_config = False
        for path in dict.fromkeys(search_paths):
            if not path.is_file():
                continue
            with open(path) as config_file:
                user_config = yaml.safe_load(config_file) or {}
            config = deep_merge(config, user_config)
            database.set_setting(BRIDGE_CONFIG_KEY, user_config)
            config_path_loaded = path
            found_config = True
            break
        if not found_config:
            shared_config = database.load_config()
            if shared_config is not None:
                config = _apply_shared_config(config, shared_config)
                config_path_loaded = database.path

    env_mappings = {
        "MQTT_HOST": ("mqtt", "host"),
        "MQTT_PORT": ("mqtt", "port"),
        "MQTT_USERNAME": ("mqtt", "username"),
        "MQTT_PASSWORD": ("mqtt", "password"),
        "TV_HOST": ("tv", "host"),
        "TV_PORT": ("tv", "port"),
        "TV_MAC": ("tv", "mac"),
        "TV_UUID": ("tv", "uuid"),
        "TV_NAME": ("tv", "name"),
        "POLL_INTERVAL": ("options", "poll_interval"),
        "LOG_LEVEL": ("options", "log_level"),
    }
    for env_var, (section, key) in env_mappings.items():
        value = os.environ.get(env_var)
        if value is not None:
            if key in ("port", "poll_interval"):
                value = int(value)
            config[section][key] = value

    config["_config_path"] = (
        str(config_path_loaded) if config_path_loaded else "defaults"
    )
    return config


def validate_config(config: dict) -> list[str]:
    """Validate configuration and return list of errors."""
    errors = []

    if not config.get("tv", {}).get("host"):
        errors.append("tv.host is required")

    if not config.get("tv", {}).get("uuid"):
        errors.append("tv.uuid is required (use UUID paired via Vidaa app)")

    if not config.get("mqtt", {}).get("host"):
        errors.append("mqtt.host is required")

    return errors


def get_device_id(config: dict) -> str:
    """Generate a unique device ID from config."""
    tv_host = config.get("tv", {}).get("host", "unknown")
    # Use last octet of IP or full host
    if "." in tv_host:
        return tv_host.replace(".", "_")
    return tv_host.replace("-", "_").replace(".", "_")
