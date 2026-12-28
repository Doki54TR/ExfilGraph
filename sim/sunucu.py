"""Laboratuvar dış hedefi: 443/TCP üzerinde TLS 1.3 (+ /dns-query) ve 443/UDP üzerinde QUIC."""
import asyncio
import os
import ssl
import sys

from aioquic.asyncio import QuicConnectionProtocol, serve
from aioquic.quic.configuration import QuicConfiguration
from aioquic.quic.events import StreamDataReceived

from ortak import HEADER, require_lab


async def on_tls(reader, writer):
    try:
        while True:
            head = await reader.readexactly(HEADER.size)
            if head.startswith(b"POST"):  # DoH biçimli istek
                text = head + await reader.readuntil(b"\r\n\r\n")
                size = int(text.lower().split(b"content-length:")[1].split(b"\r\n")[0])
                query = await reader.readexactly(size)
                answer = query[:2] + b"\x81\x80" + query[4:] + os.urandom(16)
                writer.write(b"HTTP/1.1 200 OK\r\ncontent-type: application/dns-message\r\n"
                             b"content-length: %d\r\n\r\n" % len(answer) + answer)
            else:
                up, down = HEADER.unpack(head)
                await reader.readexactly(up)
                writer.write(os.urandom(down))
            await writer.drain()
    except (asyncio.IncompleteReadError, ConnectionError):
        pass  # istemci bağlantıyı kapattı
    finally:
        writer.close()


class QuicServer(QuicConnectionProtocol):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.buffers = {}

    def quic_event_received(self, event):
        if not isinstance(event, StreamDataReceived):
            return
        buf = self.buffers.setdefault(event.stream_id, bytearray())
        buf += event.data
        if event.end_stream:
            _, down = HEADER.unpack(buf[:HEADER.size])
            self._quic.send_stream_data(event.stream_id, os.urandom(down), end_stream=True)
            self.transmit()
            del self.buffers[event.stream_id]


async def main(host, cert, key):
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.minimum_version = ssl.TLSVersion.TLSv1_3
    tls.load_cert_chain(cert, key)
    quic = QuicConfiguration(is_client=False, alpn_protocols=["h3"], idle_timeout=3600)
    quic.load_cert_chain(cert, key)
    await serve(host, 443, configuration=quic, create_protocol=QuicServer)
    server = await asyncio.start_server(on_tls, host, 443, ssl=tls)
    await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main(require_lab(sys.argv[1]), sys.argv[2], sys.argv[3]))
