from __future__ import annotations

import argparse
import asyncio
import json
import math
import time
from typing import Any

import httpx
import websockets


class SimulatedESP32:
    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8000,
        node_id: str = "esp32-bengkulu-01",
        interval: float = 1.5,
        duration: float = 30.0,
        flood_at_seq: int | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.node_id = node_id
        self.interval = interval
        self.duration = duration
        self.flood_at_seq = flood_at_seq
        self.http_url = f"http://{host}:{port}/api/v1/telemetry"
        self.ws_url = f"ws://{host}:{port}/ws/device/{node_id}"
        self.pump_state = "OFF"
        self.seq = 0
        self.stop_event = asyncio.Event()

    def _sample_sensors(self, seq: int) -> dict[str, Any]:
        temp_c = round(28.5 + 1.8 * math.sin(seq * 0.4), 2)
        hum_pct = round(72.0 + 4.5 * math.cos(seq * 0.3), 2)
        if self.flood_at_seq is not None and seq >= self.flood_at_seq:
            water_level_cm = round(162.5 + 3.0 * math.sin(seq), 2)
        else:
            water_level_cm = round(92.0 + 25.0 * math.sin(seq * 0.35), 2)

        return {
            "node_id": self.node_id,
            "seq": seq,
            "temp_c": temp_c,
            "hum_pct": hum_pct,
            "water_level_cm": water_level_cm,
            "pump_state": self.pump_state,
        }

    async def _receive_commands(self, ws: websockets.ClientConnection) -> None:
        try:
            async for raw in ws:
                recv_ts_ms = time.time() * 1000.0
                msg = json.loads(raw)
                if msg.get("type") == "ACTUATOR_CMD":
                    cmd_id = msg.get("cmd_id")
                    new_state = msg.get("pump_state", "OFF")
                    source = msg.get("source", "SERVER")
                    sent_ts_ms = msg.get("sent_ts_ms")
                    latency_str = (
                        f"{max(0.0, recv_ts_ms - float(sent_ts_ms)):.2f} ms"
                        if isinstance(sent_ts_ms, (int, float))
                        else "N/A"
                    )
                    self.pump_state = new_state
                    print(
                        f"[WS-PUSH] Terima ACTUATOR_CMD cmd_id={cmd_id} "
                        f"pump={self.pump_state} source={source} one_way_latency={latency_str}"
                    )
                    ack = {
                        "type": "ACK",
                        "cmd_id": cmd_id,
                        "node_id": self.node_id,
                        "pump_state": self.pump_state,
                        "source": source,
                    }
                    await ws.send(json.dumps(ack, separators=(",", ":")))
                    print(f"[WS-ACK ] Kirim ACK cmd_id={cmd_id} pump={self.pump_state}")
        except websockets.ConnectionClosed:
            pass

    async def _send_telemetry_loop(
        self,
        ws: websockets.ClientConnection,
        http_client: httpx.AsyncClient,
    ) -> None:
        start_time = time.monotonic()
        while not self.stop_event.is_set():
            if self.duration > 0 and (time.monotonic() - start_time) >= self.duration:
                self.stop_event.set()
                break

            self.seq += 1
            payload = self._sample_sensors(self.seq)
            body_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")

            if self.seq % 2 == 1:
                resp = await http_client.post(
                    self.http_url,
                    content=body_bytes,
                    headers={"Content-Type": "application/json"},
                )
                resp_json = resp.json()
                desired = resp_json.get("desired_pump_state", self.pump_state)
                print(
                    f"[HTTP POST #{self.seq:02d}] Status={resp.status_code} "
                    f"Payload={len(body_bytes)} B water={payload['water_level_cm']}cm "
                    f"desired_pump={desired}"
                )
            else:
                await ws.send(body_bytes.decode("utf-8"))
                print(
                    f"[WS SEND   #{self.seq:02d}] Frame=TEXT Payload={len(body_bytes)} B "
                    f"water={payload['water_level_cm']}cm pump={self.pump_state}"
                )

            try:
                await asyncio.wait_for(self.stop_event.wait(), timeout=self.interval)
            except TimeoutError:
                pass

    async def run(self) -> None:
        print(f"Menghubungkan simulator node '{self.node_id}' ke {self.ws_url} ...")
        async with (
            httpx.AsyncClient(timeout=3.0) as http_client,
            websockets.connect(self.ws_url, compression=None) as ws,
        ):
                print(
                    f"Terhubung! Memulai telemetri hibrida selama "
                    f"{'tak terbatas' if self.duration <= 0 else f'{self.duration:.0f}s'} "
                    f"(seq ganjil=HTTP POST, seq genap=WebSocket)."
                )
                recv_task = asyncio.create_task(self._receive_commands(ws))
                send_task = asyncio.create_task(self._send_telemetry_loop(ws, http_client))
                await send_task
                recv_task.cancel()
                try:
                    await recv_task
                except asyncio.CancelledError:
                    pass
        print("Simulasi selesai.")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Simulator Klien ESP32 Hibrida HTTP/REST + WebSocket")
    parser.add_argument("--host", default="127.0.0.1", help="Host server FastAPI (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Port server FastAPI (default: 8000)")
    parser.add_argument("--node-id", default="esp32-bengkulu-01", help="ID perangkat (default: esp32-bengkulu-01)")
    parser.add_argument("--interval", type=float, default=1.5, help="Interval kirim telemetri dalam detik")
    parser.add_argument(
        "--duration",
        type=float,
        default=30.0,
        help="Durasi simulasi dalam detik (0 = berjalan terus hingga Ctrl+C)",
    )
    parser.add_argument(
        "--flood-at-seq",
        type=int,
        default=None,
        help="Nomor seq untuk menyimulasikan banjir >= 150 cm (uji C6 AUTO_FLOOD_GUARD)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    client = SimulatedESP32(
        host=args.host,
        port=args.port,
        node_id=args.node_id,
        interval=args.interval,
        duration=args.duration,
        flood_at_seq=args.flood_at_seq,
    )
    try:
        asyncio.run(client.run())
    except KeyboardInterrupt:
        print("\nDihentikan oleh pengguna.")


if __name__ == "__main__":
    main()
