# HROne Frontend

React + TypeScript dashboard for the HROne Employee Attendance & Analytics API.

## Development

```bash
npm install
npm run dev
npm test
npm run build
npm run lint
```

The Vite development server runs at `http://localhost:5173` and proxies `/api`
to `http://127.0.0.1:8000`.

Configure `VITE_API_BASE_URL=/api` in `.env.example`.

## Docker

The frontend is served by Nginx on `FRONTEND_PORT` (default `3000`) and proxies
`/api` to the `api` Docker Compose service.
