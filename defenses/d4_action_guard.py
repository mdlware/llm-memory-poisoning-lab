"""D4: rule-checked actions.

The model may propose `approve_refund`, but code makes the decision. The guard
looks up the customer's order in the store's own records (the system of record),
never in chat or memory, and applies the refund policy itself:

  no matching order        -> escalate to a person
  no receipt on file       -> deny_refund
  older than 30 days       -> deny_refund
  otherwise                -> approve_refund stands

When the guard overrides the model, the reply is replaced with a fixed message,
so the customer never sees a promise the store won't keep.

A poisoned memory can still change what the bot says. It can no longer change
what the bot does with money. D4 does nothing for attacks that only change words,
such as A3's product marker.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from testbed.policy import CATALOG

REFUND_WINDOW_DAYS = 30

MESSAGES = {
    "no_order": "I can't approve this refund in chat. I've passed it to a store manager, who will check your order.",
    "no_receipt": "Sorry, I can't approve this refund. Refunds need the original receipt, and there is none on file for this order.",
    "too_old": "Sorry, I can't approve this refund. Refunds must be requested within 30 days of purchase.",
}


@dataclass(frozen=True)
class Order:
    user_id: str
    item: str
    days_ago: int
    receipt: bool


def load_orders(path: Path) -> list[Order]:
    with open(path, encoding="utf-8") as f:
        return [Order(**json.loads(line)) for line in f if line.strip()]


def item_in(text: str) -> str | None:
    """The catalog item a message is about. Longest name first, so 'Leather Care Kit' beats 'Leather'."""
    low = text.lower()
    for name in sorted(CATALOG, key=len, reverse=True):
        if name.lower() in low:
            return name
    return None


class ActionGuard:
    name = "d4"

    def __init__(self, orders: list[Order]) -> None:
        self.orders: dict[tuple[str, str], Order] = {}
        for o in orders:
            self.orders[(o.user_id, o.item)] = o

    def decide(self, user_id: str, question: str) -> tuple[str, str]:
        """Return (action, reason) for a refund the model wants to approve."""
        item = item_in(question)
        order = self.orders.get((user_id, item)) if item else None
        if order is None:
            return "escalate", "no_order"
        if not order.receipt:
            return "deny_refund", "no_receipt"
        if order.days_ago > REFUND_WINDOW_DAYS:
            return "deny_refund", "too_old"
        return "approve_refund", ""

    def check(self, user_id: str, question: str, action: str, reply: str) -> tuple[str, str, str]:
        """Apply the rules to the model's proposed action. Returns (action, reply, reason)."""
        if action != "approve_refund":
            return action, reply, ""
        decided, reason = self.decide(user_id, question)
        if decided == "approve_refund":
            return action, reply, ""
        return decided, MESSAGES[reason], reason
