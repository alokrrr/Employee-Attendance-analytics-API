# Employee Attendance & Analytics API

Production-oriented FastAPI and MongoDB service for employee records, punch in/out,
attendance regularization, and organization analytics.

## Features

- JWT bearer authentication with Argon2id password hashing
- EMPLOYEE, MANAGER, HR, and ADMIN authorization
- Employee and department-scoped attendance access
- Atomic punch-in/punch-out concurrency protection
- Overnight shifts, late arrival, work hours, overtime, and regularization history
- MongoDB aggregation analytics and query explain endpoints
- Legacy endpoints preserved for backward compatibility
- Docker, Docker Compose, health checks, and GitHub Actions CI

## Stack

Python 3.12, FastAPI, Pydantic 2, PyMongo, MongoDB 6+, PyJWT, Argon2, Pytest.

## Architecture

The application keeps route handlers in `app/routes` and `app/api/v1/routes`,
configuration and security in `app/core`, MongoDB setup in `app/database`,
Pydantic contracts in `app/schemas`, MongoDB operations in `app/repositories`,
business workflows in `app/services`, and aggregation pipeline builders in
`app/pipelines`. Legacy routes remain available with authentication and role checks.

```text
app/
  api/dependencies.py
  api/v1/routes/{auth,employees,attendance,analytics,admin}.py
  core/{config,security,logging}.py
  database/mongodb.py
  pipelines/analytics.py
  repositories/{employee_repository,attendance_repository,analytics_repository,user_repository}.py
  schemas/auth.py
  schemas/attendance.py
  services/{employee_service,attendance_service,analytics_service}.py
  routes/legacy.py
  main.py
scripts/create_admin.py
tests/
Dockerfile
docker-compose.yml
.env.example
.github/workflows/ci.yml
```

## Authentication

Log in with a username and password:

```json
POST /api/v1/auth/login
{"username":"hr-admin","password":"a-long-password"}
```

```json
{"access_token":"<jwt>","token_type":"bearer","expires_in":3600}
```

Send `Authorization: Bearer <jwt>` to protected routes. Employee identity and
regularization actor values come from the authenticated database user and never from
the client. Public registration is not supported.

Provision the initial administrator interactively:

```bash
python scripts/create_admin.py --username hr-admin --emp-code EMP0001
```

## API

Existing endpoints remain available, including `/health`, `/employees`,
`/attendance`, `/attendance/punch-in`, `/attendance/punch-out`,
`/analytics/**`, and `/admin/explain/**`.

Version 1 endpoints:

- `POST /api/v1/auth/login`
- `GET /api/v1/auth/me`
- `POST /api/v1/employees`
- `GET /api/v1/employees`
- `POST /api/v1/attendance/punch-in`
- `POST /api/v1/attendance/punch-out`
- `GET /api/v1/attendance`
- `PATCH /api/v1/attendance/{emp_code}/{date}`
- `GET /api/v1/analytics/employees/{emp_code}/monthly`
- `GET /api/v1/analytics/departments/summary`
- `GET /api/v1/analytics/leaderboard/late`
- `GET /api/v1/analytics/departments/{department}/trend`
- `GET /api/v1/admin/explain/{endpoint}`
- `GET /api/v1/health`
- `GET /api/v1/health/ready`

Swagger UI is available at `http://localhost:8000/docs`; the OpenAPI schema is at
`/openapi.json`.

## Local setup

```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Set `JWT_SECRET` to a long random value. Start MongoDB separately or use Docker Compose.

## Docker

```bash
cp .env.example .env
# Replace JWT_SECRET in .env with a random secret of at least 32 bytes
docker compose up --build
```

The API is published on port 8000 by default. Set `API_PORT=18000` in
the shell or `.env` file if port 8000 is already in use.

MongoDB data persists in the `mongo_data` volume. Configure secrets and CORS using
environment variables or a `.env` file.

## Environment variables

| Variable | Purpose | Default |
|---|---|---|
| `MONGO_URI` | MongoDB connection URI | `mongodb://localhost:27017` |
| `MONGO_DB` | Database name | `attendance_db` |
| `JWT_SECRET` | JWT signing key | Required; no default |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | Access-token lifetime | `60` |
| `CORS_ORIGINS` | Comma-separated browser origins | `http://localhost:3000` |
| `ENVIRONMENT` | Runtime environment | `development` |
| `MONGO_TEST_URI` | Real MongoDB URI for integration tests | unset |
| `MONGO_TEST_ALLOW_DROP` | Explicit permission to drop isolated test databases | unset |

Never commit `.env`, database credentials, or JWT secrets.

## Database design

Unique indexes enforce one employee per `emp_code` and one attendance record per
employee/date. Supporting indexes cover department, date/status, and user identity
queries. Admin diagnostics use MongoDB `executionStats` explains.

## Tests

```bash
python -m pytest -q
python -m ruff check .
python -m ruff format --check .
```

Development tools are declared separately:

```bash
python -m pip install -r requirements-dev.txt
```

Unit and mock tests run without MongoDB. Real integration/concurrency tests run only
when `MONGO_TEST_URI` and `MONGO_TEST_ALLOW_DROP=1` are set. Each test creates and
drops a uniquely named `attendance_test_<uuid>` database. The fixture refuses
non-local MongoDB hosts and URI database names outside the `attendance_test`
convention. It does not print connection credentials or fall back to `mongomock`.

## GitHub Actions

CI installs dependencies, checks Ruff lint/format, starts MongoDB 6.0 as a service,
and executes pytest with the real-MongoDB test environment variables.

## Security considerations

- Use a production-grade random `JWT_SECRET` and rotate it on compromise.
- Serve the API behind HTTPS.
- Restrict CORS origins.
- Provision administrators through the interactive script, not public APIs.
- Managers are limited to database-backed departments.
- Employees are limited to their JWT/database-linked employee identity.
- Store passwords only as Argon2id hashes.
