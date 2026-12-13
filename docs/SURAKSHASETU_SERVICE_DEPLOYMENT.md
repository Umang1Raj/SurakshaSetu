# SurakshaSetu Service Deployment

## Environment Variables
- `AI_REASONING_SERVICE_URL` (optional) & `AI_REASONING_TIMEOUT_SECONDS` (default `10.0`)
- `RAG_SERVICE_URL` (optional) & `RAG_TIMEOUT_SECONDS` (default `5.0`)
- `LANGUAGE_SERVICE_URL` (optional) & `LANGUAGE_SERVICE_TIMEOUT_SECONDS` (default `10.0`)

Unconfigured services report `NOT_CONFIGURED` and do not block main application startup or `/api/v1/health`.
