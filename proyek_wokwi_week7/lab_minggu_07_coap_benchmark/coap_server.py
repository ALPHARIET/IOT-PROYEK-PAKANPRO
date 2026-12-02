"""Server CoAP Lab-5 (RFC 7252): sensor air + Observe, sirene, dan baterai (C6)."""
import argparse
import asyncio
import json
import random

import aiocoap
import aiocoap.resource as resource

JSON = 50  # kode Content-Format untuk application/json


def balas(code, isi: dict) -> aiocoap.Message:
    return aiocoap.Message(code=code, payload=json.dumps(isi, separators=(",", ":")).encode(),
                           content_format=JSON)


class WaterLevelResource(resource.ObservableResource):
    def __init__(self) -> None:
        super().__init__()
        self.seq = 0
        self.water_cm = 120.0

    def get_link_description(self) -> dict[str, str]:
        return {"title": "Water Sensor", "rt": "unib.sensor.water", "obs": "", "ct": "50"}

    async def periodic_notify(self) -> None:
        while True:
            await asyncio.sleep(3.0)
            self.seq += 1
            self.water_cm = round(115.0 + random.uniform(0.0, 55.0), 1)
            self.updated_state()  # kirim notifikasi ke semua observer (RFC 7641)

    def _build_payload(self) -> bytes:
        return json.dumps({"seq": self.seq, "water_cm": self.water_cm},
                          separators=(",", ":")).encode()

    async def render_get(self, request: aiocoap.Message) -> aiocoap.Message:
        return aiocoap.Message(code=aiocoap.CONTENT, payload=self._build_payload(),
                               content_format=JSON)

    async def render_post(self, request: aiocoap.Message) -> aiocoap.Message:
        return aiocoap.Message(code=aiocoap.CREATED, payload=b'{"ok":true}', content_format=JSON)


class SirenResource(resource.Resource):
    def __init__(self) -> None:
        super().__init__()
        self.state = "OFF"

    def get_link_description(self) -> dict[str, str]:
        return {"title": "Siren Actuator", "rt": "unib.actuator.siren", "ct": "50"}

    async def render_get(self, request: aiocoap.Message) -> aiocoap.Message:
        return balas(aiocoap.CONTENT, {"siren": self.state})

    async def render_put(self, request: aiocoap.Message) -> aiocoap.Message:
        nilai = request.payload.decode("utf-8", "replace").strip().upper()
        if nilai not in ("ON", "OFF"):
            return balas(aiocoap.BAD_REQUEST, {"error": "pakai ON atau OFF"})
        self.state = nilai
        return balas(aiocoap.CHANGED, {"siren": self.state})


class BatteryResource(resource.Resource):
    """C6: GET membaca baterai, PUT mengubah ambang baterai lemah (low_batt_v)."""
    V_KOSONG, V_PENUH = 3.0, 4.2

    def __init__(self) -> None:
        super().__init__()
        self.battery_v = 3.72
        self.low_batt_v = 3.4

    def get_link_description(self) -> dict[str, str]:
        return {"title": "Battery Sensor", "rt": "unib.sensor.battery", "ct": "50"}

    def _status(self) -> dict:
        pct = (self.battery_v - self.V_KOSONG) / (self.V_PENUH - self.V_KOSONG) * 100
        return {"battery_v": self.battery_v, "battery_pct": round(pct, 1),
                "low_batt_v": self.low_batt_v, "low": self.battery_v < self.low_batt_v}

    async def render_get(self, request: aiocoap.Message) -> aiocoap.Message:
        return balas(aiocoap.CONTENT, self._status())

    async def render_put(self, request: aiocoap.Message) -> aiocoap.Message:
        try:
            nilai = float(json.loads(request.payload)["low_batt_v"])
        except (ValueError, KeyError, TypeError):
            return balas(aiocoap.BAD_REQUEST, {"error": "kirim JSON berisi low_batt_v"})
        if not self.V_KOSONG <= nilai <= self.V_PENUH:
            return balas(aiocoap.BAD_REQUEST, {"error": "low_batt_v harus 3.0 sampai 4.2"})
        self.low_batt_v = nilai
        return balas(aiocoap.CHANGED, self._status())


async def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bind", default="", help="kosong = semua alamat; di Windows isi 127.0.0.1")
    p.add_argument("--port", type=int, default=5683)
    a = p.parse_args()

    site = resource.Site()
    site.add_resource([".well-known", "core"],
                      resource.WKCResource(site.get_resources_as_linkheader, impl_info=None))
    air = WaterLevelResource()
    site.add_resource(["sensor", "water"], air)
    site.add_resource(["sensor", "battery"], BatteryResource())
    site.add_resource(["actuator", "siren"], SirenResource())

    await aiocoap.Context.create_server_context(site, bind=(a.bind or "::", a.port))
    print(f"CoAP server siap di UDP port {a.port}", flush=True)
    await air.periodic_notify()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
