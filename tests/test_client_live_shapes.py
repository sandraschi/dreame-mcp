"""Client behaviour against response shapes recorded from a live r2566a (2026-12-23).

Offline: the cloud and the protocol are fakes.
"""

from __future__ import annotations

import json
import logging
from types import SimpleNamespace

import pytest

from dreame_mcp import client as client_module
from dreame_mcp.client import DreameHomeClient, _capture_login_failure, _classify_cloud_failure, _pick_target
from dreame_mcp.telemetry import decode_status

SWEEPING = {"2.1": 1, "2.2": 0, "3.1": 97, "3.2": 2, "4.1": 2, "4.2": 13, "4.3": 9, "4.4": 2}
WRONG_PASSWORD = {
    "error": "limit_attempts_unauthorized",
    "error_description": "user password not match",
    "maxAttempts": "5",
    "remains": "3",
}


class FakeCloud:
    """A logged-in DreameHome cloud."""

    def __init__(self, answers=None, online=True):
        self._logged_in = True
        self._did = "1"
        self.answers = answers or {}
        self.online = online
        self.sent = []

    def send(self, method, params, *_, **__):
        self.sent.append((method, params))
        return self.answers.get(method)

    def get_devices(self):
        return {"page": {"records": [{"did": "1", "online": self.online}]}}


class DeadLocal:
    """A robot that does not answer UDP miio."""

    cloud = None
    device = None

    def __init__(self):
        self.calls = 0

    def send(self, *_, **__):
        self.calls += 1
        raise RuntimeError("Unable to discover the device")


def make_client(cloud) -> DreameHomeClient:
    c = DreameHomeClient("user", "pass", ip="192.0.2.1", did="1")
    c._protocol = DeadLocal()
    c._dreame_cloud = cloud
    return c


def as_result(raw):
    return [{"siid": int(k.split(".")[0]), "piid": int(k.split(".")[1]), "value": v} for k, v in raw.items()]


def test_a_sweeping_robot_is_not_charging():
    st = decode_status(SWEEPING)
    assert st["state"] == "sweeping"
    assert st["is_charging"] is False
    assert st["is_cleaning"] is True


def test_area_is_square_metres_and_time_is_minutes():
    st = decode_status(SWEEPING)
    assert st["cleaned_area"] == 9
    assert st["cleaning_time"] == 13 * 60


def test_suction_has_a_name_and_no_fault_is_none():
    st = decode_status(SWEEPING)
    assert st["fan_speed"] == "strong"
    assert st["robot_error"] is None
    assert decode_status({**SWEEPING, "2.2": 80})["robot_error"] is not None


def test_a_dead_local_path_is_not_retried_for_every_request():
    """Each try cost 5 seconds, so every status call took over 5 seconds."""
    c = make_client(FakeCloud({"get_properties": as_result(SWEEPING)}))
    assert c._get_status_sync().battery == 97
    assert c._protocol.calls == 0


def test_control_reports_a_refusal():
    c = make_client(FakeCloud({"action": {"did": "1", "siid": 2, "aiid": 1, "code": -4004}}))
    out = c._control_sync("start_clean")
    assert out["success"] is False
    assert "-4004" in out["error"]


def test_control_reports_success_on_code_zero():
    c = make_client(FakeCloud({"action": {"did": "1", "siid": 2, "aiid": 1, "code": 0}}))
    assert c._control_sync("start_clean")["success"] is True


def test_no_answer_says_whether_the_robot_is_offline():
    st = make_client(FakeCloud(online=False))._get_status_sync()
    assert "offline" in (st.error or "").lower()


def test_wrong_password_is_named_with_the_attempts_left():
    text = _classify_cloud_failure(SimpleNamespace(), WRONG_PASSWORD)
    assert "password" in text
    assert "3 of 5" in text
    assert "Xiaomi" not in text


def test_login_failure_is_read_from_the_reference_log():
    log = logging.getLogger("custom_components.dreame_vacuum.dreame.protocol")
    with _capture_login_failure() as seen:
        log.error("Login failed: %s", json.dumps(WRONG_PASSWORD))
    assert seen["remains"] == "3"
    with _capture_login_failure() as seen:
        log.warning("Login Failed: Read timed out. (read timeout=10)")
    assert "timed out" in seen["error_description"]


def test_a_rejected_password_is_remembered(monkeypatch):
    """Only then can the automatic reconnect leave the last attempts alone."""

    class Rejecting:
        _logged_in = False

        def __init__(self, *_, **__):
            pass

        def login(self):
            logging.getLogger("custom_components.dreame_vacuum.dreame.protocol").error(
                "Login failed: %s", json.dumps(WRONG_PASSWORD)
            )
            return False

    monkeypatch.setattr(client_module, "_bootstrap_protocol", lambda *_: None)
    monkeypatch.setattr(client_module, "_protocol_cls", lambda **_: DeadLocal())
    monkeypatch.setattr(client_module, "_cloud_cls", Rejecting)
    c = DreameHomeClient("user", "pass")
    assert c._connect_sync() is False
    assert c.password_rejected is True
    assert "3 of 5" in (c.cloud_error or "")


def test_the_configured_device_wins_over_the_first_one():
    records = [{"did": "9", "localip": None}, {"did": "1", "localip": None}]
    assert _pick_target(records, "1", "192.0.2.1")["did"] == "1"
    assert _pick_target(records, "7", None) is None
    assert _pick_target(records[:1], None, None)["did"] == "9"


def test_an_ip_alone_is_not_a_connection():
    c = DreameHomeClient(ip="192.0.2.1")
    c._protocol = DeadLocal()
    assert c.connected is False


@pytest.mark.parametrize(("state", "expected"), [(1, True), (6, False)])
def test_a_fresh_map_is_requested_only_while_the_robot_moves(state, expected, monkeypatch):
    monkeypatch.setattr(client_module, "MAP_REFRESH_WAIT", 0)
    cloud = FakeCloud({"get_properties": as_result({"2.1": state}), "action": {"code": 0}})
    cloud.get_properties = lambda _key: [{"value": "obj/1", "updateDate": "1"}]
    c = make_client(cloud)
    c._refresh_live_map()
    assert any(m == "action" for m, _ in cloud.sent) is expected
