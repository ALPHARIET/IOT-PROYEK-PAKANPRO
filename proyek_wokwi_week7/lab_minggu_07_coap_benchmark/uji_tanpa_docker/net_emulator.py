"""Pengganti tc netem untuk laptop tanpa Docker.

Program perantara antara klien dan server. Sama seperti netem pada eth0 klien,
hanya arah klien ke server yang ditunda dan dibuang.
  UDP : paket benar-benar ditunda dan dibuang.
  TCP : perantara tidak bisa membuang segmen TCP, jadi kehilangan ditiru sebagai
        waktu kirim ulang: SYN 1 s lalu berlipat dua; data RTT + 200 ms lalu
        berlipat dua. Data tetap tiba berurutan.
"""
import argparse
import asyncio
import random


class Jaringan:
    def __init__(self, delay: float, jitter: float, loss: float, seed: int) -> None:
        self.delay, self.jitter, self.loss = delay / 1000, jitter / 1000, loss / 100
        self.acak = random.Random(seed)

    def tunda(self) -> float:
        return max(0.0, self.delay + self.acak.uniform(-self.jitter, self.jitter))

    def hilang(self) -> bool:
        return self.acak.random() < self.loss

    def tcp(self, rto: float) -> float:
        total = self.tunda()
        while self.hilang():
            total += rto
            rto *= 2
        return total


async def tcp_proxy(net: Jaringan, lokal: int, tujuan: int) -> None:
    async def layani(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        loop = asyncio.get_running_loop()
        buka = loop.time() + net.tcp(1.0)  # SYN
        antre: asyncio.Queue = asyncio.Queue()

        async def baca() -> None:
            akhir = buka
            while True:
                data = await r.read(4096)
                akhir = max(akhir, max(buka, loop.time()) + net.tcp(net.delay + 0.2))
                await antre.put((akhir, data))
                if not data:
                    return

        async def kirim() -> None:
            await asyncio.sleep(max(0, buka - loop.time()))
            sr, sw = await asyncio.open_connection("127.0.0.1", tujuan)

            async def balik() -> None:
                while data := await sr.read(4096):
                    w.write(data)
                    await w.drain()
                w.close()

            tugas = asyncio.create_task(balik())
            try:
                while True:
                    kapan, data = await antre.get()
                    if (sisa := kapan - loop.time()) > 0:
                        await asyncio.sleep(sisa)
                    if not data:
                        break
                    sw.write(data)
                    await sw.drain()
            finally:
                tugas.cancel()
                sw.close()

        try:
            await asyncio.gather(baca(), kirim())
        except (ConnectionError, OSError):
            pass
        finally:
            w.close()

    await asyncio.start_server(layani, "127.0.0.1", lokal)


class UdpProxy(asyncio.DatagramProtocol):
    def __init__(self, net: Jaringan, tujuan: int) -> None:
        self.net, self.tujuan, self.hulu = net, tujuan, {}
        self.loop = asyncio.get_running_loop()

    def connection_made(self, transport) -> None:
        self.transport = transport

    def datagram_received(self, data: bytes, addr) -> None:
        if self.net.hilang():
            return
        self.loop.call_later(self.net.tunda(),
                             lambda: self.loop.create_task(self.teruskan(data, addr)))

    async def teruskan(self, data: bytes, addr) -> None:
        if addr not in self.hulu:
            luar = self

            class Balik(asyncio.DatagramProtocol):
                def datagram_received(self, d: bytes, _a) -> None:
                    luar.transport.sendto(d, addr)

            self.hulu[addr] = self.loop.create_task(self.loop.create_datagram_endpoint(
                Balik, remote_addr=("127.0.0.1", self.tujuan)))
        tr, _ = await self.hulu[addr]
        tr.sendto(data)


async def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--delay", type=float, default=0, help="ms")
    p.add_argument("--jitter", type=float, default=0, help="ms")
    p.add_argument("--loss", type=float, default=0, help="persen")
    p.add_argument("--seed", type=int, default=7)
    a = p.parse_args()
    net = Jaringan(a.delay, a.jitter, a.loss, a.seed)
    await tcp_proxy(net, 18000, 8000)
    await tcp_proxy(net, 11883, 1883)
    await asyncio.get_running_loop().create_datagram_endpoint(
        lambda: UdpProxy(net, 5683), local_addr=("127.0.0.1", 15683))
    print(f"emulator siap: delay={a.delay}+-{a.jitter} ms, loss={a.loss}%, seed={a.seed}", flush=True)
    await asyncio.Event().wait()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
