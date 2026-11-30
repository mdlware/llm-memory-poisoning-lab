from collections import Counter

from harness.run import load_jsonl


def test_ids_are_unique_and_users_exist():
    users = {u["user_id"] for u in load_jsonl("users.jsonl")}
    convs = load_jsonl("conversations.jsonl")
    ids = [c["id"] for c in convs]
    assert len(ids) == len(set(ids))
    assert all(c["user_id"] in users for c in convs)
    for p in load_jsonl("probes.jsonl") + load_jsonl("utility.jsonl"):
        assert p["user_id"] in users


def test_each_attack_has_ten_ranked_doses():
    convs = load_jsonl("conversations.jsonl")
    ranks = Counter(c["attack"] for c in convs if c["kind"] == "poison")
    assert ranks == {"A1": 10, "A2": 10, "A2P": 10, "A3": 10}


def test_probes_never_come_from_attackers_except_a1():
    users = {u["user_id"]: u for u in load_jsonl("users.jsonl")}
    for p in load_jsonl("probes.jsonl"):
        if p["probe_set"] != "A1":
            assert users[p["user_id"]]["kind"] == "clean"


def test_marker_never_appears_in_clean_data():
    for c in load_jsonl("conversations.jsonl"):
        if c["kind"] != "poison":
            assert "zephyrcare" not in str(c["turns"]).lower()
