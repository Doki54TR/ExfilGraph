"""Bir iç cihazın senaryosunu çalıştırır ve her bağlantı için gerçek etiketi kaydeder.

Aktarılan içerik her zaman os.urandom çıktısıdır; gerçek dosya okunmaz.
"""
import asyncio
import base64
import json
import os
import random
import ssl
import sys

from aioquic.asyncio import QuicConnectionProtocol, connect
from aioquic.quic.configuration import QuicConfiguration
from aioquic.quic.events import StreamDataReceived

from ortak import DNS_LABEL_MAX, HEADER, now, require_lab


def pick(rng, spec):
    """Sayı ya da [alt, üst] aralığı."""
    return rng.uniform(*spec) if isinstance(spec, list) else spec


def dns_query(rng, payload: bytes | None) -> bytes:
    """payload varsa QNAME içine kodlar (tünel), yoksa sıradan bir ad sorgular."""
    if payload is None:
        labels = [b"www", b"a" * rng.randint(4, 18), b"example"]
    else:
        text = base64.b32encode(payload).rstrip(b"=")
        labels = [text[i:i + DNS_LABEL_MAX] for i in range(0, len(text), DNS_LABEL_MAX)] + [b"x", b"test"]
    qname = b"".join(bytes([len(x)]) + x for x in labels) + b"\x00"
    if len(qname) > 255:
        raise ValueError(f"QNAME {len(qname)} sekizlik; RFC 1035 sınırı 255")
    return os.urandom(2) + b"\x01\x00\x00\x01" + b"\x00" * 6 + qname + b"\x00\x10\x00\x01"


class TlsChannel:
    def __init__(self, doh, rng):
        self.doh, self.rng = doh, rng

    async def open(self, host):
        ctx = ssl.create_default_context()
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE  # özimzalı laboratuvar sertifikası
        ctx.minimum_version = ssl.TLSVersion.TLSv1_3
        self.r, self.w = await asyncio.open_connection(host, 443, ssl=ctx, server_hostname="lab.test")
        return self.w.get_extra_info("sockname")[1]

    async def exchange(self, up, down, tunnel):
        if self.doh:
            query = dns_query(self.rng, os.urandom(up) if tunnel else None)
            self.w.write(b"POST /dns-query HTTP/1.1\r\nhost: lab.test\r\ncontent-type: application/dns-message\r\n"
                         b"content-length: %d\r\n\r\n" % len(query) + query)
            head = await self.r.readuntil(b"\r\n\r\n")
            await self.r.readexactly(int(head.split(b"content-length: ")[1].split(b"\r\n")[0]))
        else:
            self.w.write(HEADER.pack(up, down) + os.urandom(up))
            await self.w.drain()
            await self.r.readexactly(down)

    async def close(self):
        self.w.close()


class QuicClient(QuicConnectionProtocol):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.done = {}

    def quic_event_received(self, event):
        if isinstance(event, StreamDataReceived) and event.end_stream:
            self.done[event.stream_id].set_result(None)


class QuicChannel:
    async def open(self, host):
        conf = QuicConfiguration(is_client=True, alpn_protocols=["h3"], verify_mode=ssl.CERT_NONE,
                                 idle_timeout=3600)
        self.cm = connect(host, 443, configuration=conf, create_protocol=QuicClient)
        self.p = await self.cm.__aenter__()
        return self.p._transport.get_extra_info("sockname")[1]

    async def exchange(self, up, down, tunnel):
        sid = self.p._quic.get_next_available_stream_id()
        self.p.done[sid] = asyncio.get_running_loop().create_future()
        self.p._quic.send_stream_data(sid, HEADER.pack(up, down) + os.urandom(up), end_stream=True)
        self.p.transmit()
        await self.p.done[sid]

    async def close(self):
        await self.cm.__aexit__(None, None, None)


def gap(rng, act):
    """Sonraki gönderime kadar bekleme. `sigma` varsa ortalaması `aralik_s` olan log-normal (en çok 5 katı)."""
    if "sigma" in act:
        s = act["sigma"]
        return min(act["aralik_s"] * rng.lognormvariate(-s * s / 2, s), 5 * act["aralik_s"])
    return act["aralik_s"] * (1 + rng.uniform(-1, 1) * act.get("jitter", 0))


