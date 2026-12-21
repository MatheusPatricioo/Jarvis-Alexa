"""The small part of WebSocket (RFC 6455) the avatar needs: the server accepts a browser
and pushes text messages to it. Standard library only.

The page never sends commands over the socket (it uses plain HTTP requests for that), so
incoming frames are only read to notice when the browser goes away.
"""

import base64
import hashlib
import struct
from typing import Protocol

_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
OP_TEXT, OP_CLOSE, OP_PING, OP_PONG = 0x1, 0x8, 0x9, 0xA
MAX_INCOMING = 64 * 1024


class WebSocketClosed(ConnectionError):
    pass


class Readable(Protocol):
    def read(self, size: int = -1, /) -> bytes | None: ...


def accept_key(client_key: str) -> str:
    """The Sec-WebSocket-Accept answer to the browser's Sec-WebSocket-Key."""
    digest = hashlib.sha1((client_key + _GUID).encode(), usedforsecurity=False).digest()
    return base64.b64encode(digest).decode()


def encode_frame(payload: bytes, opcode: int = OP_TEXT) -> bytes:
    """One unmasked, final frame (servers never mask)."""
    header = bytes([0x80 | opcode])
    size = len(payload)
    if size < 126:
        header += bytes([size])
    elif size < 1 << 16:
        header += bytes([126]) + struct.pack("!H", size)
    else:
        header += bytes([127]) + struct.pack("!Q", size)
    return header + payload


def _read_exactly(stream: Readable, size: int) -> bytes:
    data = stream.read(size)
    if data is None or len(data) < size:
        raise WebSocketClosed("the browser closed the connection")
    return data


def read_frame(stream: Readable) -> tuple[int, bytes]:
    """The next frame from the browser: (opcode, unmasked payload)."""
    first, second = _read_exactly(stream, 2)
    opcode = first & 0x0F
    size = second & 0x7F
    if size == 126:
        (size,) = struct.unpack("!H", _read_exactly(stream, 2))
    elif size == 127:
        (size,) = struct.unpack("!Q", _read_exactly(stream, 8))
    if size > MAX_INCOMING:
        raise WebSocketClosed("frame too large")
    mask = _read_exactly(stream, 4) if second & 0x80 else b""
    payload = _read_exactly(stream, size)
    if mask:
        payload = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
    return opcode, payload
