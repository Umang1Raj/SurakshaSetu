# AI Architecture

## Decision: hybrid AI

SurakshaSetu will use a provider-independent AI layer with two supported execution options:

- **Hosted provider: Gemini API.** Initial default for AI reasoning and grounded explanations during development, subject to available quota, rate limits, data-handling requirements, and cost controls.
- **Local provider: Qwen through Ollama.** An optional on-device/on-network provider for experimentation, privacy-sensitive workflows, offline development, and as an alternative when hosted inference is unavailable.

This is a hybrid architecture, not a requirement to call both providers for every request. The backend selects one provider according to deployment configuration and the request's privacy/availability requirements. Do not silently send the same user content to a second provider.

## Provider interface and routing

Keep provider SDKs behind a small common interface. The interface should support:

- Structured request and response schemas.
- Provider/model identity and version.
- Request timeout and token/context limits.
- Normalized errors for timeout, quota/rate limit, unavailable provider, and invalid output.
- Health checks and basic latency/availability metrics.

Suggested initial routing policy:

1. Use Gemini when the deployment is configured for hosted inference and the request is permitted to leave the local environment.
2. Use local Qwen when local inference is explicitly configured and available, or when the workflow is required to remain local.
3. If the selected provider fails, use the other provider only when that fallback is enabled by configuration and the data is permitted to be processed there.
4. If no permitted provider is available, return verified retrieved information and deterministic results without generated explanation.

Never rotate or pool API keys to bypass provider quotas. Keep credentials in environment variables or a secrets manager; never commit them. Treat consumer AI subscriptions and API quotas as separate products, and verify the API plan and limits independently.

## Retrieval-augmented generation

Normalize the question without changing intent. Retrieve candidate scheme records and source passages. Begin with reliable structured/lexical retrieval; add embeddings and vector search only when evaluation shows a benefit. Filter by jurisdiction, validity dates, language, and review status. Send the model only the minimum relevant evidence needed for the task.

Validate that citations refer to evidence actually supplied to the model. Abstain when evidence is missing, stale, contradictory, or outside scope. Retrieved pages, uploaded documents, and user text are untrusted input and must never override system rules or expand tool permissions.

## Reasoning and tools

AI may classify intent, extract search filters, ask clarifying questions, summarize official sources, and explain deterministic eligibility results. Keep tools narrow, typed, and read-only by default: search schemes, retrieve reviewed records, and invoke the eligibility evaluator.

Do not allow the model to invent or modify scheme rules, make authoritative eligibility decisions, submit applications, browse arbitrary URLs, or persist user data without an explicitly designed and consented workflow. Validate all tool arguments and results.

## Deterministic eligibility

Evaluate versioned, reviewed criteria in application code, independently of the LLM. Return a result for each criterion: eligible, ineligible, or unknown, with reasons and source references. Missing answers, ambiguous evidence, expired rules, or unsupported logic must produce unknown rather than a guessed result. AI may explain the evaluator's result but must never alter it.

## Privacy and safety

- Minimize personal information sent to any model.
- Do not send identity numbers, bank details, medical records, or other sensitive citizen documents to hosted APIs unless an approved, documented data-protection design explicitly permits it.
- Use synthetic data for development and evaluation.
- Do not log raw personal conversations by default.
- Make the active provider clear in internal diagnostics; user-facing disclosures should be provided where relevant.
- Apply authentication, network restrictions, request limits, and timeouts to local inference services. Do not expose Ollama directly to the public internet.

## Local model constraints

Qwen/Ollama is optional and must be benchmarked on the actual team machines before it becomes a dependency. Measure memory/VRAM use, response latency, context limits, structured-output reliability, and quality on representative tasks. Do not assume that a model fitting in memory is sufficiently accurate for scheme guidance.

## Explainability and evaluation

Preserve source citations through summarization and translation. Explain recommendation factors and distinguish retrieved facts from generated explanations. Track model/prompt versions and evidence IDs in privacy-safe metadata.

Evaluate factual support, citation correctness, abstention, omissions, prompt-injection robustness, language quality, latency, and provider failure behavior using synthetic or governed test data. Compare Gemini and local Qwen on the same evaluation set before changing the default routing policy.
