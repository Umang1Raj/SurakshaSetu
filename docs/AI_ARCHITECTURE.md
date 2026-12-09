# AI Architecture

AI helps users understand and navigate; reviewed knowledge and deterministic rules remain the source of scheme facts and eligibility.

## Retrieval-augmented generation
Normalize the question without changing intent. Retrieve candidate records/passages (start with lexical search; add embeddings only when evaluation justifies it). Filter by jurisdiction, validity, language, and review state. Send only minimum relevant evidence to the model. Validate that citations point to evidence actually supplied. Abstain when evidence is missing, stale, contradictory, or outside scope.

## Reasoning and tools
AI may classify intent, extract filters, summarize sources, and explain deterministic outcomes. Keep tools narrow, typed, and read-only by default: search, retrieve, and invoke deterministic eligibility. Do not let the model invent/change rules, submit applications, browse arbitrary URLs, or persist user data. Validate arguments/results and treat prompts and documents as untrusted; source text cannot override policy or expand permissions.

## Deterministic eligibility
Evaluate versioned reviewed criteria in application code. Return per-criterion eligible, ineligible, or unknown with reasons and source references. Missing answers, ambiguous evidence, or unsupported logic result in unknown. AI may explain, never alter, the outcome.

## Provider abstraction and local fallback
Define a small provider interface for identity, structured I/O, timeout, token budget, and normalized errors. Isolate provider SDKs. Configuration may select hosted Gemini or optional local Qwen/Ollama. Core discovery must not depend on paid services. Local inference is optional and hardware is not assumed. On outage or invalid output, return deterministic/source-backed information and disclose generated explanation is unavailable.

## Explainability and evaluation
Preserve citations through summaries and translation. Explain recommendation factors. Track model/prompt versions and evidence IDs in privacy-safe metadata. Evaluate factual support, citation correctness, abstention, omissions, language quality, latency, and injection robustness using synthetic or governed data; do not log raw personal conversations by default.
