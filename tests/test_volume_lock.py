import os
import sys
import types
from pathlib import Path

from lock_volume import enforce_volume, main


class StubTV:
    def __init__(self, volume, set_result=True):
        self.volume = volume
        self.set_result = set_result
        self.set_calls = []
        self.volume_reads = []

    def get_volume(self, *, use_cache=True):
        self.volume_reads.append(use_cache)
        return self.volume

    def set_volume(self, volume):
        self.set_calls.append(volume)
        return self.set_result


def test_enforce_volume_sets_target_when_volume_differs():
    tv = StubTV(volume=40)

    assert enforce_volume(tv, 25) == (40, True)
    assert tv.volume_reads == [False]
    assert tv.set_calls == [25]


def test_enforce_volume_does_not_set_when_already_at_target():
    tv = StubTV(volume=25)

    assert enforce_volume(tv, 25) == (25, True)
    assert tv.volume_reads == [False]
    assert tv.set_calls == []


def test_enforce_volume_does_not_set_when_reading_is_unavailable():
    tv = StubTV(volume=None)

    assert enforce_volume(tv, 25) is None
    assert tv.volume_reads == [False]
    assert tv.set_calls == []


def test_main_uses_home_directory_before_loading_tv_config(monkeypatch, tmp_path):
    import lock_volume

    home = tmp_path / "home"
    events = []
    tv = types.SimpleNamespace(
        connect=lambda timeout: True,
        get_volume=lambda **kwargs: 10,
        disconnect=lambda: None,
    )

    def create_tv_client(tv_id):
        events.append(("create_tv_client", tv_id))
        return tv

    def stop_after_first_check(_interval):
        raise KeyboardInterrupt

    fake_cli = types.ModuleType("vidaa.cli")
    fake_cli.create_tv_client = create_tv_client
    fake_vidaa = types.ModuleType("vidaa")
    fake_vidaa.__path__ = []
    fake_config = types.ModuleType("vidaa.config")
    fake_config.get_setting = lambda key, default=None: default
    fake_config.set_setting = lambda key, value: None

    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.setattr(
        os,
        "chdir",
        lambda path: events.append(("chdir", path)),
    )
    monkeypatch.setattr(lock_volume.time, "sleep", stop_after_first_check)
    monkeypatch.setitem(sys.modules, "vidaa", fake_vidaa)
    monkeypatch.setitem(sys.modules, "vidaa.config", fake_config)
    monkeypatch.setitem(sys.modules, "vidaa.cli", fake_cli)

    assert main(["10", "--tv", "living-room"]) == 0
    assert events == [("chdir", home), ("create_tv_client", "living-room")]


def test_get_volume_can_skip_cached_fallback():
    import threading

    from vidaa.client import VidaaTV

    tv = object.__new__(VidaaTV)
    tv.client_id = "test-client"
    tv._response_event = threading.Event()
    tv._last_response = None
    tv._cached_volume = 42
    tv._publish = lambda topic: True

    assert tv.get_volume(timeout=0, use_cache=False) is None
    assert tv.get_volume(timeout=0) == 42


def test_get_volume_does_not_wait_if_request_cannot_be_published():
    import threading

    from vidaa.client import VidaaTV

    tv = object.__new__(VidaaTV)
    tv.client_id = "test-client"
    tv._response_event = threading.Event()
    tv._cached_volume = 42
    tv._publish = lambda topic: False

    def unexpected_wait(timeout):
        raise AssertionError("get_volume waited after publish failed")

    tv._response_event.wait = unexpected_wait

    assert tv.get_volume(use_cache=False) is None
    assert tv.get_volume() == 42


def test_get_volume_waits_for_volume_after_mute_response():
    import threading

    from vidaa.client import VidaaTV

    tv = object.__new__(VidaaTV)
    tv.client_id = "test-client"
    tv._response_event = threading.Event()
    tv._cached_volume = None
    tv._publish = lambda topic: True
    responses = iter(
        [
            {"volume_type": 2, "volume_value": 0},
            {"volume_type": 0, "volume_value": 27},
        ]
    )

    def receive_response(timeout):
        tv._last_response = next(responses)
        return True

    tv._response_event.wait = receive_response

    assert tv.get_volume() == 27
    assert tv.cached_volume == 27
