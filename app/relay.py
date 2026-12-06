"""ConversationRelay WebSocket endpoint.

Twilio connects here after the /voice webhook returns a
<ConversationRelay> TwiML verb. Every inbound protocol message is handed
to a ``CallSession`` and its replies are written back as JSON text frames.
"""
from __future__ import annotations

import json

from .brain import make_brain
from .dialog import CallSession
from .knowledge import KnowledgeBase
from .wsutil import OP_CLOSE, OP_PING, OP_PONG, OP_TEXT, FrameReader, accept_key, encode_frame


def handle_relay_connection(rfile, wfile, headers: dict, kb: KnowledgeBase | None = None) -> None:
    kb = kb or KnowledgeBase.load()
    key = headers.get("sec-websocket-key", "")
    response = (
        "HTTP/1.1 101 Switching Protocols\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Accept: {accept_key(key)}\r\n\r\n"
    )
    wfile.write(response.encode())
    wfile.flush()

    brain, llm = make_brain(kb)
    session = CallSession(kb, brain, llm)
    reader = FrameReader(rfile)

    def send(obj: dict) -> None:
        wfile.write(encode_frame(json.dumps(obj).encode(), OP_TEXT))
        wfile.flush()

    while True:
        try:
            opcode, payload = reader.read_message()
        except (ConnectionError, OSError):
            return
        if opcode == OP_CLOSE:
            try:
                wfile.write(encode_frame(b"", OP_CLOSE))
                wfile.flush()
            except OSError:
                pass
            return
        if opcode == OP_PING:
            try:
                wfile.write(encode_frame(payload, OP_PONG))
                wfile.flush()
            except OSError:
                return
            continue
        if opcode != OP_TEXT:
            continue
        try:
            message = json.loads(payload.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            continue
        for reply in session.handle(message):
            send(reply)
            if reply.get("type") == "end":
                return
