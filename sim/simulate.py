#!/usr/bin/env python3
"""Scripted-call simulator.

Runs a fake phone call through the *same* CallSession and ConversationRelay
message shapes that Twilio uses in production — no Twilio account, no
network, no API keys. Use it to demo the agent in a terminal and to smoke
test dialog changes.

Usage:
  python3 sim/simulate.py                  # built-in demo script
  python3 sim/simulate.py --file script.txt  # one caller line per line;
                                             # lines starting with ! send a
                                             # raw protocol event, e.g.
                                             #   !interrupt
                                             #   !dtmf 0
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.brain import make_brain
from app.dialog import CallSession
from app.knowledge import KnowledgeBase

DEMO_SCRIPT = [
    "Hi there!",
    "What time do you close on Saturday?",
    "Do you sell a harmonica?",
    "!interrupt",
    "Actually — where is my order? It's HHF-1004.",
    "Can someone call me back?",
    "Jayden French",
    "five five five, two zero two, four five six seven",
    "That's all, thanks. Bye!",
]


def run(lines: list[str]) -> list[str]:
    kb = KnowledgeBase.load()
    brain, llm = make_brain(kb)
    session = CallSession(kb, brain, llm)
    out: list[str] = []

    def render(replies):
        for r in replies:
            if r.get("type") == "text":
                out.append(f"AGENT: {r['token']}")
            elif r.get("type") == "end":
                out.append(f"AGENT: {r.get('finalText', '')}  [call ended: {r['handoffData']}]")

    render(session.handle({"type": "setup", "from": "+15552024567", "callSid": "SIMULATED"}))
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if line.startswith("!interrupt"):
            out.append("[caller barges in]")
            render(session.handle({"type": "interrupt", "utteranceUntilInterrupt": "Actually —"}))
        elif line.startswith("!dtmf"):
            digit = line.split()[-1]
            out.append(f"[caller presses {digit}]")
            render(session.handle({"type": "dtmf", "digit": digit}))
        else:
            out.append(f"CALLER: {line}")
            render(session.handle({"type": "prompt", "voicePrompt": line, "last": True}))
        if session.state == "ended":
            break
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", help="script file, one caller line per line")
    args = ap.parse_args()
    lines = Path(args.file).read_text().splitlines() if args.file else DEMO_SCRIPT
    print("\n".join(run(lines)))


if __name__ == "__main__":
    main()
