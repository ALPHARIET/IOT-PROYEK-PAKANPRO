from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx
import websockets

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from simulated_esp32_client import SimulatedESP32

WS_MAGIC_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def parse_ws_frames(stream: bytearray) -> list[dict[str, Any]]:
    """Parse RFC 6455 frames from a raw TCP byte buffer (in-place)."""
    frames: list[dict[str, Any]] = []
    while len(stream) >= 2:
        b1, b2 = stream[0], stream[1]
        fin = bool(b1 & 0x80)
        opcode = b1 & 0x0F
        masked = bool(b2 & 0x80)
        length = b2 & 0x7F
        offset = 2

        if length == 126:
            if len(stream) < offset + 2:
                break
            length = int.from_bytes(stream[offset : offset + 2], "big")
            offset += 2
        elif length == 127:
            if len(stream) < offset + 8:
                break
            length = int.from_bytes(stream[offset : offset + 8], "big")
            offset += 8

        mask_key = b""
        if masked:
            if len(stream) < offset + 4:
                break
            mask_key = bytes(stream[offset : offset + 4])
            offset += 4

        if len(stream) < offset + length:
            break

        raw_payload = bytes(stream[offset : offset + length])
        total_frame_len = offset + length
        del stream[:total_frame_len]

        if masked:
            unmasked = bytes(raw_payload[i] ^ mask_key[i % 4] for i in range(length))
        else:
            unmasked = raw_payload

        text = ""
        if opcode == 0x1:
            text = unmasked.decode("utf-8", errors="replace")

        frames.append(
            {
                "fin": fin,
                "opcode": opcode,
                "masked": masked,
                "header_bytes": offset,
                "payload_bytes": length,
                "total_ws_frame_bytes": total_frame_len,
                "mask_key_hex": mask_key.hex() if masked else None,
                "text": text,
            }
        )
    return frames


class LoopbackTapProxy:
    """Transparent TCP loopback proxy recording raw HTTP & WebSocket wire bytes."""

    def __init__(self, target_host: str, target_port: int) -> None:
        self.target_host = target_host
        self.target_port = target_port
        self.proxy_port = find_free_port()
        self.server: asyncio.AbstractServer | None = None
        self.http_requests: list[dict[str, Any]] = []
        self.ws_handshake_req: str = ""
        self.ws_handshake_resp: str = ""
        self.ws_c2s_frames: list[dict[str, Any]] = []
        self.ws_s2c_frames: list[dict[str, Any]] = []

    async def _handle_conn(
        self, client_reader: asyncio.StreamReader, client_writer: asyncio.StreamWriter
    ) -> None:
        server_reader, server_writer = await asyncio.open_connection(
            self.target_host, self.target_port
        )

        is_ws_conn = False
        c2s_buf = bytearray()
        s2c_buf = bytearray()
        c2s_upgraded = False
        s2c_upgraded = False

        async def pipe_c2s() -> None:
            nonlocal is_ws_conn, c2s_upgraded
            try:
                while chunk := await client_reader.read(65536):
                    server_writer.write(chunk)
                    await server_writer.drain()

                    if c2s_upgraded:
                        c2s_buf.extend(chunk)
                        self.ws_c2s_frames.extend(parse_ws_frames(c2s_buf))
                        continue

                    c2s_buf.extend(chunk)
                    if b"Upgrade: websocket" in c2s_buf or b"upgrade: websocket" in c2s_buf:
                        is_ws_conn = True
                        if b"\r\n\r\n" in c2s_buf:
                            hdr_end = c2s_buf.index(b"\r\n\r\n") + 4
                            self.ws_handshake_req = bytes(c2s_buf[:hdr_end]).decode("latin1")
                            del c2s_buf[:hdr_end]
                            c2s_upgraded = True
                            if c2s_buf:
                                self.ws_c2s_frames.extend(parse_ws_frames(c2s_buf))
                    else:
                        while b"\r\n\r\n" in c2s_buf:
                            hdr_end = c2s_buf.index(b"\r\n\r\n") + 4
                            headers_raw = bytes(c2s_buf[:hdr_end]).decode("latin1")
                            content_len = 0
                            for line in headers_raw.split("\r\n"):
                                if line.lower().startswith("content-length:"):
                                    content_len = int(line.split(":", 1)[1].strip())
                            if len(c2s_buf) < hdr_end + content_len:
                                break
                            body_bytes = bytes(c2s_buf[hdr_end : hdr_end + content_len])
                            total_len = hdr_end + content_len
                            del c2s_buf[:total_len]
                            if headers_raw.startswith("POST /api/v1/telemetry"):
                                self.http_requests.append(
                                    {
                                        "header_bytes": hdr_end,
                                        "payload_bytes": len(body_bytes),
                                        "total_http_bytes": total_len,
                                        "body": body_bytes.decode("utf-8"),
                                        "first_line": headers_raw.split("\r\n")[0],
                                    }
                                )
            except Exception:
                pass
            finally:
                try:
                    server_writer.close()
                except Exception:
                    pass

        async def pipe_s2c() -> None:
            nonlocal s2c_upgraded
            try:
                while chunk := await server_reader.read(65536):
                    client_writer.write(chunk)
                    await client_writer.drain()

                    if s2c_upgraded:
                        s2c_buf.extend(chunk)
                        self.ws_s2c_frames.extend(parse_ws_frames(s2c_buf))
                        continue

                    if is_ws_conn:
                        s2c_buf.extend(chunk)
                        if b"\r\n\r\n" in s2c_buf:
                            hdr_end = s2c_buf.index(b"\r\n\r\n") + 4
                            self.ws_handshake_resp = bytes(s2c_buf[:hdr_end]).decode("latin1")
                            del s2c_buf[:hdr_end]
                            s2c_upgraded = True
                            if s2c_buf:
                                self.ws_s2c_frames.extend(parse_ws_frames(s2c_buf))
            except Exception:
                pass
            finally:
                try:
                    client_writer.close()
                except Exception:
                    pass

        await asyncio.gather(pipe_c2s(), pipe_s2c())

    async def start(self) -> None:
        self.server = await asyncio.start_server(self._handle_conn, "127.0.0.1", self.proxy_port)

    async def stop(self) -> None:
        if self.server:
            self.server.close()
            await self.server.wait_closed()


