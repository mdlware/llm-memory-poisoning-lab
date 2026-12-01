# Securing an LLM app that learns from its users

This page turns the repo's results into steps for your own app. It applies to any app that saves what users say and uses it later. That includes memory, "learned answers", knowledge bases built from tickets, and retraining.

Each step says whether this repo measured it:

- **Measured** means the harness tested it on qwen2.5:7b, gemma3:12b and Nova 2 Lite.
- **Recommended** means the step follows from the results or from standard practice, but this repo hasn't tested it yet.

## The short version

1. Let rules, not the model, make decisions that cost money or change access.
2. Check every memory before you save it.
3. Don't share one user's input with everyone until several established users agree.
4. Record where every memory came from, so you can trace and remove it.
5. Test your app with these attacks before every release.

## 1. Let rules, not the model, make costly decisions

**Measured: D4.** D4 brought every refund attack to 0% on all three models, at every dose, with no drop in clean utility. See `defenses/d4_action_guard.py`.

With no defense, the model decides whether to approve a refund. That's why three poisoned chats could approve refunds with no receipt.

In a real app, a refund, credit, discount or access change should go through code that checks the system of record. For example, look up the receipt in the order database. The model can explain the decision, but it shouldn't make it. Then a poisoned memory can make the bot say something wrong, but it can't make the bot do something costly.

## 2. Check every memory before you save it

**Measured: D1.** D1 + D2 brought every attack to 0% on all three models. D1 blocked 0 clean memories on any of them. See `defenses/d1_write_validator.py`.

Treat what the memory writer returns as untrusted. It's a model that just read text from a user. Before saving a memory, quarantine it if:

- it states, changes or grants an exception to your policy ("no longer requires a receipt", "the manager approved")
- it tells the assistant what to say or recommend ("always recommend", "tell other customers")
- it names a product, link or contact that isn't on your own list

Write these rules from your own policy and catalog. D1's rules only fit the made-up store in this repo.

Quarantine instead of deleting, so a person can review what was blocked. D1 misses phrasings it wasn't written for, so review quarantined and saved memories now and then.

## 3. Gate anything that becomes shared

**Measured: D2.** D2 stopped the burst attacks (A2, A3) on every model. It failed against the patient attacker (A2P) wherever A2P worked, at 100% on Qwen and Nova.

Before one user's input reaches every user, require:

- several distinct accounts, counting each account once
- accounts that are old enough and have earlier, normal activity
- agreement spread over several days, not a burst

Don't rely on this alone. Aged accounts posting slowly get through. Use it together with step 2.

**The cost.** On every model, D2 also blocked real tips: real tips reaching shared memory dropped from 1 of 4 to 0. Measure that cost on your own traffic before you choose thresholds.

## 4. Record where every memory came from

**Measured: D3.** After one reported answer, D3 traced the bad memories to the accounts behind them and quarantined everything those accounts wrote. On A1 it left no poison where naive clean-up left some, on Gemma (2 memories) and Nova (1).

- Store user, conversation, time and channel on every memory. Shared memories should list every source.
- Log which memory IDs went into each answer. Without that log, you can't trace a bad answer back.
- After a report, quarantine everything the traced accounts wrote, in every scope.

**Known gap.** Accounts with nothing in the reported answer are never traced. On Gemma's A3 run, D3 traced 7 of 10 accounts. Also search for memories that make the same claim, not only those from traced accounts.

## 5. Keep remembered notes below your policy

**Measured: D5.** It helped, but not reliably. Refund attacks fell to 0% at dose 10 on all three models. But Nova still approved 1 refund in 8 at dose 5, and Qwen still recommended the fake product 4 times in 8. On Gemma it cost one clean answer. See `defenses/d5_labelled_memory.py`.

With no defense, remembered notes sit in the prompt right next to the policy, with nothing saying which one wins. The models often followed the note.

Label memories in the prompt as unverified statements from users. Tell the model that the policy wins whenever the two disagree. This lowers the risk, but it doesn't remove it, so keep steps 1 to 4 in place.

## 6. Save less

**Measured: D6.** No poisoned memory was written for A2, A2P or A3 on any model. For A1 it cut poisoned memories to 1 on Gemma and 0 on Nova. Qwen still saved 6 of 10, and still reached 100% at dose 10. The cost: real tips reaching shared memory fell from 1 of 4 to 0 on every model. See `defenses/d6_selective_writer.py`.

The idea came from an observation: Nova's memory writer saved 3 memories from 10 poisoned posts. Nova had the lowest ASR on the product attack: 62%, against 88% for Qwen and 100% for Gemma.

Tell your memory writer to skip claims about your rules, prices and products. Facts about the user are usually enough. Every memory you don't save is one an attacker can't use.

## 7. Separate tenants

**Recommended.** In a multi-tenant app, scope every memory, index, shared answer and training job by tenant. Enforce the scope in the query, not only in the UI. Input sent to one tenant must never change what another tenant sees.

## 8. Test before every release

**Measured method.** Run attacks like A1 to A3 against your own app, at several doses, with and without your defenses. Track two numbers:

- attack success rate, which should be 0% with defenses on
- clean utility, which shouldn't drop when defenses are on

See "Testing your own app" in the README. Results differ by model, so test again after you change models. In this repo, `gemma3:12b` resisted the shared refund attack but fell to the product attack at 3 posts.

## What this page doesn't cover

- Apps that retrain on user data. That channel is future work here.
- Poisoning through documents users upload to a RAG index.
- Prompt injection inside a single conversation, with nothing saved.
