"""PCAP -> pencereye hizalı çift yönlü akış dilimleri.

Uzun oturumlar taban pencere sınırlarında dilimlenir; böylece saatlerce açık kalan bir
bağlantı tek bir zaman noktasına sıkışmaz. Yalnızca başlık bilgisi ve şifresiz el sıkışma
alanları okunur, uygulama verisi okunmaz.
"""
from __future__ import annotations

import gzip
import ipaddress
import socket
from pathlib import Path

import dpkt
import numpy as np
import pandas as pd

BASE_WINDOW_S = 300
BURST_GAP_S = 1.0


def _tls_version(payload: bytes) -> str | None:
    """ServerHello'dan seçilen TLS sürümünü okur (RFC 8446 4.1.3, 4.2.1)."""
    if len(payload) < 44 or payload[0] != 0x16 or payload[5] != 0x02:
        return None
    pos = 44 + payload[43] + 3  # session_id, cipher_suite, compression
    end = pos + 2 + int.from_bytes(payload[pos:pos + 2], "big")
    pos += 2
    while pos + 4 <= min(end, len(payload)):
        kind = int.from_bytes(payload[pos:pos + 2], "big")
        size = int.from_bytes(payload[pos + 2:pos + 4], "big")
        if kind == 43 and payload[pos + 4:pos + 6] == b"\x03\x04":
            return "TLS1.3"
        pos += 4 + size
    return "TLS1.2"


def _stats(values: list[float]) -> tuple[float, float]:
    return (float(np.mean(values)), float(np.std(values))) if values else (np.nan, np.nan)


def read_flows(pcap: str | Path, internal: str, window_s: int = BASE_WINDOW_S,
               doh_servers: frozenset[str] = frozenset()) -> pd.DataFrame:
    """İç ağdan dışa giden trafiğin akış dilimlerini döndürür.

    Yön, paketi ilk gönderene göre değil iç ağ önekine göre belirlenir: up = iç -> dış.
    `session` her bağlantıyı tekil tanımlar; aynı portun yeniden kullanımı (#1, #2...) ayrılır.
    `attrs`: toplam paket, kapsam dışı paket, en uzun sessizlik (sn) ve geri giden zaman damgası sayısı.
    """
    net = ipaddress.ip_network(internal)
    slices: dict[tuple, dict] = {}
    versions: dict[tuple, str] = {}
    generation: dict[tuple, int] = {}
    established: set[tuple] = set()
    packets = skipped = 0
    last_ts, max_gap, backwards = None, 0.0, 0
    is_internal: dict[bytes, bool] = {}

    def inside(addr: bytes) -> bool:
        if addr not in is_internal:
            is_internal[addr] = ipaddress.ip_address(addr) in net
        return is_internal[addr]

    with (gzip.open if str(pcap).endswith(".gz") else open)(pcap, "rb") as handle:
        for ts, frame in dpkt.pcap.Reader(handle):
            packets += 1
            max_gap = max(max_gap, ts - last_ts) if last_ts is not None else 0.0
            backwards += last_ts is not None and ts < last_ts
            last_ts = ts
            if frame[12:14] != b"\x08\x00":
                skipped += 1
                continue
            ihl = (frame[14] & 15) * 4
            total = int.from_bytes(frame[16:18], "big")
            proto = frame[23]
            src, dst = frame[26:30], frame[30:34]
            if proto not in (6, 17) or inside(src) == inside(dst):
                skipped += 1
                continue
            l4 = 14 + ihl
            sport = int.from_bytes(frame[l4:l4 + 2], "big")
            dport = int.from_bytes(frame[l4 + 2:l4 + 4], "big")
            header = (frame[l4 + 12] >> 4) * 4 if proto == 6 else 8
            data_len = total - ihl - header
            up = inside(src)
            five = (src, dst, sport, dport, proto) if up else (dst, src, dport, sport, proto)
            first = frame[l4 + 8] if proto == 17 and data_len > 0 else 0
            opens = up and (frame[l4 + 13] & 0x12 == 0x02 if proto == 6 else first & 0xF0 == 0xC0)
            key = (*five, generation.setdefault(five, 0))
            if opens and key in established:  # SYN ya da QUIC Initial, kurulmuş bağlantıdan sonra: port yeniden kullanıldı
                generation[five] += 1
                key = (*five, generation[five])
            if data_len > 0 and (proto == 6 or not first & 0x80):
                established.add(key)
            if proto == 6 and not up and data_len > 0 and key not in versions:
                version = _tls_version(frame[l4 + header:])
                if version:
                    versions[key] = version
            if proto == 17 and data_len > 4 and first & 0xC0 == 0xC0 \
                    and frame[l4 + 9:l4 + 13] == b"\x00\x00\x00\x01":
                versions[key] = "QUICv1"
            rec = slices.setdefault((int(ts // window_s), key), {
                "t0": ts, "t1": ts, "up": [], "down": [], "iat": [], "bursts": [], "last_up": None})
            rec["iat"].append(ts - rec["t1"])
            rec["t1"] = ts
            rec["up" if up else "down"].append(total)
            if up and data_len > 0:
                if rec["last_up"] is None or ts - rec["last_up"] >= BURST_GAP_S:
                    rec["bursts"].append(ts)
                rec["last_up"] = ts

    rows = []
    for (window, key), rec in slices.items():
        src_ip, dst_ip = socket.inet_ntoa(key[0]), socket.inet_ntoa(key[1])
        version = versions.get(key)
        channel = "quic" if version == "QUICv1" else "tls" if version else "other"
        if channel == "tls" and dst_ip in doh_servers:
            channel = "doh"
        up_mean, up_std = _stats(rec["up"])
        down_mean, down_std = _stats(rec["down"])
        iat_mean, iat_std = _stats(rec["iat"][1:])
        rows.append({
            "window": window, "ts_start": rec["t0"], "ts_end": rec["t1"],
            "session": f"{src_ip}:{key[2]}>{dst_ip}:{key[3]}/{key[4]}#{key[5]}",
            "src_ip": src_ip, "dst_ip": dst_ip,
            "src_port": key[2], "dst_port": key[3], "proto": key[4],
            "channel": channel, "enc_version": version,
            "bytes_up": sum(rec["up"]), "bytes_down": sum(rec["down"]),
            "pkts_up": len(rec["up"]), "pkts_down": len(rec["down"]),
            "size_up_mean": up_mean, "size_up_std": up_std,
            "size_down_mean": down_mean, "size_down_std": down_std,
            "iat_mean": iat_mean, "iat_std": iat_std, "bursts": rec["bursts"],
        })
    if not rows:
        raise ValueError(f"{pcap}: iç-dış TCP/UDP trafiği bulunamadı")
    flows = pd.DataFrame(rows).sort_values("ts_start", ignore_index=True)
    flows.attrs = {"packets": packets, "skipped": skipped, "max_gap_s": max_gap, "backwards": backwards}
    return flows
