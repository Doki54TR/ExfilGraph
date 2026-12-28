"""Simülasyonun istemci ve sunucu tarafında paylaşılan sabitleri."""
import ipaddress
import os
import struct
import time

HEADER = struct.Struct("!II")  # (gönderilen bayt, istenen yanıt baytı)
LAB_NETS = [ipaddress.ip_network("10.10.0.0/24"), ipaddress.ip_network("203.0.113.0/24")]
DNS_LABEL_MAX = 63  # RFC 1035; QNAME toplamı en çok 255 sekizlik


def now() -> float:
    """Laboratuvarın ortak saati (Unix saniyesi); asla geri gitmez.

    WSL2'de CLOCK_REALTIME geri alınabiliyor, CLOCK_MONOTONIC %4 hızlı akabiliyor. Ham donanım
    saati Windows ile uyuşur. EG_SAAT, koşu başında bir kez ölçülen Unix - ham saat farkıdır.
    """
    return time.clock_gettime(time.CLOCK_MONOTONIC_RAW) + float(os.environ["EG_SAAT"])


def require_lab(host: str) -> str:
    """Laboratuvar dışı hedefe trafik üretilmesini engeller."""
    if not any(ipaddress.ip_address(host) in net for net in LAB_NETS):
        raise SystemExit(f"Güvenlik: {host} laboratuvar ağında değil")
    return host
