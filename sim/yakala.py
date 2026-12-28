"""AF_PACKET ile içeriksiz PCAP yakalama. SIGTERM ile durur.

Şifresiz TLS el sıkışması en çok 256 bayt, QUIC uzun başlığı 5 bayt saklanır; diğer taşıma
yüklerinden yalnızca ilk birkaç bayt kalır. Gerçek uzunluk pcap orig_len ve IP başlığındadır.
"""
import signal
import socket
import struct
import sys
import time

from ortak import now

HANDSHAKE_KEEP, DATA_KEEP = 256, 5
ETH_P_ALL = 3  # ETH_P_IP giden paketleri göstermez
SO_TIMESTAMPNS, SO_RCVBUFFORCE, SOL_PACKET, PACKET_STATISTICS = 35, 33, 263, 6


def keep_len(frame: bytes) -> int:
    l4 = 14 + (frame[14] & 15) * 4
    if frame[23] == 6:
        data = l4 + (frame[l4 + 12] >> 4) * 4
        return data + (HANDSHAKE_KEEP if frame[data:data + 2] == b"\x16\x03" else DATA_KEEP)
    if frame[23] == 17:
        data = l4 + 8
        return data + (DATA_KEEP if len(frame) > data and frame[data] & 0x80 else 1)
    return l4 + 8


def main(iface, path):
    stop = []
    signal.signal(signal.SIGTERM, lambda *_: stop.append(1))
    sock = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(ETH_P_ALL))
    sock.setsockopt(socket.SOL_SOCKET, SO_RCVBUFFORCE, 64 << 20)
    sock.setsockopt(socket.SOL_SOCKET, SO_TIMESTAMPNS, 1)
    sock.bind((iface, 0))
    sock.settimeout(0.5)
    count, age, ts = 0, 0.0, 0.0
    with open(path, "wb") as out:
        out.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1))
        while not stop:
            try:
                frame, anc, *_ = sock.recvmsg(65535, 64)
            except TimeoutError:
                continue
            if frame[12:14] != b"\x08\x00":
                continue
            sec, nsec = struct.unpack("qq", anc[0][2][:16])
            # Çekirdek damgası geri alınabilen saattedir; yalnızca paketin kuyrukta beklediği süre için kullanılır.
            waited = time.time() - sec - nsec / 1e9
            if 0 <= waited < 0.2:  # dışındaysa arada sistem saati ayarlanmıştır; son geçerli değer kalır
                age = waited
            ts = max(ts, now() - age)
            kept = frame[:keep_len(frame)]
            out.write(struct.pack("<IIII", int(ts), int(ts % 1 * 1e6), len(kept), len(frame)) + kept)
            count += 1
    _, drops = struct.unpack("II", sock.getsockopt(SOL_PACKET, PACKET_STATISTICS, 8))
    print(f"yakalanan={count} cekirdek_dusen={drops}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