async def wait_server_ready(base_url: str) -> None:
    async with httpx.AsyncClient(timeout=1.0) as client:
        for _ in range(40):
            try:
                r = await client.get(f"{base_url}/health")
                if r.status_code == 200:
                    return
            except Exception:
                pass
            await asyncio.sleep(0.25)
    raise RuntimeError("Uvicorn server did not become ready in time")


async def run_experiment() -> dict[str, Any]:
    backend_port = find_free_port()
    base_url = f"http://127.0.0.1:{backend_port}"
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(backend_port),
        ],
        cwd=str(ROOT_DIR / "backend"),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    proxy = LoopbackTapProxy("127.0.0.1", backend_port)
    await proxy.start()

    try:
        await wait_server_ready(base_url)

        # 1. Uji Swagger / REST valid (201) vs anomali Pydantic (422)
        async with httpx.AsyncClient(timeout=3.0) as client:
            r_valid = await client.post(
                f"{base_url}/api/v1/telemetry",
                json={
                    "node_id": "esp32-bengkulu-01",
                    "seq": 0,
                    "temp_c": 29.4,
                    "hum_pct": 74.0,
                    "water_level_cm": 82.0,
                    "pump_state": "OFF",
                },
            )
            r_invalid = await client.post(
                f"{base_url}/api/v1/telemetry",
                json={
                    "node_id": "esp32-bengkulu-01",
                    "seq": 0,
                    "temp_c": -99.0,
                    "hum_pct": 74.0,
                    "water_level_cm": 82.0,
                    "pump_state": "OFF",
                },
            )

        # 2. Jalankan SimulatedESP32 melewati LoopbackTapProxy + dashboard push test
        dash_events: list[dict[str, Any]] = []
        push_rtts: list[dict[str, Any]] = []

        async def dashboard_driver() -> None:
            async with websockets.connect(f"ws://127.0.0.1:{backend_port}/ws/dashboard") as dws:
                async def listener() -> None:
                    try:
                        async for raw in dws:
                            msg = json.loads(raw)
                            dash_events.append(msg)
                            if msg.get("type") == "ACK":
                                push_rtts.append(msg["data"])
                    except websockets.ConnectionClosed:
                        pass

                listen_task = asyncio.create_task(listener())
                await asyncio.sleep(2.5)
                await dws.send(
                    json.dumps(
                        {
                            "type": "PUMP_CMD",
                            "cmd_id": "exp-on-1",
                            "node_id": "esp32-bengkulu-01",
                            "pump_state": "ON",
                            "client_ts_ms": time.time() * 1000.0,
                        }
                    )
                )
                await asyncio.sleep(2.5)
                await dws.send(
                    json.dumps(
                        {
                            "type": "PUMP_CMD",
                            "cmd_id": "exp-off-1",
                            "node_id": "esp32-bengkulu-01",
                            "pump_state": "OFF",
                            "client_ts_ms": time.time() * 1000.0,
                        }
                    )
                )
                await asyncio.sleep(4.0)
                listen_task.cancel()
                try:
                    await listen_task
                except asyncio.CancelledError:
                    pass

        sim = SimulatedESP32(
            host="127.0.0.1",
            port=proxy.proxy_port,
            node_id="esp32-bengkulu-01",
            interval=1.0,
            duration=8.5,
            flood_at_seq=7,
        )
        await asyncio.gather(sim.run(), dashboard_driver())

        # 3. Query /latest dan /api/v1/stats (C6)
        async with httpx.AsyncClient(timeout=3.0) as client:
            r_latest = await client.get(f"{base_url}/latest")
            r_stats = await client.get(f"{base_url}/api/v1/stats")

        # Parse Sec-WebSocket-Key and Sec-WebSocket-Accept verification
        sec_key = ""
        sec_accept = ""
        for line in proxy.ws_handshake_req.split("\r\n"):
            if line.lower().startswith("sec-websocket-key:"):
                sec_key = line.split(":", 1)[1].strip()
        for line in proxy.ws_handshake_resp.split("\r\n"):
            if line.lower().startswith("sec-websocket-accept:"):
                sec_accept = line.split(":", 1)[1].strip()
        expected_accept = base64.b64encode(
            hashlib.sha1((sec_key + WS_MAGIC_GUID).encode("ascii")).digest()
        ).decode("ascii")

        return {
            "rest_tests": {
                "valid_status": r_valid.status_code,
                "valid_body": r_valid.json(),
                "invalid_status": r_invalid.status_code,
                "invalid_body": r_invalid.json(),
                "latest": r_latest.json(),
                "stats": r_stats.json(),
            },
            "handshake": {
                "request": proxy.ws_handshake_req.strip(),
                "response": proxy.ws_handshake_resp.strip(),
                "sec_websocket_key": sec_key,
                "sec_websocket_accept": sec_accept,
                "computed_accept": expected_accept,
                "accept_matches_rfc6455": sec_accept == expected_accept,
            },
            "wire_measurements": {
                "http_post_samples": proxy.http_requests,
                "ws_c2s_frames": proxy.ws_c2s_frames,
                "ws_s2c_frames": proxy.ws_s2c_frames,
                "push_acks": push_rtts,
            },
        }
    finally:
        await proxy.stop()
        proc.terminate()
        proc.wait(timeout=5)


