# Short Answer Grader: web frontend

React 18 + TypeScript + Vite + Tailwind CSS single-page app for the FastAPI backend in this
repository. The API contract is `../docs/openapi.json`; the typed client lives in `src/api/`.

## Run

```bash
cd frontend
npm install
cp .env.example .env      # optional: set VITE_API_URL
npm run dev               # http://localhost:5173
```

Start the backend first (default `http://localhost:8000`). Its CORS settings allow
`http://localhost:5173` by default; add your deployed origin to the backend's `cors_origins`.

## Environment

| Variable       | Meaning                                         | Default                 |
| -------------- | ----------------------------------------------- | ----------------------- |
| `VITE_API_URL` | Backend base URL, without `/api/v1`, no trailing slash | `http://localhost:8000` |

It is read at build time, so set it in the hosting provider's build environment.

## Scripts

| Command              | What it does                                  |
| -------------------- | --------------------------------------------- |
| `npm run dev`        | Vite dev server with hot reload               |
| `npm run build`      | Type-check, then build static files to `dist/` |
| `npm run preview`    | Serve the built `dist/` locally               |
| `npm run typecheck`  | `tsc --noEmit` over the app and config files  |
| `npm run lint`       | ESLint (typescript-eslint + react-hooks), no warnings allowed |
| `npm test -- --run`  | Vitest + Testing Library, single run          |

## Structure

- `src/api/`: hand-written types from the OpenAPI spec and a `fetch` client (bearer token,
  error envelope parsing, logout on 401).
- `src/auth/`: auth context (token in `localStorage`) and role-based route guard.
- `src/components/`: `GradeResult` (shared by sandbox, review queue and student view),
  `RubricEditor`, `Sandbox`, `BatchUpload`, small UI primitives.
- `src/pages/teacher/`: questions, question form and detail, review queue, analytics, course material.
  Admins see the teacher UI.
- `src/pages/student/`: questions, answer form with result, my submissions.

## Deploy (Cloudflare Pages)

Build command `npm run build`, output directory `dist`, root directory `frontend`.
`public/_redirects` sends every path to `index.html` so client-side routes work on reload.
