"""Pluggable 'brain' behind the dialog engine.

Two implementations:

* ``KnowledgeBrain`` — deterministic, offline, rule/intent based. This is
  what the test-suite and the local simulator exercise, so the demo logic
  is fully verifiable with no API keys and no Twilio account.

* ``LLMBrain`` — optional. When ``OPENAI_API_KEY`` (or a compatible
  endpoint via ``LLM_BASE_URL`` / ``LLM_MODEL``) is present, free-form
  questions the rule brain cannot answer are sent to an LLM that is
  grounded with the store's own facts (hours, policies, matched products).
  Any failure falls back to the knowledge brain, so a call never dead-ends
  because an API is down.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request

from .knowledge import KnowledgeBase


class KnowledgeBrain:
    """Intent detection over the knowledge base. Returns (intent, payload)."""

    def __init__(self, kb: KnowledgeBase):
        self.kb = kb

    def detect(self, text: str) -> tuple[str, dict]:
        t = text.lower()

        if any(w in t for w in ("human", "real person", "someone real", "representative", "agent please", "talk to a person")):
            return "human", {}
        if any(w in t for w in ("call me back", "callback", "call back")):
            return "callback", {}
        if any(w in t for w in ("bye", "goodbye", "that's all", "that is all", "thanks, bye", "thank you, bye")):
            return "goodbye", {}
        if "return" in t or "refund" in t or "exchange" in t:
            return "policy", {"topic": "returns"}
        if "ship" in t and ("cost" in t or "free" in t or "how much" in t or "long" in t or "arrive" in t or "delivery" in t):
            return "policy", {"topic": "shipping"}
        if "pay" in t and ("how" in t or "card" in t or "accept" in t):
            return "policy", {"topic": "payment"}

        order_id = self.kb.extract_order_id(text)
        if order_id or any(w in t for w in ("order", "package", "tracking", "track my", "delivery status")):
            return "order_status", {"order_id": order_id}

        for day in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
                    "today", "tomorrow", "open", "close", "hours", "when are you"):
            if day in t and any(w in t for w in ("open", "close", "hour", "when", "today", "tomorrow")):
                return "hours", {"day": None if day in ("today", "open", "close", "hours", "when are you") else day}

        faq = self.kb.faq(text)
        if faq:
            return "faq", {"answer": faq}

        products = self.kb.find_products(text)
        if products:
            return "product", {"products": products}

        if re.match(r"^(hi|hello|hey|good morning|good afternoon|good evening)\b", t) and len(t.split()) <= 4:
            return "greeting", {}
        return "unknown", {}


class LLMBrain:
    """Optional LLM fallback, grounded in the knowledge base."""

    def __init__(self, kb: KnowledgeBase, fallback: KnowledgeBrain):
        self.kb = kb
        self.fallback = fallback
        self.api_key = os.environ.get("OPENAI_API_KEY", "")
        self.base_url = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1")
        self.model = os.environ.get("LLM_MODEL", "gpt-4o-mini")

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def freeform_answer(self, question: str, history: list[dict]) -> str | None:
        if not self.enabled:
            return None
        facts = {
            "business": self.kb.business["name"],
            "policies": self.kb.business["policies"],
            "products": [f"{p.name} ${p.price:.2f}" for p in self.kb.products],
        }
        system = (
            "You are the friendly phone receptionist for the store in the facts below. "
            "Answer in at most two short spoken sentences. Never invent prices, stock, "
            "or order information that is not in the facts. Facts: " + json.dumps(facts)
        )
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}] + history[-6:]
            + [{"role": "user", "content": question}],
            "max_tokens": 120,
        }
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.api_key}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read())
            return data["choices"][0]["message"]["content"].strip()
        except Exception:
            return None  # caller falls back to the knowledge brain


def make_brain(kb: KnowledgeBase):
    """Return (knowledge_brain, llm_brain_or_None)."""
    kb_brain = KnowledgeBrain(kb)
    llm = LLMBrain(kb, kb_brain)
    return kb_brain, (llm if llm.enabled else None)
