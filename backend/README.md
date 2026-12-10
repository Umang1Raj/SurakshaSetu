# SurakshaSetu Backend

Minimal FastAPI foundation for the application API. The health endpoint has no
database or teammate-service dependency; future integrations should be added
behind the service/adaptor layer and keep the documented API contracts stable.

## Requirements

- Python 3.13 (tested with the Python version installed on your machine)
- `venv` and `pip`

## Local setup

Run these commands from `backend/`:

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env
```

The example environment file contains only non-secret defaults. Settings can
also be supplied directly as environment variables.

`CORS_ALLOWED_ORIGINS` is a JSON array of exact HTTP(S) origins. The example
allows the two Vite development origins (`http://localhost:5173` and
`http://127.0.0.1:5173`). Add only trusted frontend origins for a deployment;
wildcard origins are rejected, and credentials are not enabled.

## Run the API

```bash
uvicorn app.main:app --reload
```

- Health: <http://127.0.0.1:8000/api/v1/health>
- Swagger UI: <http://127.0.0.1:8000/docs>
- ReDoc: <http://127.0.0.1:8000/redoc>

## Test

```bash
python -m pytest
```
