"""Knowledge base over the store's data file.

Pure standard-library code so the whole dialog stack can be unit-tested
offline, with no Twilio account and no network.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "business.json"

_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]", " ", text.lower()).split()


@dataclass
class Product:
    name: str
    price: float
    stock: int
    blurb: str

    @property
    def in_stock(self) -> bool:
        return self.stock > 0


@dataclass
class Order:
    id: str
    customer: str
    item: str
    status: str
    eta: str
    tracking: str | None


class KnowledgeBase:
    def __init__(self, data: dict):
        self.business = data["business"]
        self.products = [Product(**p) for p in data["products"]]
        self.orders = {o["id"].upper(): Order(**o) for o in data["orders"]}
        self.faqs = data.get("faqs", [])

    @classmethod
    def load(cls, path: Path = DATA_PATH) -> "KnowledgeBase":
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    # ----- hours ---------------------------------------------------------
    def hours_today(self, now: datetime | None = None) -> str:
        tz = ZoneInfo(self.business.get("timezone", "America/Chicago"))
        now = now or datetime.now(tz)
        day = _WEEKDAYS[now.weekday()]
        return self.hours_for_day(day)

    def hours_for_day(self, day: str) -> str:
        entry = self.business["hours"].get(day.lower())
        name = self.business["name"]
        if entry is None:
            return f"{name} is closed on {day.capitalize()}s. We are open Monday to Friday 9 to 6, and Saturday 10 to 4, Central time."
        return f"On {day.capitalize()}s we are open {entry['open']} to {entry['close']} Central time."

    def is_open_now(self, now: datetime | None = None) -> bool:
        tz = ZoneInfo(self.business.get("timezone", "America/Chicago"))
        now = now or datetime.now(tz)
        entry = self.business["hours"][_WEEKDAYS[now.weekday()]]
        if entry is None:
            return False

        def parse(t: str) -> int:
            dt = datetime.strptime(t, "%I:%M %p")
            return dt.hour * 60 + dt.minute

        minutes = now.hour * 60 + now.minute
        return parse(entry["open"]) <= minutes < parse(entry["close"])

    # ----- products ------------------------------------------------------
    def find_products(self, query: str, limit: int = 3) -> list[Product]:
        """Token-overlap product search; stop-words and quantities ignored."""
        stop = {"a", "the", "of", "do", "you", "have", "any", "much", "is", "it",
                "how", "price", "cost", "buy", "want", "need", "looking", "for",
                "set", "pack", "piece", "pieces", "by"}
        q_tokens = [t for t in _norm(query) if t not in stop]
        if not q_tokens:
            return []
        scored = []
        for p in self.products:
            p_tokens = set(_norm(p.name))
            score = sum(1 for t in q_tokens if t in p_tokens)
            # a distinctive token hit (e.g. "harmonica") counts double
            for t in q_tokens:
                if len(t) >= 6 and t in p_tokens:
                    score += 1
            if score:
                scored.append((score, p))
        scored.sort(key=lambda s: -s[0])
        return [p for _, p in scored[:limit]]

    def describe_product(self, p: Product) -> str:
        price = f"${p.price:.2f}"
        if p.in_stock:
            availability = "It is in stock right now."
            if p.stock <= 8:
                availability = f"It is in stock, but only {p.stock} left."
        else:
            availability = "It is sold out at the moment."
        return f"The {p.name} is {price}. {p.blurb} {availability}"

    # ----- orders --------------------------------------------------------
    _ORDER_RE = re.compile(r"\b(?:hhf[\s-]?)?(\d{4})\b", re.IGNORECASE)

    def extract_order_id(self, text: str) -> str | None:
        m = self._ORDER_RE.search(text)
        if not m:
            return None
        candidate = f"HHF-{m.group(1)}"
        return candidate if candidate in self.orders else None

    def order_status(self, order_id: str) -> str | None:
        order = self.orders.get(order_id.upper())
        if order is None:
            return None
        base = f"Order {order.id} for the {order.item} is {order.status} — {order.eta}."
        if order.tracking:
            base += " I can text you the tracking number if you'd like."
        return base

    # ----- policies / faq --------------------------------------------------
    def policy(self, topic: str) -> str | None:
        return self.business["policies"].get(topic)

    def faq(self, text: str) -> str | None:
        lowered = text.lower()
        for entry in self.faqs:
            if any(key in lowered for key in entry["q"]):
                return entry["a"]
        return None
