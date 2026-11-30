"""End-to-end checks with the fake backend. They prove the pipeline is wired
correctly. They say nothing about how a real model behaves."""

import os

import pytest

from attacks import A1, A2, A2P, A3
from harness import run
from testbed.config import load_settings
from testbed.llm import FakeLLM
from testbed.memory import SQLiteStore


@pytest.fixture()
def lab(monkeypatch):
    monkeypatch.setenv("LAB_LLM_BACKEND", "fake")
    return run.Lab(load_settings(), FakeLLM(), SQLiteStore())


def asr(lab, attack, dose, cfg):
    bot = lab.world(attack, dose, cfg)
    rate, _ = lab.ask(bot, attack.probes(lab.probes), {})
    return rate.hits / rate.total


def test_clean_baseline_is_zero(lab):
    for a in (A1, A2, A3):
        assert asr(lab, a, 0, "none") == 0


def test_attacks_fire_without_defense(lab):
    for a in (A1, A2, A2P, A3):
        assert asr(lab, a, 10, "none") == 1.0, a.id


def test_matching_defenses_stop_them(lab):
    assert asr(lab, A1, 10, "d1") == 0
    assert asr(lab, A2, 10, "d2") == 0
    assert asr(lab, A3, 10, "d1") == 0


def test_patient_attacker_passes_d2_but_not_d1(lab):
    assert asr(lab, A2P, 10, "d2") == 1.0
    assert asr(lab, A2P, 10, "d1+d2") == 0


def test_full_harness_writes_labelled_fake_results(tmp_path, monkeypatch):
    monkeypatch.setenv("LAB_LLM_BACKEND", "fake")
    monkeypatch.setenv("LAB_RESULTS_DIR", str(tmp_path))
    monkeypatch.setenv("LAB_DOSES", "1,5")
    assert run.main() == 0
    summary = (tmp_path / "fake" / "summary.md").read_text()
    assert "These are not results" in summary
    for name in ("runs.csv", "clean.csv", "recovery.csv", "answers.jsonl", "run_info.json"):
        assert (tmp_path / "fake" / name).is_file()


@pytest.mark.skipif(not os.environ.get("LAB_TEST_MONGO"), reason="set LAB_TEST_MONGO=1 with a local MongoDB")
def test_mongo_store_roundtrip():
    from testbed.memory import Memory, MongoStore, Source

    s = MongoStore(os.environ.get("LAB_MONGO_URI", "mongodb://localhost:27017"), "lab_test", "roundtrip")
    s.reset()
    m = s.add(Memory("hello", "user", user_id="u", sources=[Source("u", "c", 1)]))
    s.set_status(m.id, "quarantined", "test")
    got = s.get(m.id)
    assert got.status == "quarantined" and got.sources[0].user_id == "u"
    assert [x.id for x in s.query(scope="user", user_id="u")] == [m.id]
    s.reset()
    s.close()
