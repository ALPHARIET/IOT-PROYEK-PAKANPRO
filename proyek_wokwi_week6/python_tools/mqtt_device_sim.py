#!/usr/bin/env python3
"""Publish sample device telemetry and optionally simulate an abrupt crash."""

import argparse
import json
import os
import sys
import time

import paho.mqtt.client as mqtt


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--group-id", default="kelompok-01")
    parser.add_argument("--node-id", default="python-sim-01")
    parser.add_argument("--client-id", default="")
    parser.add_argument("--topic", default="")
    parser.add_argument("--qos", type=int, choices=range(3), default=0)
    parser.add_argument("--keepalive", type=int, default=10)
    parser.add_argument("--interval", type=float, default=2.0)
    parser.add_argument("--count", type=int, default=0, help="0 means publish until stopped")
    parser.add_argument("--retain", action="store_true")
    parser.add_argument(
        "--crash-after",
        type=float,
        default=0,
        metavar="SECONDS",
        help="exit without MQTT DISCONNECT after this many seconds",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.keepalive <= 0 or args.interval < 0 or args.count < 0:
        print("keepalive must be positive; interval/count cannot be negative", file=sys.stderr)
        return 2

    root = f"unib/{args.group_id}/{args.node_id}"
    topic = args.topic or f"{root}/telemetry"
    topic_status = f"{root}/status"
    client_id = args.client_id or f"unib-{args.group_id}-{args.node_id}"
    will_payload = json.dumps(
        {
            "node_id": args.node_id,
            "status": "offline",
            "reason": "lwt_unexpected_disconnect",
        },
        separators=(",", ":"),
    )

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=client_id,
        clean_session=True,
        protocol=mqtt.MQTTv311,
    )
    client.will_set(topic_status, payload=will_payload, qos=1, retain=True)

    try:
        client.connect(args.host, args.port, keepalive=args.keepalive)
    except OSError as exc:
        print(f"Gagal terhubung ke broker: {exc}", file=sys.stderr)
        return 1

    client.loop_start()
    started = time.monotonic()
    online = json.dumps(
        {"node_id": args.node_id, "status": "online"},
        separators=(",", ":"),
    )
    client.publish(topic_status, online, qos=1, retain=True).wait_for_publish(timeout=5)
    print(
        f"Terhubung ke {args.host}:{args.port}; topic={topic}; qos={args.qos}; "
        f"keepalive={args.keepalive}s",
        flush=True,
    )

    sent = 0
    try:
        while args.count == 0 or sent < args.count:
            if args.crash_after and time.monotonic() - started >= args.crash_after:
                print(
                    f"Simulasi crash setelah {args.crash_after:g}s tanpa DISCONNECT",
                    flush=True,
                )
                sys.stdout.flush()
                sys.stderr.flush()
                os._exit(1)

            payload = json.dumps(
                {
                    "node_id": args.node_id,
                    "sequence": sent + 1,
                    "temperature_c": 24.5,
                    "air_humidity_pct": 60.0,
                    "soil_moisture_pct": 42.0,
                },
                separators=(",", ":"),
            )
            info = client.publish(topic, payload, qos=args.qos, retain=args.retain)
            info.wait_for_publish(timeout=10)
            if info.rc != mqtt.MQTT_ERR_SUCCESS:
                raise RuntimeError(f"publish gagal dengan kode {info.rc}")
            sent += 1
            print(f"Pesan {sent} terkirim qos={args.qos} retain={args.retain}", flush=True)

            if args.count == 0 or sent < args.count:
                time.sleep(args.interval)

        if args.crash_after:
            while time.monotonic() - started < args.crash_after:
                time.sleep(min(0.25, args.crash_after - (time.monotonic() - started)))
            print(
                f"Simulasi crash setelah {args.crash_after:g}s tanpa DISCONNECT",
                flush=True,
            )
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(1)
    except KeyboardInterrupt:
        print("\nPenghentian sopan; mengirim DISCONNECT (LWT tidak diterbitkan).")
    except (RuntimeError, ValueError) as exc:
        print(f"Kesalahan saat publish: {exc}", file=sys.stderr)
        client.disconnect()
        client.loop_stop()
        return 1

    client.disconnect()
    client.loop_stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
