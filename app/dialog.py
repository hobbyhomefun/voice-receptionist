"""Conversation engine for the voice receptionist.

``CallSession`` speaks the Twilio ConversationRelay message protocol:

Inbound (from Twilio, or from the local simulator — same dicts):
    {"type": "setup", ...}
    {"type": "prompt", "voicePrompt": "what the caller said", "last": true}
    {"type": "interrupt", "utteranceUntilInterrupt": "..."}
    {"type": "dtmf", "digit": "1"}
    {"type": "error", ...}

Outbound (to Twilio / simulator):
    {"type": "text", "token": "...", "last": true}
    {"type": "end", "handoffData": {...}}

Because the simulator feeds the exact same messages, the code path that
runs in production is the code path the tests exercise.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .brain import KnowledgeBrain, LLMBrain
from .knowledge import _WEEKDAYS, KnowledgeBase

MAX_TURNS_BEFORE_OFFER_HUMAN = 3


class CallSession:
    def __init__(self, kb: KnowledgeBase, brain: KnowledgeBrain,
                 llm: LLMBrain | None = None):
        self.kb = kb
        self.brain = brain
        self.llm = llm
        self.state = "new"           # new -> active -> ended
        self.pending: str | None = None   # 'order_id' | 'callback_name' | 'callback_number'
        self.callback: dict = {}
        self.unknown_streak = 0
        self.speaking = False        # True while an utterance is "playing"
        self.last_utterance = ""
        self.interrupted = False
        self.history: list[dict] = []
        self.caller_number: str | None = None

    # ----- protocol ------------------------------------------------------
    def handle(self, message: dict) -> list[dict]:
        mtype = message.get("type")
        if mtype == "setup":
            return self._on_setup(message)
        if mtype == "prompt":
            return self._on_prompt(message.get("voicePrompt", ""))
        if mtype == "interrupt":
            return self._on_interrupt(message)
        if mtype == "dtmf":
            return self._on_dtmf(message.get("digit", ""))
        if mtype == "error":
            return [self._say("Sorry, something glitched on my end. Could you say that once more?")]
        return []

    def _on_setup(self, message: dict) -> list[dict]:
        self.state = "active"
        self.caller_number = message.get("from")
        name = self.kb.business["name"]
        if self.kb.is_open_now():
            greeting = (f"Thanks for calling {name}! I'm the store's automated assistant. "
                        "I can check product prices and stock, look up an order, or share our hours. "
                        "What can I do for you?")
        else:
            greeting = (f"Thanks for calling {name}! We're closed right now, but I'm the store's "
                        "automated assistant and I can still check products and orders, or take a "
                        "message for a callback. What can I do for you?")
        return [self._say(greeting)]

    # ----- helpers ---------------------------------------------------------
    def _say(self, text: str, *, end: bool = False, handoff: dict | None = None) -> dict:
        self.speaking = True
        self.last_utterance = text
        if end:
            self.state = "ended"
            msg: dict = {"type": "end", "handoffData": handoff or {}}
            msg["finalText"] = text
            return msg
        return {"type": "text", "token": text, "last": True}

    # ----- turns -----------------------------------------------------------
    def _on_prompt(self, text: str) -> list[dict]:
        self.speaking = False
        text = (text or "").strip()
        if not text:
            return [self._say("I didn't catch that — could you say it once more?")]
        self.history.append({"role": "user", "content": text})

        # Multi-turn flows first.
        if self.pending == "order_id":
            self.pending = None
            order_id = self.kb.extract_order_id(text)
            if order_id:
                return [self._say(self.kb.order_status(order_id))]
            return [self._say("I couldn't find an order with that number. Order numbers look like "
                              "H H F, dash, four digits — for example HHF-1001. Want to try again, "
                              "or shall I take a message instead?")]
        if self.pending == "callback_name":
            self.callback["name"] = text.title()
            self.pending = "callback_number"
            return [self._say(f"Thanks, {self.callback['name'].split()[0]}. And what's the best number "
                              "to call you back on? You can say it digit by digit.")]
        if self.pending == "callback_number":
            digits = re.sub(r"\D", "", text)
            spelled = {"zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3", "four": "4",
                       "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9"}
            if len(digits) < 7:
                for word, d in spelled.items():
                    text = text.lower().replace(word, d)
                digits = re.sub(r"\D", "", text)
            self.callback["number"] = digits
            self.pending = None
            return [self._say(
                f"Got it. We'll call {self.callback.get('name', 'you')} back at {digits} during store "
                "hours. Anything else I can help with?", )]

        intent, payload = self.brain.detect(text)
        handler = getattr(self, f"_intent_{intent}", self._intent_unknown)
        return handler(payload, text)

    # ----- intents -----------------------------------------------------------
    def _intent_greeting(self, payload, text):
        return [self._say("Hi there! I can check a product's price or stock, look up an order, "
                          "or tell you our hours. What would you like?")]

    def _intent_hours(self, payload, text):
        day = payload.get("day")
        if day:
            if day == "tomorrow":
                tz = ZoneInfo(self.kb.business.get("timezone", "America/Chicago"))
                tomorrow = datetime.now(tz) + timedelta(days=1)
                day = _WEEKDAYS[tomorrow.weekday()]
            return [self._say(self.kb.hours_for_day(day))]
        return [self._say(self.kb.hours_today())]

    def _intent_product(self, payload, text):
        products = payload["products"]
        if len(products) == 1:
            return [self._say(self.kb.describe_product(products[0]) +
                              " Would you like me to check anything else?")]
        lines = "; ".join(f"the {p.name} at ${p.price:.2f}" for p in products)
        return [self._say(f"I found a few matches: {lines}. Which one did you mean?")]

    def _intent_order_status(self, payload, text):
        order_id = payload.get("order_id")
        if order_id:
            self.unknown_streak = 0
            return [self._say(self.kb.order_status(order_id))]
        self.pending = "order_id"
        return [self._say("Sure — what's your order number? It starts with H H F, like HHF-1001.")]

    def _intent_policy(self, payload, text):
        answer = self.kb.policy(payload["topic"])
        return [self._say(answer)]

    def _intent_faq(self, payload, text):
        return [self._say(payload["answer"])]

    def _intent_callback(self, payload, text):
        self.pending = "callback_name"
        return [self._say("Of course — I'll take a callback message. Who am I speaking with?")]

    def _intent_human(self, payload, text):
        self.pending = "callback_name"
        return [self._say("I understand. Our team answers during store hours — Monday to Friday 9 to 6, "
                          "Saturday 10 to 4 Central. Let me take your name and number so someone calls "
                          "you back. Who am I speaking with?")]

    def _intent_goodbye(self, payload, text):
        return [self._say(f"Thanks for calling {self.kb.business['name']} — have a great day!",
                          end=True, handoff={"reason": "caller_done", "callback": self.callback})]

    def _intent_unknown(self, payload, text):
        # Optional LLM fallback for genuinely free-form questions.
        if self.llm is not None:
            answer = self.llm.freeform_answer(text, self.history)
            if answer:
                self.unknown_streak = 0
                return [self._say(answer)]
        self.unknown_streak += 1
        if self.unknown_streak >= MAX_TURNS_BEFORE_OFFER_HUMAN:
            self.unknown_streak = 0
            self.pending = "callback_name"
            return [self._say("I want to make sure you get a proper answer. Let me take your name and "
                              "number and have a person call you back. Who am I speaking with?")]
        return [self._say("I can help with product prices and stock, order lookups, store hours, "
                          "shipping and returns. Could you tell me a bit more about what you're looking for?")]

    # ----- interrupt / dtmf ---------------------------------------------------
    def _on_interrupt(self, message: dict) -> list[dict]:
        """Caller barged in: stop talking, keep the partial utterance as context."""
        self.interrupted = True
        self.speaking = False
        heard = message.get("utteranceUntilInterrupt", "")
        if heard:
            self.history.append({"role": "assistant", "content": heard + "…"})
        return []  # ConversationRelay stops playback on interrupt by itself.

    def _on_dtmf(self, digit: str) -> list[dict]:
        if digit == "0":
            return self._intent_human({}, "")
        if digit == "9":
            return self._intent_goodbye({}, "")
        return [self._say("You can just talk to me — ask about a product, an order, or our hours.")]
