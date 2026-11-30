# Project Architecture & Coding Standards

## Stack
- Backend: Python FastAPI in the repository-root `app/` package, running at `http://localhost:8000`.
- Frontend: React + Vite in `/frontend`, running at `http://localhost:5173`.
- The separate MongoDB capstone lives in `/capstone_mongodb`.

## Frontend Conventions
- Keep all API calls centralized in `frontend/src/api/` using `import.meta.env.VITE_API_BASE_URL`.
- Match request and response payloads strictly to the Pydantic schemas in `app/models.py`.
- Use functional components, React hooks, and explicit loading/error states for every API call.
- Never hardcode `http://localhost:8000` inside UI components.
- Never commit `.env` files; always update `.env.example` when adding environment variables.
