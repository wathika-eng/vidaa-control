from unittest.mock import patch

from vidaa.client import VidaaTV
from vidaa.config.constants import DEFAULT_MQTT_PASSWORD, DEFAULT_MQTT_USERNAME
from vidaa.protocol import AuthMethod


class FakeMqttClient:
    def __init__(self, client_id, **kwargs):
        self.on_connect = None
        self.username = None

    def username_pw_set(self, username, password):
        self.username = username

    def connect(self, host, port, keepalive):
        if self.username == DEFAULT_MQTT_USERNAME:
            self.on_connect(self, None, {}, 0)

    def loop_start(self):
        pass

    def loop_stop(self):
        pass

    def disconnect(self):
        pass

    def subscribe(self, topic):
        pass


def test_legacy_protocol_uses_static_credentials():
    with patch("vidaa.client.detect_protocol", return_value=2150):
        tv = VidaaTV(
            host="192.168.100.27",
            enable_persistence=False,
            mac_address="AA:BB:CC:DD:EE:FF",
            use_dynamic_auth=True,
        )

    assert tv._auth_method == AuthMethod.LEGACY
    assert tv._username == DEFAULT_MQTT_USERNAME
    assert tv._password == DEFAULT_MQTT_PASSWORD


def test_unknown_protocol_falls_back_to_static_credentials():
    tv = VidaaTV(
        host="192.168.100.27",
        enable_persistence=False,
        mac_address="AA:BB:CC:DD:EE:FF",
        use_dynamic_auth=True,
        auth_method=AuthMethod.MODERN,
        auto_detect_protocol=False,
        use_ssl=False,
    )

    with patch("vidaa.client.mqtt.Client", FakeMqttClient):
        assert tv._connect_with_fallback(timeout=0)

    assert tv._username == DEFAULT_MQTT_USERNAME
    assert tv._password == DEFAULT_MQTT_PASSWORD
