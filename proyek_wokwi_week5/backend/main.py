from __future__ import annotations

import logging
import time
import uuid
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError
from starlette.websockets import WebSocketState

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("lab05.backend")

FLOOD_THRESHOLD_CM = 150.0
STATS_WINDOW_SIZE = 50
BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(
    title="Lab-3 IoT Hybrid HTTP/REST & WebSocket Backend",
    description=(
        "Server asinkron FastAPI + Uvicorn untuk praktikum Minggu 5 "
        "(HTTP/REST tervalidasi Pydantic, WebSocket Full-Duplex, /api/v1/stats, dan AUTO_FLOOD_GUARD)."
    ),
    version="1.0.0",
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class TelemetryPayload(BaseModel):
    node_id: str = Field(..., min_length=3, max_length=40)
    seq: int = Field(..., ge=0)
    temp_c: float = Field(..., ge=-40.0, le=85.0)
    hum_pct: float = Field(..., ge=0.0, le=100.0)
    water_level_cm: float = Field(..., ge=0.0, le=500.0)
    pump_state: Literal["ON", "OFF"] = "OFF"


class PumpCommandRequest(BaseModel):
    pump_state: Literal["ON", "OFF"]
    source: str = Field(default="REST_API", min_length=2, max_length=40)


telemetry_history: deque[dict[str, Any]] = deque(maxlen=1000)
command_history: deque[dict[str, Any]] = deque(maxlen=200)
device_sockets: dict[str, WebSocket] = {}
dashboard_sockets: set[WebSocket] = set()
device_state: dict[str, str] = {}
pending_commands: dict[str, dict[str, Any]] = {}
latest_pending_by_node: dict[str, dict[str, Any]] = {}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _now_ms() -> float:
    return time.time() * 1000.0


async def broadcast_dashboards(message: dict[str, Any]) -> None:
    """Broadcast a JSON event to every active dashboard WebSocket client."""
    stale: list[WebSocket] = []
    for ws in list(dashboard_sockets):
        try:
            if ws.application_state == WebSocketState.CONNECTED:
                await ws.send_json(message)
            else:
                stale.append(ws)
        except (WebSocketDisconnect, RuntimeError, OSError):
            stale.append(ws)
    for ws in stale:
        dashboard_sockets.discard(ws)


async def push_command_to_device(
    node_id: str,
    pump_state: Literal["ON", "OFF"],
    source: str = "WEB_DASHBOARD",
    client_ts_ms: float | None = None,
    cmd_id: str | None = None,
) -> dict[str, Any]:
    """Update desired device pump state and immediately push ACTUATOR_CMD over WebSocket."""
    cmd_id = cmd_id or f"cmd-{uuid.uuid4().hex[:10]}"
    sent_ts_ms = round(_now_ms(), 3)
    device_state[node_id] = pump_state

    cmd_payload: dict[str, Any] = {
        "type": "ACTUATOR_CMD",
        "cmd_id": cmd_id,
        "node_id": node_id,
        "pump_state": pump_state,
        "source": source,
        "sent_ts_ms": sent_ts_ms,
    }

    tracking = {
        "cmd_id": cmd_id,
        "node_id": node_id,
        "pump_state": pump_state,
        "source": source,
        "sent_ts_ms": sent_ts_ms,
        "client_ts_ms": client_ts_ms,
    }
    pending_commands[cmd_id] = tracking
    latest_pending_by_node[node_id] = tracking
    if len(pending_commands) > 500:
        oldest_key = next(iter(pending_commands))
        pending_commands.pop(oldest_key, None)

    delivered = False
    ws = device_sockets.get(node_id)
    if ws is not None:
        try:
            await ws.send_json(cmd_payload)
            delivered = True
            logger.info(
                "[WS-PUSH] node=%s cmd_id=%s pump_state=%s source=%s",
                node_id,
                cmd_id,
                pump_state,
                source,
            )
        except (WebSocketDisconnect, RuntimeError, OSError) as exc:
            logger.warning("Failed WS push to %s: %s", node_id, exc)
            device_sockets.pop(node_id, None)
    else:
        logger.info(
            "[WS-PUSH-QUEUED] node=%s offline; desired_pump_state=%s source=%s",
            node_id,
            pump_state,
            source,
        )

    event = {
        "cmd_id": cmd_id,
        "node_id": node_id,
        "pump_state": pump_state,
        "source": source,
        "delivered": delivered,
        "sent_ts_ms": sent_ts_ms,
        "client_ts_ms": client_ts_ms,
        "timestamp": _now_iso(),
    }
    command_history.append(event)
    await broadcast_dashboards({"type": "COMMAND_PUSHED", "data": event})
    return event


async def _process_telemetry_record(payload: TelemetryPayload, transport: str) -> dict[str, Any]:
    """Store validated telemetry, notify dashboards, and trigger C6 auto-flood mitigation."""
    record = payload.model_dump()
    record["transport"] = transport
    record["alert"] = payload.water_level_cm >= FLOOD_THRESHOLD_CM
    record["received_at"] = _now_iso()
    telemetry_history.append(record)

    await broadcast_dashboards({"type": "TELEMETRY", "data": record})

    if payload.water_level_cm >= FLOOD_THRESHOLD_CM:
        await push_command_to_device(payload.node_id, "ON", source="AUTO_FLOOD_GUARD")

    return record


async def _handle_device_ack(node_id: str, msg: dict[str, Any]) -> None:
    """Process an actuator ACK from a device and compute push-to-ACK RTT latency."""
    cmd_id = msg.get("cmd_id")
    pending = pending_commands.pop(cmd_id, None) if cmd_id else None
    if pending is None:
        pending = latest_pending_by_node.pop(node_id, None)

    now_ms = _now_ms()
    rtt_ms: float | None = None
    source = msg.get("source")
    client_ts_ms = None
    if pending is not None:
        rtt_ms = round(max(0.0, now_ms - pending["sent_ts_ms"]), 3)
        source = source or pending.get("source")
        client_ts_ms = pending.get("client_ts_ms")
        cmd_id = cmd_id or pending.get("cmd_id")

    ack_pump_state = msg.get("pump_state") or device_state.get(node_id, "OFF")
    if ack_pump_state in ("ON", "OFF"):
        device_state[node_id] = ack_pump_state

    ack_data = {
        "type": "ACK",
        "cmd_id": cmd_id,
        "node_id": node_id,
        "pump_state": ack_pump_state,
        "source": source or "DEVICE",
        "rtt_ms": rtt_ms,
        "client_ts_ms": client_ts_ms,
        "ack_at": _now_iso(),
    }
    logger.info(
        "[WS-ACK] node=%s cmd_id=%s pump_state=%s rtt_ms=%s",
        node_id,
        cmd_id,
        ack_pump_state,
        rtt_ms,
    )
    await broadcast_dashboards({"type": "ACK", "data": ack_data})


@app.get("/", include_in_schema=False)
async def serve_dashboard() -> FileResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Dashboard static/index.html not found")
    return FileResponse(index_path)


@app.get("/health")
async def health_check() -> dict[str, Any]:
    return {
        "status": "ok",
        "connected_devices": sorted(device_sockets.keys()),
        "dashboard_clients": len(dashboard_sockets),
        "telemetry_count": len(telemetry_history),
    }


@app.post("/api/v1/telemetry", status_code=201)
async def ingest_telemetry_http(payload: TelemetryPayload) -> dict[str, Any]:
    record = await _process_telemetry_record(payload, transport="HTTP_POST")
    return {
        "status": "accepted",
        "alert": record["alert"],
        "desired_pump_state": device_state.get(payload.node_id, "OFF"),
        "seq": payload.seq,
    }


@app.get("/latest")
async def get_latest_telemetry() -> dict[str, Any]:
    latest = telemetry_history[-1] if telemetry_history else None
    return {
        "status": "ok" if latest else "empty",
        "total_records": len(telemetry_history),
        "connected_devices": sorted(device_sockets.keys()),
        "device_state": dict(device_state),
        "data": latest,
    }


@app.get("/api/v1/stats")
async def get_water_level_stats() -> dict[str, Any]:
    """C6(a): Return avg, min, and max water_level_cm over the last 50 records."""
    recent = list(telemetry_history)[-STATS_WINDOW_SIZE:]
    if not recent:
        return {
            "window_size": STATS_WINDOW_SIZE,
            "sample_count": 0,
            "avg_water_level_cm": None,
            "min_water_level_cm": None,
            "max_water_level_cm": None,
            "alert_count": 0,
            "latest_water_level_cm": None,
        }

    levels = [float(item["water_level_cm"]) for item in recent]
    alerts = sum(1 for item in recent if item.get("alert") or float(item["water_level_cm"]) >= FLOOD_THRESHOLD_CM)
    return {
        "window_size": STATS_WINDOW_SIZE,
        "sample_count": len(levels),
        "avg_water_level_cm": round(sum(levels) / len(levels), 2),
        "min_water_level_cm": round(min(levels), 2),
        "max_water_level_cm": round(max(levels), 2),
        "alert_count": alerts,
        "latest_water_level_cm": round(levels[-1], 2),
    }


@app.post("/api/v1/devices/{node_id}/pump")
async def control_device_pump_rest(node_id: str, body: PumpCommandRequest) -> dict[str, Any]:
    event = await push_command_to_device(node_id, body.pump_state, source=body.source)
    return {"status": "dispatched" if event["delivered"] else "queued", "command": event}


@app.websocket("/ws/device/{node_id}")
async def websocket_device(websocket: WebSocket, node_id: str) -> None:
    await websocket.accept()
    device_sockets[node_id] = websocket
    device_state.setdefault(node_id, "OFF")
    logger.info("[WS-DEVICE] Connected: %s", node_id)

    await broadcast_dashboards(
        {
            "type": "DEVICE_STATUS",
            "data": {
                "node_id": node_id,
                "connected": True,
                "connected_devices": sorted(device_sockets.keys()),
                "device_state": dict(device_state),
            },
        }
    )

    try:
        while True:
            msg = await websocket.receive_json()
            if not isinstance(msg, dict):
                await websocket.send_json({"type": "ERROR", "detail": "Payload must be a JSON object"})
                continue

            msg_type = str(msg.get("type", "")).upper()
            if msg_type == "ACK":
                await _handle_device_ack(node_id, msg)
                continue
            if msg_type == "PING":
                await websocket.send_json({"type": "PONG", "ts_ms": round(_now_ms(), 3)})
                continue

            candidate = dict(msg)
            candidate.pop("type", None)
            candidate.pop("transport", None)
            candidate.setdefault("node_id", node_id)

            try:
                payload = TelemetryPayload.model_validate(candidate)
            except ValidationError as exc:
                await websocket.send_json({"type": "ERROR", "detail": exc.errors()})
                continue

            await _process_telemetry_record(payload, transport="WEBSOCKET")
    except WebSocketDisconnect:
        logger.info("[WS-DEVICE] Disconnected: %s", node_id)
    finally:
        if device_sockets.get(node_id) is websocket:
            device_sockets.pop(node_id, None)
        await broadcast_dashboards(
            {
                "type": "DEVICE_STATUS",
                "data": {
                    "node_id": node_id,
                    "connected": False,
                    "connected_devices": sorted(device_sockets.keys()),
                    "device_state": dict(device_state),
                },
            }
        )


@app.websocket("/ws/dashboard")
async def websocket_dashboard(websocket: WebSocket) -> None:
    await websocket.accept()
    dashboard_sockets.add(websocket)
    logger.info("[WS-DASHBOARD] Connected (total=%d)", len(dashboard_sockets))

    await websocket.send_json(
        {
            "type": "SNAPSHOT",
            "data": {
                "history": list(telemetry_history)[-STATS_WINDOW_SIZE:],
                "connected_devices": sorted(device_sockets.keys()),
                "device_state": dict(device_state),
                "commands": list(command_history)[-15:],
            },
        }
    )

    try:
        while True:
            msg = await websocket.receive_json()
            if not isinstance(msg, dict):
                continue

            msg_type = str(msg.get("type", "")).upper()
            if msg_type in ("PUMP_CMD", "ACTUATOR_CMD"):
                target_node = str(msg.get("node_id") or "esp32-bengkulu-01").strip()
                pump_state = str(msg.get("pump_state", "")).upper()
                if pump_state not in ("ON", "OFF") or len(target_node) < 3:
                    await websocket.send_json(
                        {"type": "ERROR", "detail": "Invalid node_id or pump_state (must be ON/OFF)"}
                    )
                    continue

                raw_ts = msg.get("client_ts_ms")
                client_ts_ms = float(raw_ts) if isinstance(raw_ts, (int, float)) else None
                cmd_id = str(msg["cmd_id"]) if msg.get("cmd_id") else None
                await push_command_to_device(
                    target_node,
                    pump_state,  # type: ignore[arg-type]
                    source=str(msg.get("source") or "WEB_DASHBOARD"),
                    client_ts_ms=client_ts_ms,
                    cmd_id=cmd_id,
                )
    except WebSocketDisconnect:
        logger.info("[WS-DASHBOARD] Disconnected")
    finally:
        dashboard_sockets.discard(websocket)
