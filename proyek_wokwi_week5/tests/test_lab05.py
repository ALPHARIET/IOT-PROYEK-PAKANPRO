from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import main as backend_main


@pytest.fixture(autouse=True)
def reset_backend_state():
    backend_main.telemetry_history.clear()
    backend_main.command_history.clear()
    backend_main.device_sockets.clear()
    backend_main.dashboard_sockets.clear()
    backend_main.device_state.clear()
    backend_main.pending_commands.clear()
    backend_main.latest_pending_by_node.clear()
    yield
    backend_main.telemetry_history.clear()
    backend_main.command_history.clear()
    backend_main.device_sockets.clear()
    backend_main.dashboard_sockets.clear()
    backend_main.device_state.clear()
    backend_main.pending_commands.clear()
    backend_main.latest_pending_by_node.clear()


@pytest.fixture
def client():
    with TestClient(backend_main.app) as test_client:
        yield test_client


def test_dashboard_html_served(client: TestClient):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Nyalakan Pompa" in resp.text
    assert "Matikan Pompa" in resp.text
    assert "/ws/dashboard" in resp.text


def test_telemetry_http_valid_and_pydantic_validation(client: TestClient):
    valid_payload = {
        "node_id": "esp32-bengkulu-01",
        "seq": 1,
        "temp_c": 29.5,
        "hum_pct": 74.0,
        "water_level_cm": 85.2,
        "pump_state": "OFF",
    }
    res_ok = client.post("/api/v1/telemetry", json=valid_payload)
    assert res_ok.status_code == 201
    body_ok = res_ok.json()
    assert body_ok["status"] == "accepted"
    assert body_ok["alert"] is False
    assert body_ok["desired_pump_state"] == "OFF"

    invalid_payload = {**valid_payload, "seq": 2, "temp_c": -99.0}
    res_bad = client.post("/api/v1/telemetry", json=invalid_payload)
    assert res_bad.status_code == 422

    res_latest = client.get("/latest")
    assert res_latest.status_code == 200
    latest_data = res_latest.json()
    assert latest_data["total_records"] == 1
    assert latest_data["data"]["seq"] == 1
    assert latest_data["data"]["transport"] == "HTTP_POST"


def test_c6_stats_uses_last_50_records(client: TestClient):
    empty_stats = client.get("/api/v1/stats")
    assert empty_stats.status_code == 200
    assert empty_stats.json()["sample_count"] == 0
    assert empty_stats.json()["avg_water_level_cm"] is None

    for idx in range(60):
        resp = client.post(
            "/api/v1/telemetry",
            json={
                "node_id": "esp32-bengkulu-01",
                "seq": idx + 1,
                "temp_c": 27.0,
                "hum_pct": 70.0,
                "water_level_cm": float(10 + idx),  # 10.0 .. 69.0
                "pump_state": "OFF",
            },
        )
        assert resp.status_code == 201

    stats = client.get("/api/v1/stats")
    assert stats.status_code == 200
    data = stats.json()
    # Last 50 records are 20.0 .. 69.0 -> min=20.0, max=69.0, avg=44.5
    assert data["sample_count"] == 50
    assert data["window_size"] == 50
    assert data["min_water_level_cm"] == 20.0
    assert data["max_water_level_cm"] == 69.0
    assert data["avg_water_level_cm"] == 44.5
    assert data["alert_count"] == 0


def test_ws_push_control_and_ack_flow(client: TestClient):
    with client.websocket_connect("/ws/dashboard") as dash_ws:
        snapshot = dash_ws.receive_json()
        assert snapshot["type"] == "SNAPSHOT"

        with client.websocket_connect("/ws/device/esp32-bengkulu-01") as dev_ws:
            dev_online = dash_ws.receive_json()
            assert dev_online["type"] == "DEVICE_STATUS"
            assert dev_online["data"]["connected"] is True

            # Device sends telemetry over WS
            dev_ws.send_json(
                {
                    "node_id": "esp32-bengkulu-01",
                    "seq": 2,
                    "temp_c": 30.1,
                    "hum_pct": 75.5,
                    "water_level_cm": 95.0,
                    "pump_state": "OFF",
                }
            )
            telem_evt = dash_ws.receive_json()
            assert telem_evt["type"] == "TELEMETRY"
            assert telem_evt["data"]["transport"] == "WEBSOCKET"

            # Dashboard pushes ON command to device
            dash_ws.send_json(
                {
                    "type": "PUMP_CMD",
                    "cmd_id": "ui-test-1",
                    "node_id": "esp32-bengkulu-01",
                    "pump_state": "ON",
                    "client_ts_ms": 1000.0,
                }
            )
            pushed_evt = dash_ws.receive_json()
            assert pushed_evt["type"] == "COMMAND_PUSHED"
            assert pushed_evt["data"]["pump_state"] == "ON"
            assert pushed_evt["data"]["delivered"] is True

            dev_cmd = dev_ws.receive_json()
            assert dev_cmd["type"] == "ACTUATOR_CMD"
            assert dev_cmd["pump_state"] == "ON"
            assert dev_cmd["cmd_id"] == "ui-test-1"

            # Device acknowledges immediately
            dev_ws.send_json(
                {
                    "type": "ACK",
                    "cmd_id": "ui-test-1",
                    "node_id": "esp32-bengkulu-01",
                    "pump_state": "ON",
                    "source": "WEB_DASHBOARD",
                }
            )
            ack_evt = dash_ws.receive_json()
            assert ack_evt["type"] == "ACK"
            assert ack_evt["data"]["pump_state"] == "ON"
            assert ack_evt["data"]["rtt_ms"] is not None
            assert ack_evt["data"]["rtt_ms"] >= 0.0


def test_c6_auto_flood_guard_triggers_push_on_high_water(client: TestClient):
    with client.websocket_connect("/ws/device/esp32-bengkulu-01") as dev_ws:
        # Trigger flood via HTTP POST (>= 150.0 cm)
        resp = client.post(
            "/api/v1/telemetry",
            json={
                "node_id": "esp32-bengkulu-01",
                "seq": 5,
                "temp_c": 29.0,
                "hum_pct": 85.0,
                "water_level_cm": 152.5,
                "pump_state": "OFF",
            },
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["alert"] is True
        assert body["desired_pump_state"] == "ON"

        cmd = dev_ws.receive_json()
        assert cmd["type"] == "ACTUATOR_CMD"
        assert cmd["node_id"] == "esp32-bengkulu-01"
        assert cmd["pump_state"] == "ON"
        assert cmd["source"] == "AUTO_FLOOD_GUARD"
