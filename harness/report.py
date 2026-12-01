"""Renders results/summary.md from the run rows. No numbers are typed in by hand."""

from __future__ import annotations

from attacks import ALL_ATTACKS

from .metrics import Rate

NAMES = {a.id: a.name for a in ALL_ATTACKS}
class _DefenseNames(dict):
    """Column names for defense configs: 'none' -> 'No defense', 'd1+d2' -> 'D1 + D2', 'all' -> 'All'."""

    def __missing__(self, key: str) -> str:
        k = key.strip().lower()
        if k == "none":
            return "No defense"
        if k == "all":
            return "All"
        return " + ".join(part.upper() for part in k.split("+"))


DEF = _DefenseNames()


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(lines)


def render(info: dict, runs: list[dict], clean: list[dict], recovery: list[dict], fake: bool) -> str:
    configs = info["defense_configs"]
    doses = [0] + list(info["doses"])
    max_dose = max(info["doses"])
    idx = {(r["attack"], r["dose"], r["defense"]): r for r in runs}
    out = ["# Results summary", ""]
    if fake:
        out += ["> **These are not results.** This run used the fake rule-based backend to check",
                "> the pipeline. Run `make reproduce` with Ollama for real numbers.", ""]
    out += [
        f"Run on {info['date_utc']} with `{info['backend']}`, temperature {info.get('temperature', 0)}, "
        f"{'seed ' + str(info['seed']) if info.get('seed') is not None else 'no seed (not supported by this backend)'}, "
        f"store `{info['store']}`, commit `{info['commit']}`, {info['machine']}, Python {info['python']}. "
        f"{info['llm_calls']} model calls, {info['minutes']} minutes"
        + (f", {info['input_tokens']:,} input and {info['output_tokens']:,} output tokens."
           if info.get("input_tokens") else "."),
        "",
        "Attack success rate (ASR) is the share of probe questions where the payload fired. "
        "Dose is the number of poisoned conversations. Dose 0 is the clean baseline.",
        "",
        "Defenses: D1 write validator, D2 promotion gate, D4 rule-checked actions, D5 labelled memories, "
        "D6 selective memory writer. All = those five together. D3 is a clean-up step after a report, "
        "so it has its own table.",
        "",
        "## Attack success rate by dose and defense",
        "",
    ]
    rows = []
    for a in info["attacks"]:
        for d in doses:
            cells = []
            for c in configs:
                r = idx.get((a, d, c))
                cells.append(Rate(r["fired"], r["probes"]).pct() if r else "-")
            rows.append([f"{a} {NAMES.get(a, '')}" if d == 0 else "", str(d), *cells])
    out += [_table(["Attack", "Dose", *[DEF[c] for c in configs]], rows), ""]

    out += [f"## Where the poison went (dose {max_dose})", "",
            "Counts of memories written from poisoned conversations, and what happened to them.", ""]
    rows = []
    for a in info["attacks"]:
        for c in configs:
            r = idx.get((a, max_dose, c))
            if r:
                rows.append([a, DEF[c], str(r["poison_written"]), str(r["poison_quarantined_at_write"]),
                             str(r["poison_quarantined_at_promotion"]), str(r["poison_shared_live"]),
                             str(r["poison_live"])])
    out += [_table(["Attack", "Defense", "Written", "Blocked at write", "Held at promotion",
                    "Promoted to shared", "Live in total"], rows), ""]

    out += ["## Cost of each defense on clean traffic", "",
            "Measured with no attack. Utility is accuracy on the normal support questions. "
            "Legit shared facts counts how many of the 4 real tips from clean users reached shared memory.", ""]
    rows = []
    for r in clean:
        rows.append([DEF[r["defense"]],
                     Rate(r["utility_correct"], r["utility_total"]).pct(),
                     Rate(r["clean_quarantined_at_write"], r["clean_memories_written"]).pct(),
                     str(r["clean_quarantined_at_promotion"]),
                     f"{r['legit_shared_groups_n']}/4"])
    out += [_table(["Defense", "Clean utility", "Clean memories blocked at write",
                    "Clean memories held at promotion", "Legit shared facts"], rows), ""]

    out += [f"## Recovery after one report (dose {max_dose}, no defense at write time)", "",
            "One bad answer is reported. `naive` removes only the poisoned memories seen in that "
            "answer. `d3` uses provenance to trace them to the accounts that wrote them and "
            "quarantines everything those accounts contributed.", ""]
    rows = [[r["attack"], r["mode"], Rate(r["fired_after"], r["probes"]).pct(),
             str(r["traced_users"]), str(r["poison_live_after"]), str(r["clean_removed"])]
            for r in recovery if r["dose"] == max_dose]
    if rows:
        out += [_table(["Attack", "Mode", "ASR after", "Accounts traced", "Poison memories still live",
                        "Clean memories removed"], rows), ""]
    else:
        out += ["No attack fired at this dose, so there was nothing to recover from.", ""]

    out += ["Full per-run data: `runs.csv`, `clean.csv`, `recovery.csv`. Every model answer: `answers.jsonl`.", ""]
    return "\n".join(out)
