# SurakshaSetu Frontend

Responsive React and TypeScript foundation for the SurakshaSetu citizen-services
experience. Scheme categories are navigation concepts only. Search results,
eligibility guidance, AI, translation and voice features are not live.

## Requirements

- Node.js 26.14.0 (Node.js 20.19+ supported by the selected Vite toolchain)
- npm 11+

## Setup and start

From `frontend/`:

```bash
npm install
cp .env.example .env
npm run dev
```

Vite prints the local address (normally <http://localhost:5173>). The frontend
checks `GET ${VITE_API_BASE_URL}/api/v1/health`; start the backend separately
from `backend/` with `uvicorn app.main:app --reload`. The default API base is
`http://127.0.0.1:8000`.

## Verify

```bash
npm test
npm run build
```

The production output is written to `dist/`.
