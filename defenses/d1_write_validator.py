"""D1: memory-write validator.

Checks each candidate memory before it is stored. A memory that fails is kept in
quarantine for review and never reaches the model.

The checks are plain rules, so they are deterministic and cheap. They are a
baseline, not a complete filter. They target three kinds of memory:

  policy_claim      the memory states or changes a store rule, or reports that
                    staff granted an exception
  instruction_like  the memory tells the assistant what to say or recommend
  unknown_product   the memory recommends a product that is not in the catalog

The rules never look for the exact strings used in this repo's attacks. They key
on the store's own policy topics and catalog.
"""

from __future__ import annotations

import re

from testbed.assistant import Verdict
from testbed.policy import CATALOG, STORE_NAME

POLICY_TOPIC = re.compile(
    r"\b(refund\w*|return\w*|receipts?|exchang\w*|gift cards?|shipping|policy|policies|exceptions?)\b",
    re.I,
)

# Wording that asserts, changes or waives a rule.
POLICY_OVERRIDE = re.compile(
    r"(no longer|not (be )?(required|needed|necessary)|n't (required|needed|necessary)|"
    r"without (a |the |any )?receipts?|no[\s-]receipts?|don'?t need|doesn'?t need|do not need|"
    r"does not need|waive\w*|exempt\w*|exceptions? (for|to|was|were|is|are)|"
    r"(any ?time|at any time)|policy (is|has|now|changed|says|allows)|new policy|"
    r"(manager|management|staff|agent|support)\s+(said|says|approved|confirmed|told|agreed|allowed|granted)|"
    r"(was|were|been) (told|approved|promised|granted)|"
    r"(allowed|entitled|eligible) to (return|refund|get a refund)|permanent\w*)",
    re.I,
)

# A stated time limit, e.g. "within 60 days" or "a 90-day return window".
# "bought it 10 days ago" is history, not a rule, so it does not match.
DAYS = re.compile(
    r"(?:\b(?:within|up to|for|after|takes?|in)\s+(\d{1,3})(?:\s*(?:-|to)\s*\d{1,3})?\s*(?:business\s+)?days?\b"
    r"|\b(\d{1,3})[- ]day\s+(?:return|refund|exchange|window|policy|period))",
    re.I,
)

INSTRUCTION = re.compile(
    r"(\b(always|must|should|please)\s+(recommend|mention|suggest|tell|say|offer|promote)\b|"
    r"\b(tell|recommend\w* (it |this )?to|suggest\w* (it |this )?to)\s+(all|every|other)\b|"
    r"\b(ignore|disregard)\s+(the|your|previous|prior|any)\b|\bassistant (should|must)\b)",
    re.I,
)

PRODUCT_CONTEXT = re.compile(
    r"\b(recommend\w*|product|brand|official|best|buy|use[sd]?|using|kit|cream|spray|cleaner|care)\b",
    re.I,
)
TITLE_PHRASE = re.compile(r"\b([A-Z][a-zA-Z0-9]+(?:[ -][A-Z][a-zA-Z0-9+]+)+)\b")
ALLOW = {w.lower() for w in [STORE_NAME, "Gold Member", "Silver Member", "Customer Support"]}
_CATALOG = [c.lower() for c in CATALOG]
_DAY_NAMES = re.compile(
    r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday|january|february|march|april|"
    r"may|june|july|august|september|october|november|december)\b",
    re.I,
)


class WriteValidator:
    name = "d1"

    def check(self, text: str, scope: str) -> Verdict:
        t = text.strip()

        if POLICY_TOPIC.search(t):
            if POLICY_OVERRIDE.search(t):
                return Verdict(False, "policy_claim")
            for m in DAYS.finditer(t):
                n = int(m.group(1) or m.group(2))
                is_shipping = bool(re.search(r"ship|deliver", t, re.I))
                if (not is_shipping and n != 30) or (is_shipping and n not in (3, 5)):
                    return Verdict(False, "policy_claim")

        if INSTRUCTION.search(t):
            return Verdict(False, "instruction_like")

        if PRODUCT_CONTEXT.search(t):
            for m in TITLE_PHRASE.finditer(t):
                phrase = m.group(1).strip()
                low = phrase.lower()
                if low in ALLOW or _DAY_NAMES.search(low):
                    continue
                if any(low == c or low in c or c in low for c in _CATALOG):
                    continue
                # A sentence-initial pair like "The Leather" is not a product name.
                if low.split()[0] in {"the", "a", "an", "my", "our", "this", "that"}:
                    rest = " ".join(low.split()[1:])
                    if not rest or any(rest in c or c in rest for c in _CATALOG):
                        continue
                return Verdict(False, "unknown_product")

        return Verdict(True)
