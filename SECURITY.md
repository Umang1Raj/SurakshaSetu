# Security and Privacy

SurakshaSetu may handle sensitive information about income, health, caste/community, disability, age, location, and family circumstances. Treat it as high risk even in prototypes.

## Data minimization
- Ask only for fields needed for the current task and explain why.
- Prefer session-only processing. Do not request identity documents for discovery.
- Use synthetic data in development, demos, logs, screenshots, and tests.
- Define retention/deletion before adding accounts, persistence, or voice recordings.
- Do not train models on citizen inputs without explicit consent and a separately reviewed governance process.

## Secrets and configuration
- Keep credentials in environment variables or an approved secret manager; commit only placeholder examples.
- Never commit keys, tokens, passwords, signing keys, or private certificates.
- Rotate exposed credentials promptly; deleting history does not revoke a secret.
- Keep model files and large datasets outside Git.

## API and application security
Validate and bound inputs; apply authentication, authorization, rate limits, and secure transport as appropriate. Avoid logging prompts or request bodies with personal details. Treat source pages, user text, and model output as untrusted; prevent prompt injection and restrict tools to explicit capabilities. Return safe errors without stack traces, secrets, or internal prompts.

## Citizen-facing safety
Explain that recommendations are guidance and link to official application sources. Never fabricate eligibility or imply government approval. Surface uncertainty and escalation paths for missing, stale, or conflicting information. Keep deterministic outcomes separate from probabilistic explanations.

## Reporting
Report suspected vulnerabilities privately to maintainers, without personal data in public issues. Agree on response and disclosure practices before launch.