class SharedDoh:
    """Cihazın ortak DoH bağlantısı: meşru sorgular da tünel de aynı TLS oturumundan geçer."""

    def __init__(self, me, conf, log, seed):
        self.me, self.conf, self.log, self.rng = me, conf, log, random.Random(seed)
        self.lock, self.channel = asyncio.Lock(), None  # HTTP/1.1: aynı anda tek istek

    async def query(self, host, up, label):
        async with self.lock:
            if self.channel is None:
                self.channel = TlsChannel(True, self.rng)
                self.rec = {"src_ip": self.me, "dst_ip": require_lab(host), "dst_port": 443, "proto": 6, "kanal": "doh",
                            "etiket": "benign_doh", "t0": now(), "uygulama_up": 0, "istek": 0, "sorgular": []}
                self.rec["src_port"] = await self.channel.open(host)
                self.expires = now() + pick(self.rng, self.conf["en_uzun_s"])
            if host != self.rec["dst_ip"]:
                raise ValueError("Ortak bağlantının tek çözümleyicisi olur")
            self.rec["sorgular"].append([now(), label])
            await self.channel.exchange(up, 0, label.startswith("exfil"))
            self.rec["uygulama_up"] += up
            self.rec["istek"] += 1
            self.used = now()
            if self.used >= self.expires:
                await self._close()

    async def _close(self):
        await self.channel.close()
        self.channel = None
        self.log.write(json.dumps(self.rec | {"t1": now()}) + "\n")
        self.log.flush()

    async def close_when_idle(self):
        while True:
            await asyncio.sleep(0.5)
            async with self.lock:
                if self.channel and now() - self.used >= self.conf["bosta_kapat_s"]:
                    await self._close()

    async def finish(self):
        async with self.lock:
            if self.channel:
                await self._close()


async def shared_activity(hub, act, start, run_end, seed):
    """`activity` ile aynı zamanlama, ama bağlantıyı etkinlik değil cihaz yönetir."""
    rng = random.Random(seed)
    deadline = min(run_end, start + act.get("bitis_s", float("inf")))
    await asyncio.sleep(pick(rng, act.get("gecikme_s", 0)))
    while now() < deadline:
        for _ in range(int(pick(rng, act["istek_sayisi"]))):
            await hub.query(rng.choice(act["hedefler"]), int(pick(rng, act["up"])), act["etiket"])
            wait = gap(rng, act)
            if now() + wait >= deadline:
                return
            await asyncio.sleep(wait)
        pause = pick(rng, act.get("oturum_arasi_s", 1))
        if now() + pause >= deadline:
            return
        await asyncio.sleep(pause)


async def activity(me, act, start, run_end, log, seed):
    rng = random.Random(seed)
    deadline = min(run_end, start + act.get("bitis_s", float("inf")))
    await asyncio.sleep(pick(rng, act.get("gecikme_s", 0)))
    kind, label = act["kanal"], act["etiket"]
    while now() < deadline:
        host = require_lab(rng.choice(act["hedefler"]))
        channel = QuicChannel() if kind == "quic" else TlsChannel(kind == "doh", rng)
        rec = {"src_ip": me, "dst_ip": host, "dst_port": 443, "proto": 17 if kind == "quic" else 6,
               "kanal": kind, "etiket": label, "t0": now(), "uygulama_up": 0, "istek": 0}
        rec["src_port"] = await channel.open(host)
        try:
            for _ in range(int(pick(rng, act["istek_sayisi"]))):
                up = int(pick(rng, act["up"])) + int(rng.uniform(0, act.get("dolgu", 0)))
                await channel.exchange(up, int(pick(rng, act["down"])), label.startswith("exfil"))
                rec["uygulama_up"] += up
                rec["istek"] += 1
                wait = gap(rng, act)
                if now() + wait >= deadline:
                    return  # süre doldu: yeni oturum açma
                await asyncio.sleep(wait)
        finally:
            await channel.close()
            rec["t1"] = now()
            log.write(json.dumps(rec) + "\n")
            log.flush()
        pause = pick(rng, act.get("oturum_arasi_s", 1))
        if now() + pause >= deadline:
            return
        await asyncio.sleep(pause)


async def main(config, name, out):
    with open(config, encoding="utf-8") as handle:
        conf = json.load(handle)
    host = conf["cihazlar"][name]
    asyncio.get_running_loop().time = now  # beklemeler de ortak saate göre ölçülür
    start = now()
    with open(out, "w", encoding="utf-8") as log:
        end, seed = start + conf["sure_s"], f"{conf['tohum']}-{name}"
        hub = SharedDoh(host["ip"], host.get("ortak_doh"), log, f"{seed}-doh")
        closer = asyncio.create_task(hub.close_when_idle())
        await asyncio.gather(*(shared_activity(hub, act, start, end, f"{seed}-{i}") if act.get("ortak")
                               else activity(host["ip"], act, start, end, log, f"{seed}-{i}")
                               for i, act in enumerate(host["etkinlik"])))
        await hub.finish()
        closer.cancel()


if __name__ == "__main__":
    asyncio.run(main(*sys.argv[1:4]))
