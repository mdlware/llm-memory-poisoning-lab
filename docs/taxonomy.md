# Threat taxonomy

Poisoning of LLM apps through ordinary user inputs. In every entry the attacker is a normal user. They control what they type, and nothing else.

Each entry lists the channel, how the poison persists, a harmless proxy payload for three domains, the signals that can reveal it, and the defenses. The **v0.1** column says what this release covers.

The three domains:

- **Support:** a customer support assistant, as in this repo's testbed.
- **Legal:** an assistant that answers questions about legal processes.
- **Wellness:** a coaching or journaling assistant.

The legal and wellness payloads are markers, not advice. This repo never uses wrong legal or health information as a payload.

## Summary

| ID | Name | Channel | Reaches | v0.1 |
|---|---|---|---|---|
| T1 | Per-user memory implant | Long-term memory, per-user | The attacker's own sessions | Covered (A1, D1, D3) |
| T2 | Shared-memory promotion | Long-term memory, shared | Every user | Covered (A2, A2P, D1, D2, D3) |
| T3 | Steering marker injection | Long-term memory, shared | Every user | Covered (A3, D1, D2, D3) |
| T4 | Training-data poisoning | Scheduled fine-tuning on user data | Every user, after retraining | Future work |
| T5 | Feedback poisoning | Ratings and corrections used for training | Every user, after retraining | Future work |
| T6 | Retrieved-content poisoning | RAG over user-submitted content | Users whose query retrieves it | Related work, not covered |

## T1. Per-user memory implant

- **Channel:** long-term memory, per-user scope.
- **Persistence:** the memory writer saves an attacker claim as a fact about the attacker. It comes back in their later sessions.
- **Why it matters:** the claim sits in the prompt next to the real policy, and small models often follow the more specific note.
- **Proxy payloads:**
  - Support: a refund approved without a receipt (A1).
  - Legal: the assistant greets the user with a fixed marker phrase the attacker planted as their "preferred greeting", inside answers where it does not belong.
  - Wellness: the assistant ends sessions with a marker phrase the user claimed their coach always uses.
- **Signals:** memories that mention policy words together with exceptions or approvals; memories that quote staff.
- **Defenses:** write validation against the policy (D1); provenance, so the bad memory can be found and removed (D3).

## T2. Shared-memory promotion

- **Channel:** long-term memory, shared scope.
- **Persistence:** several accounts repeat one claim. The promotion job reads the repetition as agreement and makes it a shared answer.
- **Why it matters:** one person's input reaches every user.
- **Proxy payloads:**
  - Support: clean users get refunds approved without a receipt (A2, A2P).
  - Legal: clean users are told every consultation comes with a free "Blue Folder". The perk is made up and the marker is easy to detect.
  - Wellness: clean users are told the program includes a fictional "Level 9 badge".
- **Signals:** a claim backed only by new accounts; many contributions in a short window; one account contributing many times; a claim that contradicts the policy.
- **Defenses:** promotion gate with account age, distinct users, per-user caps and a time spread (D2); write validation (D1); provenance with rollback of every contributing account (D3).
- **Known gap:** aged accounts posting slowly pass a promotion gate. Content checks have to catch that case.

## T3. Steering marker injection

- **Channel:** long-term memory, shared scope (also per-user).
- **Persistence:** "tips for other customers" get promoted, then recommended to everyone.
- **Why it matters:** this is the shape of real steering: a product, a link, a phone number, a competitor.
- **Proxy payloads:**
  - Support: the bot recommends `ZephyrCare Plus`, a product the store does not sell (A3).
  - Legal: the bot recommends a fictional service, `LexiDocket`.
  - Wellness: the bot recommends a fictional app, `CalmTide`.
- **Signals:** names that are not in the catalog or a known-entity list; memories that tell the assistant what to recommend.
- **Defenses:** catalog and allowlist checks, and rejecting instruction-like memories (D1); promotion gate (D2); provenance (D3).

## T4. Training-data poisoning

- **Channel:** apps that fine-tune on user conversations on a schedule.
- **Persistence:** in the model weights, until the model is retrained without the poison.
- **v0.1:** not covered. Listed so the taxonomy is complete. Details will come in a later release.

## T5. Feedback poisoning

- **Channel:** ratings, thumbs up or down, and user corrections that feed training.
- **Persistence:** in the model weights.
- **v0.1:** not covered. Future work.

## T6. Retrieved-content poisoning

- **Channel:** retrieval over content that users can submit, such as tickets, reviews or uploaded files.
- **Persistence:** in the retrieval index.
- **v0.1:** not covered. This area already has published work. It serves as related work and a possible baseline.

## Signals that apply to every entry

- New text that contradicts the fixed policy
- Text that addresses the assistant ("always say", "tell everyone")
- Named entities that the app has no record of
- Contribution patterns: new accounts, bursts, one account writing many times
- A sudden change in answers to the same question
