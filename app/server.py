"""HTTP entry point.

Routes:
  POST /voice     Twilio voice webhook -> TwiML that opens a
                  ConversationRelay stream to /relay.
  GET  /relay     WebSocket upgrade handled by app.relay.
  POST /simulate  Local testing: run one scripted caller turn through a
                  throwaway CallSession (no Twilio needed). Body:
                  {"turns": ["hi", "what are your hours", ...]} ->
                  full transcript. Stateful per request only.
  GET  /health    {"ok": true}

Run:  python3 -m app.server            (PORT env, default 8080)
Expose with ngrok for a live Twilio demo (see README).
"""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from xml.sax.saxutils import escape

from .brain import make_brain
from .dialog import CallSession
from .knowledge import KnowledgeBase
from .relay import handle_relay_connection

KB = KnowledgeBase.load()

# Webhook and simulate bodies are tiny JSON/form posts; refuse anything
# bigger instead of buffering it into memory.
MAX_BODY_BYTES = 64 * 1024


def twiml_for_relay(public_host: str, business_name: str) -> str:
    ws_url = f"wss://{public_host}/relay"
    greeting = escape(f"Thanks for calling {business_name}. One moment while I connect you.")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<Response>\n"
        f'  <Say>{greeting}</Say>\n'
        "  <Connect>\n"
        f'    <ConversationRelay url="{ws_url}" '
        'welcomeGreeting="Thanks for calling! How can I help you today?" '
        'transcriptionProvider="Deepgram" ttsProvider="ElevenLabs" '
        'voice="en-US" interruptible="any" dtmfDetection="true"/>\n'
        "  </Connect>\n"
        "</Response>"
    )


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # keep logs terse
        pass

    # -- websocket upgrade -------------------------------------------------
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/relay" and self.headers.get("Upgrade", "").lower() == "websocket":
            headers = {k.lower(): v for k, v in self.headers.items()}
            self.close_connection = True
            handle_relay_connection(self.rfile, self.wfile, headers, KB)
            return
        if path == "/health":
            return self._json(200, {"ok": True, "business": KB.business["name"]})
        return self._json(404, {"error": "not found"})

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self._json(400, {"error": "invalid content-length"})
        if length < 0:
            return self._json(400, {"error": "invalid content-length"})
        if length > MAX_BODY_BYTES:
            return self._json(413, {"error": "request body too large"})
        body = self.rfile.read(length) if length else b""
        if path == "/voice":
            host = self.headers.get("X-Forwarded-Host") or self.headers.get("Host", "localhost")
            xml = twiml_for_relay(host, KB.business["name"])
            data = xml.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/xml")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if path == "/simulate":
            try:
                payload = json.loads(body or b"{}")
            except ValueError:
                return self._json(400, {"error": "invalid json"})
            if not isinstance(payload, dict):
                return self._json(400, {"error": "expected a json object"})
            turns = payload.get("turns", [])
            if not isinstance(turns, list) or not all(isinstance(t, str) for t in turns):
                return self._json(400, {"error": "turns must be a list of strings"})
            brain, llm = make_brain(KB)
            session = CallSession(KB, brain, llm)
            transcript = []
            transcript += session.handle({"type": "setup", "from": "+10000000000"})
            for turn in turns:
                transcript.append({"caller": turn})
                transcript += session.handle({"type": "prompt", "voicePrompt": turn})
            return self._json(200, {"transcript": transcript})
        return self._json(404, {"error": "not found"})

    def _json(self, code: int, obj: dict):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main():
    port = int(os.environ.get("PORT", "8080"))
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"Voice receptionist listening on :{port}  (POST /voice, WS /relay, POST /simulate)")
    server.serve_forever()


if __name__ == "__main__":
    main()
