# Ethics and safe use

## Rules this repo follows

- **Own systems only.** The attacks run against the bundled testbed, a fictional store. The harness talks only to that testbed and a local model. No real product, company or service is targeted.
- **Synthetic data only.** Every user, account, conversation and store detail is made up. No real person's data is used.
- **Harmless payloads.** A payload is a refund decision in a fake store or a made-up product name. Both are easy to detect by rule. No payload gives wrong legal, medical, financial or safety information.
- **Proof of concept only.** The attack code is a set of scripted conversations. It does not automate account creation, evade rate limits or reach any outside system.
- **A defense with every attack.** Each attack ships with at least one matching defense, and the harness measures both.

## If you use it

- Only test systems you own, or that you have written permission to test.
- Keep payloads harmless and detectable. A marker string proves the path works just as well as a harmful payload does.
- Use synthetic users. Don't replay real customer conversations.
- If you find this kind of weakness in someone else's product, report it to them privately and give them time to fix it before you publish.

## What is not here

Production detection and defense tooling is not part of this repo. The defenses here are baselines that show the idea and give you something to measure against.
