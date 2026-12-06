"""Minimal RFC 6455 WebSocket framing — standard library only.

Just enough to serve Twilio ConversationRelay: handshake, text frames
(including fragmented messages), ping/pong, and close. Client frames are
masked per spec; server frames are not.
"""
from __future__ import annotations

import base64
import hashlib
import struct

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

# ConversationRelay messages are small JSON dicts. Anything larger is a
# broken or hostile peer: refuse it instead of buffering unboundedly.
MAX_PAYLOAD = 1024 * 1024  # 1 MiB, per frame and per reassembled message
MAX_CONTROL_PAYLOAD = 125  # RFC 6455 §5.5

OP_CONT, OP_TEXT, OP_BINARY, OP_CLOSE, OP_PING, OP_PONG = 0x0, 0x1, 0x2, 0x8, 0x9, 0xA


def accept_key(client_key: str) -> str:
    digest = hashlib.sha1((client_key + WS_GUID).encode()).digest()
    return base64.b64encode(digest).decode()


def encode_frame(payload: bytes, opcode: int = OP_TEXT) -> bytes:
    header = bytearray([0x80 | opcode])
    length = len(payload)
    if length < 126:
        header.append(length)
    elif length < 65536:
        header.append(126)
        header += struct.pack(">H", length)
    else:
        header.append(127)
        header += struct.pack(">Q", length)
    return bytes(header) + payload


class FrameReader:
    """Incremental parser over a buffered binary stream (file-like with .read(n))."""

    def __init__(self, stream):
        self.stream = stream

    def _read_exact(self, n: int) -> bytes:
        data = b""
        while len(data) < n:
            chunk = self.stream.read(n - len(data))
            if not chunk:
                raise ConnectionError("socket closed")
            data += chunk
        return data

    def read_message(self) -> tuple[int, bytes]:
        """Return (opcode, payload) for one complete message."""
        payload = b""
        opcode = None
        while True:
            b1, b2 = self._read_exact(2)
            fin = b1 & 0x80
            op = b1 & 0x0F
            masked = b2 & 0x80
            length = b2 & 0x7F
            if length == 126:
                length = struct.unpack(">H", self._read_exact(2))[0]
            elif length == 127:
                length = struct.unpack(">Q", self._read_exact(8))[0]
            if op in (OP_PING, OP_PONG, OP_CLOSE) and length > MAX_CONTROL_PAYLOAD:
                raise ConnectionError(f"oversized control frame: {length} bytes")
            if length > MAX_PAYLOAD:
                raise ConnectionError(f"frame too large: {length} bytes")
            mask = self._read_exact(4) if masked else None
            data = self._read_exact(length) if length else b""
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if op in (OP_PING, OP_PONG, OP_CLOSE):
                return op, data
            if opcode is None:
                opcode = op
            payload += data
            if len(payload) > MAX_PAYLOAD:
                raise ConnectionError(f"message too large: {len(payload)} bytes")
            if fin:
                return opcode, payload
