# Contributing

Keep changes small, reviewable, source-backed, and runnable on a contributor’s machine.

## Before coding
Read the README, roadmap, and relevant architecture contract. Discuss changes to API schemas, eligibility semantics, provenance, or data handling before implementation. Explain new dependencies. Never commit credentials, real citizen records, or model weights.

## Branches
- `main`: stable, reviewed code.
- `integration`: combined development and testing.
- Focused branches from integration: `feature/frontend/<topic>`, `feature/ai-reasoning/<topic>`, `feature/language-services/<topic>`, or `feature/knowledge-base/<topic>`.
- Use `fix/<topic>` or `docs/<topic>` where appropriate. Avoid long-lived branches.

## Commits
Use concise imperative messages with an area prefix, e.g. `docs: define source provenance`, `backend: add discovery contract`, `knowledge-base: add reviewed scheme record`. Keep unrelated changes separate and report only checks actually run.

## Pull requests and review
Open focused PRs into `integration`; describe user impact, decisions, source links, test evidence, and known gaps. Request review from the relevant role; shared contracts and eligibility need teammate review. Resolve comments and pass CI before merging. Promote reviewed, tested integration work to `main` through a separate PR. Do not push experimental work directly to main.

Knowledge-base PRs must cite official sources, jurisdiction, effective/retrieval dates, and review status. Eligibility changes need positive, negative, boundary, and unknown-input cases.
