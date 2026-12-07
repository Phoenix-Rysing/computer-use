import copy
import threading
import time
from unittest.mock import Mock

import pytest
from computer_use import computer as c


@pytest.fixture
def controller(tmp_path, monkeypatch):
    monkeypatch.setattr(c, "STATE", tmp_path / "state")
    monkeypatch.setattr(c, "RUNTIME", tmp_path / "runtime")
    monkeypatch.setattr(c, "STOP", tmp_path / "state/STOPPED")
    obj = c.Controller("Test")
    yield obj
    obj.close()


def make_snapshot():
    return {"id": "fresh", "time": time.monotonic(), "image_size": [500, 400],
            "geometry": {"at": [100, 38], "display": [0, 0, 1920, 1200, 1.6, 0]}}


@pytest.mark.parametrize("x,y,expected", [(0, 0, (100, 38)), (200, 100, (300, 138)), (499, 399, (599, 437))])
def test_logical_scale_coordinates(x, y, expected):
    assert c.point(make_snapshot(), x, y) == expected


@pytest.mark.parametrize("x,y", [(-1, 0), (500, 0), (0, 400), (True, 1), (float("nan"), 1), (1, float("inf")), (None, 1)])
def test_bad_coordinates(x, y):
    with pytest.raises(ValueError):
        c.point(make_snapshot(), x, y)


@pytest.mark.parametrize("key,mods", [("F4", ["alt"]), ("a", ["super"]), ("; rm", []), ("a", ["ctrl"] * 4), ("F2", ["ctrl", "alt"]), ("Tab", ["alt"])])
def test_key_restrictions(key, mods):
    with pytest.raises(ValueError):
        c.key_args(key, mods)


def test_key_modifiers_released():
    assert c.key_args("a", ["ctrl"]) == ["wtype", "-M", "ctrl", "-k", "a", "-m", "ctrl"]


def prepare(controller, monkeypatch):
    controller.snapshot = make_snapshot()
    monkeypatch.setattr(controller, "guard", lambda: (None, None))
    monkeypatch.setattr(c, "geometry", lambda *args: make_snapshot()["geometry"])


def test_snapshot_single_use(controller, monkeypatch):
    prepare(controller, monkeypatch)
    assert controller.check_snapshot("fresh")
    with pytest.raises(RuntimeError, match="consumed"):
        controller.check_snapshot("fresh")


def test_wrong_id_consumes(controller, monkeypatch):
    prepare(controller, monkeypatch)
    with pytest.raises(RuntimeError):
        controller.check_snapshot("wrong")
    assert controller.snapshot is None


def test_expiration(controller, monkeypatch):
    prepare(controller, monkeypatch)
    controller.snapshot["time"] -= c.SNAPSHOT_TTL + 1
    with pytest.raises(RuntimeError, match="expired"):
        controller.check_snapshot("fresh")


def test_changed_geometry(controller, monkeypatch):
    prepare(controller, monkeypatch)
    controller.snapshot["geometry"]["at"] = [200, 38]
    with pytest.raises(RuntimeError, match="geometry"):
        controller.check_snapshot("fresh")


def test_stopped_cannot_begin(controller):
    c.atomic(c.STOP, "stop")
    with pytest.raises(RuntimeError, match="stopped"):
        controller.begin("0xabc")
    assert c.STOP.exists()


def test_stop_cancels_inflight_without_action_lock(controller):
    controller.session = {"id": "a" * 32}
    controller.last_activity = time.monotonic()
    child = Mock()
    child.poll.return_value = None
    controller.input_process = child
    c.atomic(c.STOP, "stop")
    with controller.mutex:
        time.sleep(.15)
        child.terminate.assert_called()
    controller.input_process = None


def test_lock_excludes_other_controller(controller, monkeypatch):
    window = {"address": "0xabc", "pid": 12, "class": "Demo"}
    monkeypatch.setattr(controller, "windows", lambda: [window])
    lock = (c.RUNTIME / "controller.lock").open("a+")
    c.fcntl.flock(lock, c.fcntl.LOCK_EX | c.fcntl.LOCK_NB)
    try:
        with pytest.raises(RuntimeError, match="Another"):
            controller.begin("0xabc")
    finally:
        lock.close()


def test_end_retains_stop_and_lockfile(controller):
    c.atomic(c.STOP, "stop")
    controller.lockfile = (c.RUNTIME / "controller.lock").open("a+")
    assert controller.end()["applications_closed"] is False
    assert c.STOP.exists()
    assert (c.RUNTIME / "controller.lock").exists()


def test_focus_changed_fails(controller, monkeypatch):
    controller.session = {"id": "b" * 32}
    controller.last_activity = time.monotonic()
    monkeypatch.setattr(controller, "heartbeat_ok", lambda: True)
    monkeypatch.setattr(controller, "target", lambda: ({"address": "0xabc", "pid": 1}, {}))
    monkeypatch.setattr(c, "hypr", lambda _: {"address": "0xdef", "pid": 2})
    with pytest.raises(RuntimeError, match="Focus changed"):
        controller.guard()


def test_overlay_dead_fails(controller, monkeypatch):
    controller.session = {"id": "b" * 32}
    monkeypatch.setattr(controller, "heartbeat_ok", lambda: False)
    with pytest.raises(RuntimeError, match="indicator"):
        controller.guard()


# --- Eco mode: smaller screenshots, scaled coordinates, act+observe in one call ---

def test_scaled_snapshot_maps_back_to_window_pixels():
    snap = make_snapshot()
    snap["image_size"], snap["scale"] = [400, 320], 0.8
    assert c.point(snap, 0, 0) == (100, 38)
    assert c.point(snap, 200, 100) == (350, 163)
    with pytest.raises(ValueError):
        c.point(snap, 400, 0)


def test_mode_defaults_to_eco_and_rejects_junk(controller):
    assert c.mode() == "eco"
    (c.STATE / "mode").write_text("full")
    assert c.mode() == "full"
    (c.STATE / "mode").write_text("turbo; rm -rf")
    assert c.mode() == "eco"


def test_encode_eco_is_smaller_jpeg_full_is_png():
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (1200, 675), "white").save(buf, "PNG")
    png = buf.getvalue()
    data, fmt, size, scale = c.encode(png, "eco")
    assert fmt == "jpeg" and size == [960, 540] and scale == 0.8
    assert Image.open(io.BytesIO(data)).size == (960, 540)
    data, fmt, size, scale = c.encode(png, "full")
    assert (data, fmt, size, scale) == (png, "png", [1200, 675], 1.0)


def test_step_acts_then_returns_fresh_snapshot(controller, monkeypatch):
    calls = []
    monkeypatch.setattr(controller, "action", lambda *a, **k: calls.append("action") or {"executed": True})
    monkeypatch.setattr(controller, "observe", lambda: calls.append("observe") or {"snapshot_id": "next"})
    result = controller.step("fresh", "key", key="Tab")
    assert calls == ["action", "observe"] and result["snapshot_id"] == "next" and result["executed"] is True
