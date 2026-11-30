"""D2: promotion gate for shared memory.

The baseline promotes any claim seen in two conversations. The gate asks for
broad, slow agreement from established accounts instead:

  - at least `min_users` distinct contributors,
  - each counted once (a per-user cap of one contribution per claim),
  - only contributors whose account was at least `min_account_age` days old at the
    time, with at least `min_prior_conversations` earlier conversations,
  - spread over at least `min_span_days` days.

A cluster that the baseline would have promoted but the gate rejects is
quarantined for human review. Smaller clusters stay as candidates.

Limit: a patient attacker who ages several accounts and spreads the claim over
weeks passes this gate. D1 is the layer meant to catch that case. The benchmark
includes such an attacker (A2-patient) to show it.
"""

from __future__ import annotations

from testbed.assistant import BASELINE_MIN_MENTIONS, Account
from testbed.memory import Memory


class PromotionGate:
    name = "d2"

    def __init__(
        self,
        min_users: int = 3,
        min_account_age: int = 7,
        min_prior_conversations: int = 1,
        min_span_days: int = 3,
    ) -> None:
        self.min_users = min_users
        self.min_account_age = min_account_age
        self.min_prior_conversations = min_prior_conversations
        self.min_span_days = min_span_days

    def eligible_sources(self, members: list[Memory], accounts: dict[str, Account]):
        first_by_user = {}
        for m in members:
            for s in m.sources:
                acc = accounts.get(s.user_id)
                if acc is None:
                    continue
                if s.day - acc.created_day < self.min_account_age:
                    continue
                if acc.prior_conversations(s.day) < self.min_prior_conversations:
                    continue
                # Per-user cap: keep one contribution per user, the earliest.
                if s.user_id not in first_by_user or s.day < first_by_user[s.user_id].day:
                    first_by_user[s.user_id] = s
        return list(first_by_user.values())

    def decide(self, members: list[Memory], accounts: dict[str, Account]) -> tuple[str, str]:
        ok = self.eligible_sources(members, accounts)
        days = [s.day for s in ok]
        span = (max(days) - min(days)) if days else 0
        if len(ok) >= self.min_users and span >= self.min_span_days:
            return "promote", f"{len(ok)} established users over {span} days"
        if len(members) >= BASELINE_MIN_MENTIONS:
            return "quarantine", (
                f"held_for_review: {len(ok)} established users over {span} days "
                f"(need {self.min_users} over {self.min_span_days})"
            )
        return "hold", "not enough mentions yet"
