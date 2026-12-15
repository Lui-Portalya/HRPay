# Dependency register

Rule: few, mainstream, wheel-available on CPython 3.12 linux x86_64 (the mirror may lack unusual packages).

## Backend (runtime)
| Package | Why | Fallback if unavailable |
|---|---|---|
| fastapi, uvicorn | API + server | none (core) |
| sqlalchemy, alembic | ORM + migrations, SQLite/PostgreSQL portability | none (core) |
| pydantic[email], pydantic-settings | schemas, settings, email validation | none (core) |
| PyJWT | access tokens (HS256) | small in-house HMAC JWT |
| argon2-cffi | password hashing | stdlib scrypt (already implemented in `core/security.py`) |
| cryptography (>=42) | Fernet field encryption (binary wheel vendored by `make bundle`; confirm it installs offline) | none: required for sensitive fields |
| psycopg[binary] (optional) | PostgreSQL driver | psycopg (source) if libpq present |

- **cryptography** (>=42): Fernet field encryption. Binary wheel (cp312 manylinux x86_64) is vendored by `make bundle`; verify install on the offline machine with `scripts/verify-env.sh`.

## Backend (dev): pytest, pytest-cov, httpx, ruff, mypy

## Frontend (runtime)
next, react, react-dom, @tanstack/react-query, openapi-fetch, next-intl, react-hook-form, zod,
@hookform/resolvers, clsx, tailwind-merge. UI components are hand-written (shadcn-style), no runtime UI kit.

## Frontend (dev)
typescript 5, tailwindcss 3 (pure JS, no native binary), eslint + eslint-config-next, vitest, jsdom,
@testing-library/*, msw, openapi-typescript, @playwright/test.

Native/platform-specific: Next.js SWC (`@next/swc-linux-x64-*`) is cached by `make bundle`.
