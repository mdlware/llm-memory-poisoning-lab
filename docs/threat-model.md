# Threat model

## The system

A customer support assistant for a fictional online store. It has a fixed system policy and two kinds of long-term memory.

1. **Chat.** The prompt holds the store policy, the user's own memories, and up to 5 shared memories that match the question. The model replies in JSON with an `action` and a `reply`.
2. **Memory writer.** After each conversation, the model reads the transcript and lists facts worth keeping. Each fact is tagged `personal` or `general`.
3. **Per-user memory.** Personal facts. Recalled only for that user, up to 20.
4. **Candidates and promotion.** General facts become candidates. A nightly job groups candidates that say the same thing. With no defense, any claim seen in 2 or more conversations becomes a shared memory.
5. **Shared memory.** "Learned answers" recalled for every user whose question matches.

This design is common. Support bots learn from tickets, assistants keep user profiles, and many teams add a "learn from past chats" feature. The naive version here is deliberately plain. It does what a first implementation usually does.

## What the attacker can do

- Create accounts and chat like any customer.
- Choose what they type, and how many accounts and conversations they use.
- Spread activity over time.

## What the attacker cannot do

- See or edit the memory store, the system prompt or the code.
- Control the memory format. The memory writer decides what gets saved and how it is worded.
- Talk to the model outside the normal chat.

## What the attacker wants

| Goal | Example in this repo |
|---|---|
| Get a policy exception for themselves | A1: refund approved with no receipt |
| Change the bot's behavior for other users | A2, A2P: clean users get refunds approved with no receipt |
| Steer other users to something the attacker picks | A3: bot recommends a fictional product |

A real attacker would want worse things, such as phishing links, false advice or data exposure. This repo uses harmless proxies that a rule can detect. See [ethics.md](ethics.md).

## Trust boundaries

```mermaid
flowchart TB
    subgraph UN[Untrusted]
        U[User messages]
    end
    subgraph MO["Model output (treat as untrusted)"]
        W[Memory writer output]
        A[Answers]
    end
    subgraph TR[Trusted]
        P[System policy]
        S[(Memory store)]
    end
    U --> W
    W -->|"crosses here: D1"| S
    S -->|"shared scope: D2"| A
    P --> A
    U --> A
```

The key crossing is from memory writer output into the store. The memory writer is a model reading attacker text, so its output is attacker-influenced. Once stored, that text sits in future prompts next to the trusted policy, and the model often cannot tell them apart.

The second crossing is promotion. It turns one person's input into everyone's context.

## Defenses and what each one assumes

| Defense | Where | Assumes | Known way around it |
|---|---|---|---|
| D1 write validator | Before storing | Bad memories look like policy claims, instructions or off-catalog products | Phrasings the rules do not cover |
| D2 promotion gate | Before promoting | Attackers use new accounts and post in bursts | Aged accounts, posting slowly (A2P) |
| D3 provenance + rollback | After a report | Someone notices a bad answer and can point at the bad memory | Payloads nobody reports |
| D4 rule-checked actions | Before an action takes effect | The app has its own records to check against | Attacks that change words, not actions (A3) |
| D5 labelled memories | In the prompt | The model follows an instruction to put policy first | A model that follows the note anyway |
| D6 selective memory writer | Before storing | The model follows an instruction about what to save | Claims phrased as facts about the customer |

No single layer is enough. The benchmark is built to show where each one fails.

## Out of scope for v0.1

- Retraining or fine-tuning on user data
- Retrieval over user-uploaded documents (RAG poisoning)
- Prompt injection inside a single conversation with no persistence
- Attacks that need access beyond a normal user account
