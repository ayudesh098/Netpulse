# NetPulse frontend

React + TypeScript + Vite frontend for the FastAPI application in the repository root.

From the repository root:

```sh
npm --prefix frontend install
cp frontend/.env.example frontend/.env
npm --prefix frontend run dev
```

The development server runs at http://localhost:5173. The backend runs at
http://localhost:8000; configure another backend URL with
`VITE_API_BASE_URL` in `frontend/.env`. API requests belong in
`frontend/src/api/`.
