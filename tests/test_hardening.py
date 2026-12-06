"""Regression tests for the robustness hardening pass.

Covers the malformed-input cases the main suite doesn't: oversized or
oversized-declared WebSocket frames, fragmented-message floods, oversized
control frames, and bad Content-Length / bad /simulate payloads on the
HTTP side. Every one of these used to either buffer unboundedly or crash
the handler thread with a traceback; now they fail cleanly.
"""
import http.client
import io
import json
import socket
import struct
import threading
import unittest
from http.server import ThreadingHTTPServer

from app.server import Handler
from app.wsutil import MAX_PAYLOAD, FrameReader


def masked_frame(opcode: int, payload: bytes, fin: bool = True) -> bytes:
    mask = b"\x01\x02\x03\x04"
    first = (0x80 if fin else 0) | opcode
    n = len(payload)
    if n < 126:
        header = bytes([first, 0x80 | n])
    elif n < 65536:
        header = bytes([first, 0x80 | 126]) + struct.pack(">H", n)
    else:
        header = bytes([first, 0x80 | 127]) + struct.pack(">Q", n)
    body = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    return header + mask + body


class WsHardeningTests(unittest.TestCase):
    def test_declared_huge_length_rejected_before_reading(self):
        # Header claims 2^40 bytes; the reader must refuse on the header
        # alone, not try to read/buffer the payload.
        hdr = bytes([0x81, 0xFF]) + struct.pack(">Q", 2**40)
        with self.assertRaises(ConnectionError):
            FrameReader(io.BytesIO(hdr)).read_message()

    def test_fragmented_flood_rejected(self):
        # Endless continuation fragments, each legal on its own, whose
        # total exceeds the message cap.
        chunk = masked_frame(0x0, b"x" * 65536, fin=False)
        stream = io.BytesIO(masked_frame(0x1, b"x" * 65536, fin=False) + chunk * 20)
        with self.assertRaises(ConnectionError):
            FrameReader(stream).read_message()

    def test_oversized_control_frame_rejected(self):
        ping = masked_frame(0x9, b"x" * 200)
        with self.assertRaises(ConnectionError):
            FrameReader(io.BytesIO(ping)).read_message()

    def test_message_at_cap_still_accepted(self):
        payload = b"x" * MAX_PAYLOAD
        op, data = FrameReader(io.BytesIO(masked_frame(0x1, payload))).read_message()
        self.assertEqual(op, 0x1)
        self.assertEqual(data, payload)


class HttpHardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def raw_post(self, request: bytes) -> str:
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as s:
            s.sendall(request)
            return s.recv(4096).decode("iso-8859-1")

    def post_json(self, body: bytes):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("POST", "/simulate", body=body)
        resp = conn.getresponse()
        resp.read()
        conn.close()
        return resp.status

    def test_non_numeric_content_length_is_400(self):
        out = self.raw_post(b"POST /simulate HTTP/1.1\r\nHost: x\r\n"
                            b"Content-Length: abc\r\nConnection: close\r\n\r\n{}")
        self.assertIn("400", out.splitlines()[0])

    def test_negative_content_length_is_400(self):
        out = self.raw_post(b"POST /simulate HTTP/1.1\r\nHost: x\r\n"
                            b"Content-Length: -5\r\nConnection: close\r\n\r\n")
        self.assertIn("400", out.splitlines()[0])

    def test_oversized_body_is_413(self):
        out = self.raw_post(b"POST /simulate HTTP/1.1\r\nHost: x\r\n"
                            b"Content-Length: 999999\r\nConnection: close\r\n\r\n")
        self.assertIn("413", out.splitlines()[0])

    def test_turns_must_be_a_list(self):
        self.assertEqual(self.post_json(b'{"turns": 123}'), 400)

    def test_turns_items_must_be_strings(self):
        self.assertEqual(self.post_json(b'{"turns": [42]}'), 400)

    def test_body_must_be_an_object(self):
        self.assertEqual(self.post_json(b'[1, 2, 3]'), 400)

    def test_valid_simulate_still_works(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("POST", "/simulate", body=json.dumps({"turns": ["hi"]}))
        resp = conn.getresponse()
        payload = json.loads(resp.read())
        conn.close()
        self.assertEqual(resp.status, 200)
        self.assertIn("transcript", payload)


if __name__ == "__main__":
    unittest.main()
