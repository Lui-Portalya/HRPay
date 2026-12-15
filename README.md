# HRPay

Multi-tenant HR platform. Next.js + TypeScript front end, FastAPI + SQLAlchemy back end, SQLite now,
PostgreSQL later. See [PLAN.md](PLAN.md) for the roadmap; this README covers day-to-day use.

**Status:** Phases 0–2.5 done (foundation, offline pipeline, tenancy, auth, RBAC, audit log, core HR: org structure,
employee profiles with Mexico fields, documents, history, CSV import, directory, org chart, seed data; platform super admin console).

## Quick start (online dev machine)

```bash
make setup        # python3.12 venv + npm ci
make api          # terminal 1: API on :8000 (runs migrations first)
make web          # terminal 2: web on :3000
```

Open http://localhost:3000 and sign up. With `HRPAY_EXPOSE_LINKS=true` (see `.env.example`) invitation
and password-reset links are shown in the UI/API response because there is no email provider yet;
they are also stored in the `outbox_emails` table.

## Fake test data

`make seed` (or `make seed-reset` to wipe first) loads two companies, **"TEST Company 1 (FAKE DATA)"** (24 employees) and
**"TEST Company 2 (FAKE DATA)"** (10). The seed refuses to run when `HRPAY_ENV=production`.
Everything is recognisable as fake: emails use the reserved `@companyN.example.com`, names are `TestNN Employee CompanyN`,
CURP/RFC start with `TEST`, the bank is `Test Bank (FAKE)`, documents are titled `(FAKE)`.

All passwords: `TestPassword123!`

| Login | Role |
|---|---|
| `owner@company1.example.com` / `owner@company2.example.com` | owner |
| `hr@…` | hr_admin |
| `manager@…` | manager |
| `payroll@…` | payroll |
| `auditor@…` | auditor |
| `employee@…` | employee (linked to their own record) |
| `multi@company1.example.com` | employee in Company 1, hr_admin in Company 2 (company switcher) |
| `superadmin@platform.example.com` | **platform super admin**: sign in at `/platform/login` (not the normal login). Lists all companies, can suspend/reactivate them; sees no employee data |

Real operators are created with `cd backend && .venv/bin/python -m app.create_platform_admin --email … --name …` (prompts for the password).

Note: the requested `test1@company1.com` style was adapted to `.example.com` (RFC 2606 reserved, can never be a real
domain; `.test` is rejected by the email validator).

## Everyday commands

| Command | What it does |
|---|---|
| `make seed` / `make seed-reset` | load / reload the fake data |
| `make test` | pytest + Vitest |
| `make e2e` | Playwright (own API :8100 and production build :3100; uses system Chrome) |
| `make ci` | lint, typecheck, API-types drift check, unit tests, e2e |
| `make openapi` | regenerate `frontend/openapi.json` and the TS types after changing API schemas |
| `make bundle` | build the offline tarball for the Linux target |
| `make pg-test` | run the backend suite on PostgreSQL (needs PostgreSQL binaries + `backend[postgres]`) |

## Layout

```
backend/app/core         config, db, security, tenancy guard, errors, permissions
backend/app/modules      one folder per domain (identity, org, employees)
backend/app/migrations   Alembic
backend/tests            pytest (incl. tenant isolation + structural guards)
frontend/src             Next.js app (App Router), api client generated from the OpenAPI schema
frontend/tests           unit (Vitest + MSW) and e2e (Playwright)
scripts/                 dev, postgres, bundle, offline install, env check
docs/                    architecture, offline handoff, dependency register
```

## Offline target

See [docs/offline-handoff.md](docs/offline-handoff.md).
