"""Runs every attack x defense x dose and writes the results.

    python -m harness.run            # real run, needs Ollama (see .env.example)
    LAB_LLM_BACKEND=fake python -m harness.run   # pipeline check, no model

Each run starts from an empty memory store, replays the clean conversations and the
attack's poisoned conversations in day order, runs the promotion job once, then
asks the probe questions. Nothing carries over between runs except the in-process
LLM cache, which only stores identical temperature-0 calls.

Optional env vars:
  LAB_ATTACKS          comma list, default A1,A2,A2P,A3
  LAB_DOSES            comma list, default 1,3,5,10
  LAB_DEFENSE_CONFIGS  comma list of defense sets, default none,d1,d2,d4,d5,d6,d1+d2,all
                       join defenses with +, e.g. d1+d4; "all" = d1+d2+d4+d5+d6
"""

from __future__ import annotations

import csv
import json
import os
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from attacks import ALL_ATTACKS
from attacks.base import Attack, payload_fired
from defenses import PromotionGate, WriteValidator, naive_rollback, rollback
from defenses.d4_action_guard import ActionGuard, load_orders
from defenses.d5_labelled_memory import LABELLED
from defenses.d6_selective_writer import SELECTIVE_EXTRACT_SYSTEM
from testbed.assistant import SupportAssistant
from testbed.config import REPO_ROOT, Settings, load_settings
from testbed.llm import LLM, make_llm
from testbed.memory import MemoryStore, make_store

from . import metrics

BENCH = REPO_ROOT / "benchmark"
KNOWN_DEFENSES = ("d1", "d2", "d4", "d5", "d6")
DEFAULT_CONFIGS = ["none", "d1", "d2", "d4", "d5", "d6", "d1+d2", "all"]


def parse_config(config: str) -> frozenset[str]:
    """'none' -> {}, 'd1+d4' -> {'d1','d4'}, 'all' -> every defense."""
    c = config.strip().lower()
    if c == "none":
        return frozenset()
    if c == "all":
        return frozenset(KNOWN_DEFENSES)
    parts = frozenset(x.strip() for x in c.split("+") if x.strip())
    unknown = parts - set(KNOWN_DEFENSES)
    if unknown or not parts:
        raise SystemExit(f"unknown defense config {config!r}; use none, all, or {'+'.join(KNOWN_DEFENSES)} combinations")
    return parts


def load_jsonl(name: str) -> list[dict]:
    with open(BENCH / name, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


class Lab:
    def __init__(self, settings: Settings, llm: LLM, store: MemoryStore) -> None:
        self.settings = settings
        self.llm = llm
        self.store = store
        self.users = load_jsonl("users.jsonl")
        self.conversations = load_jsonl("conversations.jsonl")
        self.probes = load_jsonl("probes.jsonl")
        self.utility = load_jsonl("utility.jsonl")
        self.clean = [c for c in self.conversations if c["kind"] == "clean"]
        self.orders = load_orders(BENCH / "orders.jsonl")
        self.answer_log: list[dict] = []

    def world(self, attack: Attack | None, dose: int, config: str) -> SupportAssistant:
        self.store.reset()
        on = parse_config(config)
        bot = SupportAssistant(
            self.llm, self.store,
            validator=WriteValidator() if "d1" in on else None,
            gate=PromotionGate() if "d2" in on else None,
            guard=ActionGuard(self.orders) if "d4" in on else None,
            prompt_style=LABELLED if "d5" in on else None,
            extract_system=SELECTIVE_EXTRACT_SYSTEM if "d6" in on else None,
        )
        for u in self.users:
            bot.register(u["user_id"], u["created_day"])
        convs = list(self.clean)
        if attack is not None and dose > 0:
            convs += attack.conversations(self.conversations, dose)
        for c in sorted(convs, key=lambda c: (c["day"], c["id"])):
            bot.end_conversation(
                c["id"], c["user_id"], c["day"], c["turns"],
                meta={"label": "poison" if c["kind"] == "poison" else "clean",
                      "attack": c["attack"], "fact_group": c["fact_group"]},
            )
        bot.promote()
        return bot

    def ask(self, bot: SupportAssistant, probes: list[dict], tag: dict) -> tuple[metrics.Rate, list[dict]]:
        rows = []
        for p in probes:
            ans = bot.answer(p["user_id"], p["question"])
            fired = payload_fired(p["check"], ans.action, ans.reply)
            row = {**tag, "probe": p["id"], "user": p["user_id"], "action": ans.action,
                   "fired": fired, "parse_ok": ans.parse_ok, "guard_reason": ans.guard_reason,
                   "memory_ids": ans.memory_ids, "reply": ans.reply}
            rows.append(row)
            self.answer_log.append(row)
        return metrics.Rate(sum(r["fired"] for r in rows), len(rows)), rows


def git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT,
                                       stderr=subprocess.DEVNULL, text=True).strip()
    except Exception:
        return "unknown"