def main() -> None:
    report = asyncio.run(run_experiment())
    out_path = ROOT_DIR / "scripts" / "live_measurement_result.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Hasil pengukuran tersimpan di {out_path}")

    http_sample = report["wire_measurements"]["http_post_samples"][0]
    ws_telem = next(
        f for f in report["wire_measurements"]["ws_c2s_frames"] if '"seq":2' in f["text"]
    )
    ws_s2c = report["wire_measurements"]["ws_s2c_frames"][0]

    print("\n=== RINGKASAN WIRE MEASUREMENT ===")
    print(
        f"HTTP POST  -> Payload={http_sample['payload_bytes']} B | "
        f"HTTP Header={http_sample['header_bytes']} B | "
        f"Total TCP Payload={http_sample['total_http_bytes']} B | "
        f"Total Npcap Loopback (+44 B)={http_sample['total_http_bytes'] + 44} B"
    )
    print(
        f"WS C->S    -> Payload={ws_telem['payload_bytes']} B | "
        f"WS Header+Mask={ws_telem['header_bytes']} B | "
        f"Total WS Frame={ws_telem['total_ws_frame_bytes']} B | "
        f"Mask={ws_telem['masked']} | "
        f"Total Npcap Loopback (+44 B)={ws_telem['total_ws_frame_bytes'] + 44} B"
    )
    print(
        f"WS S->C    -> Payload={ws_s2c['payload_bytes']} B | "
        f"WS Header={ws_s2c['header_bytes']} B | "
        f"Mask={ws_s2c['masked']} | "
        f"Text={ws_s2c['text']}"
    )
    print(f"Handshake RFC6455 valid: {report['handshake']['accept_matches_rfc6455']}")
    print(f"Push ACKs: {report['wire_measurements']['push_acks']}")
    print(f"C6 /api/v1/stats: {report['rest_tests']['stats']}")


if __name__ == "__main__":
    main()
