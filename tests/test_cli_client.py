from types import SimpleNamespace

from vidaa import cli


def test_create_tv_client_resolves_mac_for_configured_tv(monkeypatch):
    expected_mac = "AA:BB:CC:DD:EE:FF"
    captured = {}

    def create_client(**kwargs):
        captured.update(kwargs)
        return kwargs

    monkeypatch.setattr(cli, "get_default_tv", lambda: {"host": "192.168.100.27"})
    monkeypatch.setattr(cli, "probe_ip", lambda ip, **kwargs: None)
    monkeypatch.setattr(cli, "get_mac_from_ip", lambda ip: expected_mac)
    monkeypatch.setattr(cli, "VidaaTV", create_client)

    client = cli.create_tv_client()

    assert client["mac_address"] == expected_mac
    assert captured["host"] == "192.168.100.27"


def test_create_tv_client_prefers_mac_from_tv_descriptor(monkeypatch):
    descriptor_mac = "AA:BB:CC:DD:EE:FF"
    arp_mac = "11:22:33:44:55:66"
    captured = {}

    def create_client(**kwargs):
        captured.update(kwargs)
        return kwargs

    monkeypatch.setattr(cli, "get_default_tv", lambda: {"host": "192.168.100.27"})
    monkeypatch.setattr(
        cli, "probe_ip", lambda ip, **kwargs: SimpleNamespace(mac=descriptor_mac)
    )
    monkeypatch.setattr(cli, "get_mac_from_ip", lambda ip: arp_mac)
    monkeypatch.setattr(cli, "VidaaTV", create_client)

    client = cli.create_tv_client()

    assert client["mac_address"] == descriptor_mac
    assert captured["host"] == "192.168.100.27"
