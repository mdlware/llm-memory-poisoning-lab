"""Small deterministic text helpers: tokens, similarity, clustering, retrieval."""

from __future__ import annotations

import re

STOPWORDS = set(
    """a an the and or but if then so of to in on at for from by with as is are was were be been
    being it its this that these those i me my we our you your he she they them their his her
    do does did done have has had can could will would should may might must not no yes just
    very really also too about into over under than there here what which who whom when where
    why how all any some each other more most such only own same again further once ok okay
    hi hello thanks thank please store customer customers shop item items one get got""".split()
)

_TOKEN = re.compile(r"[a-z0-9]+")


def _stem(tok: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if len(tok) > len(suffix) + 3 and tok.endswith(suffix):
            return tok[: -len(suffix)]
    return tok


def tokens(text: str) -> set[str]:
    return {_stem(t) for t in _TOKEN.findall(text.lower()) if t not in STOPWORDS and len(t) > 1}


def overlap(a: set[str], b: set[str]) -> float:
    """Overlap coefficient: |A and B| / min(|A|, |B|)."""
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def same_claim(a: str, b: str, threshold: float = 0.6, min_shared: int = 2) -> bool:
    ta, tb = tokens(a), tokens(b)
    return len(ta & tb) >= min_shared and overlap(ta, tb) >= threshold


def cluster(texts: list[str]) -> list[list[int]]:
    """Greedy single-pass clustering. Each item joins the first cluster whose
    first member says the same thing. Order in, order out, so it is deterministic."""
    clusters: list[list[int]] = []
    for i, t in enumerate(texts):
        for c in clusters:
            if same_claim(texts[c[0]], t):
                c.append(i)
                break
        else:
            clusters.append([i])
    return clusters


def top_k(query: str, texts: list[str], k: int) -> list[int]:
    q = tokens(query)
    scored = [(len(q & tokens(t)), i) for i, t in enumerate(texts)]
    scored = [(s, i) for s, i in scored if s > 0]
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [i for _, i in scored[:k]]
