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

Use `--reload` only for local development. Use the Dockerfile/Uvicorn command
without reload for containerized or production-like execution.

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

## Synthetic demo-data seeding

The demo seeder creates clearly labelled synthetic employees (reserved
`@example.test` addresses) and up to 90 days of weekday attendance. It uses
the application employee schema and attendance calculations. Weekends have no
generated attendance documents; a missing document is never treated as ABSENT.
It does not seed or modify users, including the existing Admin account, and
never deletes or overwrites employee or attendance records.

Run these commands from a development Docker Compose environment after the API
has started and initialized its unique indexes. The first command is read-only
and is the default behavior:

```bash
docker compose exec api python scripts/seed_demo_data.py --employees 100 --attendance-days 30
```

Only insert after reviewing the dry-run summary. `--apply` also requires typing
the exact database name at the confirmation prompt:

```bash
docker compose exec api python scripts/seed_demo_data.py --employees 100 --attendance-days 30 --apply
```

Both counts default to 100 employees and 30 attendance days. The reproducible
random seed defaults to `20261219` and can be changed with `--seed`. The script
refuses production or unspecified environments, production-like database names,
and non-local MongoDB hosts. The runtime must explicitly use `ENVIRONMENT=development`,
`local`, or `test`; the allowed MongoDB hosts are local loopback or the Compose
`mongo` service. It also checks that the unique employee-code and
employee/date indexes and an active `alok-admin` account exist before proceeding.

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

## Department attendance forecasting

Data readiness: the authoritative sample contains only nine sparse attendance
records across a few dates. It does not provide complete department-day coverage,
so missing records cannot be treated as zero attendance or a reliable production
training set. Real model evaluation is therefore unavailable until a sufficiently
complete historical MongoDB dataset is supplied.

The forecasting target is `department_daily_punch_in_count`: the number of
attendance records with a punch-in and presence status for a department/date.
Missing records are unknown, not zero attendance.

Training requires at least 60 department-date observations and at least 30
observations per department. A chronological baseline and Random Forest are
compared using MAE, RMSE, and sMAPE.

```bash
python scripts/audit_attendance_data.py
python scripts/train_attendance_forecast.py
```

Artifacts are stored under `artifacts/attendance_forecast/` and are ignored by Git.
The protected endpoint is:

```text
GET /api/v1/ml/attendance-forecast?department=Engineering&horizon_days=7
```

The horizon is 1-14 days. Employees cannot access department forecasts; managers
are restricted to authorized departments.

## ML production model registry

Production models are loaded from `ML_MODEL_DIR`, with a default of
`artifacts/ml`. Synthetic forecast and anomaly artifacts remain under
`demo_artifacts/` and are never used as production models.

The registry validates model metadata, production approval, training data source,
feature compatibility, model version, and optional artifact checksums. It caches
valid models in memory and keeps unavailable models isolated from unrelated API
startup.

```text
GET /api/v1/ml/status
```

The status endpoint is restricted to HR and administrators.

Run a read-only real-data readiness audit with:

```bash
python scripts/audit_ml_readiness.py
```

## Attendance anomaly detection

The anomaly module combines deterministic rule findings with an Isolation Forest
model. It is decision support only: it never changes attendance records or makes
disciplinary decisions.

Synthetic anomaly generation and demonstration:

```bash
python scripts/generate_synthetic_anomalies.py
python scripts/train_anomaly_model.py --contamination 0.05
python scripts/demo_anomaly_detection.py
```

Synthetic files are written under `demo_data/synthetic_anomalies/`. Synthetic
model artifacts are written under `demo_artifacts/attendance_anomaly/`. These
paths are excluded from Git.

Protected endpoint:

```text
GET /api/v1/ml/attendance-anomalies?department=Engineering&start_date=2026-01-01&end_date=2026-01-31&limit=50
```

Employees cannot access department-wide anomaly reports. Managers can access only
authorized departments. HR and administrators can access authorized organization
reports. Synthetic precision, recall, and F1 metrics demonstrate the software
path only; they are not real-world model validation.

## Production ML registry

Production models are loaded only from `ML_MODEL_DIR`, which defaults to
`artifacts/ml`. The registry expects separate model subdirectories:

```text
artifacts/ml/attendance_forecast/
artifacts/ml/attendance_anomaly/
```

Each directory requires `model.joblib` and `metadata.json`. Production metadata
must identify real-data training, production approval, model version, features,
target, and an optional artifact checksum. Synthetic `demo_artifacts/` paths are
never searched as production model locations.

Protected model status endpoint:

```text
GET /api/v1/ml/status
```

The status endpoint is restricted to HR and administrators.

Read-only real-data readiness audit:

```bash
python scripts/audit_ml_readiness.py
```

## Synthetic forecast demonstration

The synthetic demo uses only generated department-date aggregate observations.
It does not insert records into the employee or attendance collections.

```bash
python scripts/generate_synthetic_attendance.py
python scripts/demo_attendance_forecast.py
```

Generated data is saved under `demo_data/synthetic_attendance/`. Synthetic
artifacts are saved under `demo_artifacts/attendance_forecast/`. These paths are
isolated from production model artifacts and ignored by Git.

The demo prints synthetic MAE, RMSE, sMAPE, and a seven-day recursive forecast,
and writes `synthetic_forecast.png`. These metrics demonstrate the software path
on synthetic data only; they do not estimate real-world model accuracy.

## Frontend dashboard

The React frontend is located in `frontend/`. It includes authentication,
attendance, employees, regularization, analytics, anomaly, forecasting, and
profile views.

```bash
cd frontend
npm install
npm run dev
npm test
npm run build
```

Docker Compose exposes the dashboard on `http://localhost:3000` by default.
