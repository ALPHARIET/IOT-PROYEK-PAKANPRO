#!/usr/bin/env python3
"""MQTT subscriber that displays retained messages and persistent-session state."""

import argparse
import sys

import paho.mqtt.client as mqtt


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--topic", default="unib/+/+/+")
    parser.add_argument("--qos", type=int, choices=range(3), default=1)
    parser.add_argument("--persistent", action="store_true")
    parser.add_argument("--client-id", default="minggu6-monitor")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.persistent and not args.client_id:
        print("--persistent requires a stable --client-id", file=sys.stderr)
        return 2

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=args.client_id,
        clean_session=not args.persistent,
        protocol=mqtt.MQTTv311,
    )

    def on_connect(client, userdata, flags, reason_code, properties):
        print(
            f"Terhubung: reason={reason_code}, "
            f"session_present={flags.session_present}"
        )
        if reason_code == 0:
            result, _ = client.subscribe(args.topic, qos=args.qos)
            if result != mqtt.MQTT_ERR_SUCCESS:
                print(f"Gagal subscribe ke {args.topic}: {result}", file=sys.stderr)

    def on_message(client, userdata, message):
        retained = " [RETAINED]" if message.retain else ""
        payload = message.payload.decode("utf-8", errors="replace")
        print(
            f"{message.topic} qos={message.qos}{retained}: {payload}",
            flush=True,
        )

    client.on_connect = on_connect
    client.on_message = on_message

    try:
        client.connect(args.host, args.port, keepalive=30)
        print(
            f"Monitoring {args.host}:{args.port} topic={args.topic} "
            f"qos={args.qos} persistent={args.persistent}"
        )
        client.loop_forever()
    except KeyboardInterrupt:
        print("\nSubscriber dihentikan.")
    except OSError as exc:
        print(f"Gagal terhubung ke broker: {exc}", file=sys.stderr)
        return 1
    finally:
        client.disconnect()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
