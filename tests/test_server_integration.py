"""Integration test: boot the real HTTP/WebSocket server on a local port
and drive it the way Twilio would — TwiML webhook over HTTP, then a raw
WebSocket ConversationRelay session over a socket."""
import json, socket, sys, threading, unittest, urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.server import Handler
from app.wsutil import FrameReader, encode_frame


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def test_health(self):
        with urllib.request.urlopen(self.url("/health")) as r:
            self.assertEqual(json.loads(r.read())["ok"], True)

    def test_voice_webhook_returns_relay_twiml(self):
        req = urllib.request.Request(self.url("/voice"), data=b"CallSid=CAtest",
                                     headers={"Host": "demo.example.com"})
        with urllib.request.urlopen(req) as r:
            body = r.read().decode()
        self.assertIn("<ConversationRelay", body)
        self.assertIn("wss://demo.example.com/relay", body)

    def test_simulate_endpoint(self):
        payload = json.dumps({"turns": ["What are your Saturday hours?",
                                        "Track order HHF-1001"]}).encode()
        req = urllib.request.Request(self.url("/simulate"), data=payload,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req) as r:
            transcript = json.loads(r.read())["transcript"]
        text = json.dumps(transcript)
        self.assertIn("10:00 AM", text)
        self.assertIn("shipped", text)

    def test_websocket_relay_session(self):
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        key = "dGhlIHNhbXBsZSBub25jZQ=="
        handshake = (
            "GET /relay HTTP/1.1\r\nHost: 127.0.0.1\r\nUpgrade: websocket\r\n"
            "Connection: Upgrade\r\nSec-WebSocket-Version: 13\r\n"
            f"Sec-WebSocket-Key: {key}\r\n\r\n"
        )
        sock.sendall(handshake.encode())
        stream = sock.makefile("rb")
        status = stream.readline().decode()
        self.assertIn("101", status)
        while stream.readline() not in (b"\r\n", b""):
            pass

        def send_msg(obj):
            sock.sendall(encode_frame(json.dumps(obj).encode()))

        import os as _os
        def send_masked(obj):
            payload = json.dumps(obj).encode()
            mask = _os.urandom(4)
            masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
            header = bytes([0x81, 0x80 | len(payload)])
            sock.sendall(header + mask + masked)

        reader = FrameReader(stream)
        send_masked({"type": "setup", "from": "+15550001111"})
        opcode, data = reader.read_message()
        self.assertEqual(opcode, 1)
        self.assertIn("Hobby Home Fun", json.loads(data)["token"])

        send_masked({"type": "prompt", "voicePrompt": "How much is the harmonica?"})
        opcode, data = reader.read_message()
        self.assertIn("$14.99", json.loads(data)["token"])

        send_masked({"type": "prompt", "voicePrompt": "That's all, bye"})
        opcode, data = reader.read_message()
        self.assertEqual(json.loads(data)["type"], "end")
        sock.close()


if __name__ == "__main__":
    unittest.main()
