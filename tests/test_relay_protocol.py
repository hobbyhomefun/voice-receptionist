import json, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.wsutil import FrameReader, accept_key, encode_frame
from app.server import twiml_for_relay


class FakeStream:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0

    def read(self, n):
        chunk = self.data[self.pos:self.pos + n]
        self.pos += len(chunk)
        return chunk


def masked_client_frame(payload: bytes, opcode=0x1) -> bytes:
    mask = b"\x01\x02\x03\x04"
    masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    return bytes([0x80 | opcode, 0x80 | len(payload)]) + mask + masked


class WsTests(unittest.TestCase):
    def test_accept_key_rfc_example(self):
        # RFC 6455 section 1.3 worked example
        self.assertEqual(accept_key("dGhlIHNhbXBsZSBub25jZQ=="),
                         "s3pPLMBiTxaQ9kYGzzhZRbK+xOo=")

    def test_roundtrip_masked_text_frame(self):
        payload = json.dumps({"type": "prompt", "voicePrompt": "hello"}).encode()
        reader = FrameReader(FakeStream(masked_client_frame(payload)))
        opcode, data = reader.read_message()
        self.assertEqual(opcode, 0x1)
        self.assertEqual(json.loads(data)["voicePrompt"], "hello")

    def test_server_frame_unmasked(self):
        frame = encode_frame(b"hi")
        self.assertEqual(frame[0], 0x81)
        self.assertEqual(frame[1], 2)
        self.assertEqual(frame[2:], b"hi")

    def test_large_payload_header(self):
        frame = encode_frame(b"x" * 200)
        self.assertEqual(frame[1], 126)


class TwimlTests(unittest.TestCase):
    def test_twiml_opens_conversation_relay(self):
        xml = twiml_for_relay("example.ngrok.app", "Hobby Home Fun")
        self.assertIn("<ConversationRelay", xml)
        self.assertIn('url="wss://example.ngrok.app/relay"', xml)
        self.assertIn('interruptible="any"', xml)


if __name__ == "__main__":
    unittest.main()