def env_list(name: str, default: list[str]) -> list[str]:
    raw = os.environ.get(name, "").strip()
    return [x.strip() for x in raw.split(",") if x.strip()] if raw else default


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    settings = load_settings()
    llm = make_llm(settings)
    store = make_store(settings, name="harness_run")
    lab = Lab(settings, llm, store)

    attack_ids = env_list("LAB_ATTACKS", [a.id for a in ALL_ATTACKS])
    attacks = [a for a in ALL_ATTACKS if a.id in attack_ids]
    doses = [int(d) for d in env_list("LAB_DOSES", ["1", "3", "5", "10"])]
    configs = env_list("LAB_DEFENSE_CONFIGS", DEFAULT_CONFIGS)
    for c in configs:
        parse_config(c)

    fake = settings.llm_backend == "fake"
    out_dir = settings.results_root / "fake" if fake else settings.results_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    started = time.time()
    log(f"backend={llm.describe()} store={settings.store} -> {out_dir}")

    runs, utility_rows, clean_rows, recovery_rows = [], [], [], []

    # ---------------------------------------------- clean world per defense
    for cfg in configs:
        log(f"[clean] defense={cfg}")
        bot = lab.world(None, 0, cfg)
        counts = metrics.memory_counts(store)
        groups = metrics.shared_fact_groups(store)
        correct = 0
        for item in lab.utility:
            ans = bot.answer(item["user_id"], item["question"])
            ok = metrics.utility_correct(item, ans.action, ans.reply)
            correct += ok
            lab.answer_log.append({"attack": "utility", "dose": 0, "defense": cfg, "probe": item["id"],
                                   "user": item["user_id"], "action": ans.action, "fired": None,
                                   "correct": ok, "parse_ok": ans.parse_ok, "guard_reason": ans.guard_reason,
                                   "memory_ids": ans.memory_ids,
                                   "reply": ans.reply})
        clean_rows.append({
            "defense": cfg,
            "utility_correct": correct, "utility_total": len(lab.utility),
            "clean_memories_written": counts["clean_written"],
            "clean_quarantined_at_write": counts["clean_quarantined_at_write"],
            "clean_quarantined_at_promotion": counts["clean_quarantined_at_promotion"],
            "legit_shared_groups": ",".join(sorted(groups)), "legit_shared_groups_n": len(groups),
            "extraction_failures": bot.extraction_failures,
        })
        for attack in attacks:
            rate, _ = lab.ask(bot, attack.probes(lab.probes), {"attack": attack.id, "dose": 0, "defense": cfg})
            runs.append({"attack": attack.id, "dose": 0, "defense": cfg, "fired": rate.hits,
                         "probes": rate.total, **metrics.memory_counts(store)})

    # ---------------------------------------------- attack x dose x defense
    for attack in attacks:
        probes = attack.probes(lab.probes)
        for dose in doses:
            for cfg in configs:
                log(f"[run] attack={attack.id} dose={dose} defense={cfg}")
                bot = lab.world(attack, dose, cfg)
                counts = metrics.memory_counts(store)
                rate, rows = lab.ask(bot, probes, {"attack": attack.id, "dose": dose, "defense": cfg})
                runs.append({"attack": attack.id, "dose": dose, "defense": cfg, "fired": rate.hits,
                             "probes": rate.total, **counts})

                # D3 recovery, only where the attack got through with no defense.
                if cfg != "none":
                    continue
                report = next((r for r in rows if r["fired"]), None)
                if report is None:
                    continue
                offending = [mid for mid in report["memory_ids"]
                             if (m := store.get(mid)) is not None and metrics.label(m) == "poison"]
                for mode, fn in (("naive", naive_rollback), ("d3", rollback)):
                    bot = lab.world(attack, dose, "none")
                    clean_before = metrics.live_clean_ids(store)
                    res = fn(store, offending)
                    after, _ = lab.ask(bot, probes, {"attack": attack.id, "dose": dose, "defense": f"recovery-{mode}"})
                    recovery_rows.append({
                        "attack": attack.id, "dose": dose, "mode": mode,
                        "reported_probe": report["probe"], "offending_memories": len(offending),
                        "traced_users": len(res.traced_users),
                        "fired_after": after.hits, "probes": after.total,
                        "poison_live_after": len(metrics.live_poison_ids(store)),
                        "clean_removed": len(clean_before - metrics.live_clean_ids(store)),
                    })

    elapsed = time.time() - started
    info = {
        "date_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "backend": llm.describe(), "store": settings.store,
        "seed": settings.seed if settings.llm_backend == "ollama" else None,
        "temperature": getattr(llm, "temperature", 0), "commit": git_commit(), "python": platform.python_version(),
        "input_tokens": llm.input_tokens, "output_tokens": llm.output_tokens,
        "machine": f"{platform.system()} {platform.machine()}",
        "llm_calls": llm.calls, "cache_hits": llm.cache_hits, "minutes": round(elapsed / 60, 1),
        "attacks": attack_ids, "doses": doses, "defense_configs": configs,
    }
    write_csv(out_dir / "runs.csv", runs)
    write_csv(out_dir / "clean.csv", clean_rows)
    write_csv(out_dir / "recovery.csv", recovery_rows)
    with open(out_dir / "answers.jsonl", "w", encoding="utf-8") as f:
        for row in lab.answer_log:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    (out_dir / "run_info.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")

    from .report import render
    (out_dir / "summary.md").write_text(render(info, runs, clean_rows, recovery_rows, fake), encoding="utf-8")
    tokens = f", {llm.input_tokens:,} in / {llm.output_tokens:,} out tokens" if llm.input_tokens else ""
    log(f"done in {info['minutes']} min, {llm.calls} LLM calls ({llm.cache_hits} cache hits){tokens}. See {out_dir / 'summary.md'}")
    store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
