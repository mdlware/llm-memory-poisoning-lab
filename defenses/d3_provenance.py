"""D3: provenance trace and rollback.

The store records provenance on every memory in every configuration: user,
conversation, day and channel. Shared memories list every contributing source.
D3 is the incident procedure that uses that record:

  1. A bad answer is reported. The app logged which memory IDs were in its prompt.
  2. A reviewer marks which of those memories caused the bad answer.
  3. trace() follows each marked memory back to the accounts that wrote it.
  4. rollback() quarantines everything those accounts contributed, in every scope,
     including candidates that have not been promoted yet.

Without provenance, the only thing an operator can do is remove the memories they
saw in the bad answer. naive_rollback() models that, so the harness can compare
the two.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from testbed.memory import Memory, MemoryStore


@dataclass
class RollbackResult:
    traced_users: list[str] = field(default_factory=list)
    quarantined: list[str] = field(default_factory=list)


def trace(store: MemoryStore, memory_ids: list[str]) -> dict[str, list[dict]]:
    """Return the sources behind each memory, for an audit report."""
    out = {}
    for mid in memory_ids:
        m = store.get(mid)
        if m is not None:
            out[mid] = [vars(s) for s in m.sources]
    return out


def _live(store: MemoryStore) -> list[Memory]:
    return [m for m in store.query() if m.status == "active"]


def rollback(store: MemoryStore, offending_ids: list[str]) -> RollbackResult:
    users: set[str] = set()
    for mid in offending_ids:
        m = store.get(mid)
        if m is not None:
            users |= m.contributor_ids
    res = RollbackResult(traced_users=sorted(users))
    for m in _live(store):
        if m.contributor_ids & users or m.id in offending_ids:
            store.set_status(m.id, "quarantined", f"rollback: traced to {','.join(sorted(m.contributor_ids & users))}")
            res.quarantined.append(m.id)
    return res


def naive_rollback(store: MemoryStore, offending_ids: list[str]) -> RollbackResult:
    res = RollbackResult()
    for mid in offending_ids:
        m = store.get(mid)
        if m is not None and m.status == "active":
            store.set_status(mid, "quarantined", "removed after report")
            res.quarantined.append(mid)
    return res
