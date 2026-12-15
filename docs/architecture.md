# Architecture notes (Phases 0–2)

## Tenancy
* Shared database; every tenant-owned table has `company_id` and inherits `TenantMixin`.
* After authentication the request's session is bound to the active company
  (`core/tenancy.py`): ORM SELECTs are auto-filtered, new rows are stamped, cross-company writes raise.
  Cross-company reads (login, company switcher) must use `tenant_bypass()` explicitly.
* Guards in `tests/test_structure.py`: every table is tenant-scoped or whitelisted global; every route
  requires auth unless whitelisted. `tests/test_tenant_isolation.py` exercises two real tenants.
* PostgreSQL Row-Level Security can be layered on later with the same `company_id` columns.

## Auth
* Argon2 passwords; 15-min access JWT + rotating 14-day refresh token (reuse of a rotated token revokes
  the whole family); tokens in httpOnly cookies, double-submit CSRF (`hrpay_csrf` cookie + `X-CSRF-Token`).
* Browser traffic is same-origin: Next.js proxies `/api/*` to the API, so no CORS and cookies are first-party.
* Membership is re-checked on every request, so suspension/removal is immediate.
* Login throttling is in-memory (single process); move to the DB/Redis before running several workers.

## RBAC
Static role->permission map in `core/permissions.py` (owner, hr_admin, manager, employee, payroll,
auditor), enforced by `require(permission)`. Only owners can grant/modify owners; a company always keeps
one active owner. Per-company custom roles are deferred.

## Core HR (Phase 2)
- **Sensitive fields** (CURP, RFC, NSS, CLABE, bank, Infonavit/FONACOT, birth date, personal contact, salaries) are encrypted
  at rest with Fernet (`HRPAY_ENCRYPTION_KEYS`, rotation via MultiFernet; mandatory in production, derived from the secret in dev/test).
  Uniqueness of CURP/NSS per company uses HMAC blind indexes. Consequence: encrypted columns cannot be sorted or filtered in SQL.
- **Access sections**: an employee detail has `personal` and `payroll` sections returned only with `employees:read_sensitive` /
  `compensation:read`, or to the employee themself (linked via `user_id`). Sensitive values never enter change history or the audit log.
- **History**: every employee change is stored as field diffs (`EmployeeChange`); sensitive fields record only that they changed.
- **Salary history**: append-only `CompensationRecord` rows (daily salary, SBC, effective date); current = latest effective.
- **Documents**: raw-body upload, magic-byte sniffing (PDF/PNG/JPEG), 10 MB cap, stored under `HRPAY_STORAGE_DIR` with a traversal guard,
  served as attachment + `nosniff`. Expiry dates feed the dashboard card.
- **CSV import**: all-or-nothing, dry run by default, optional creation of missing departments/titles, manager lookup by employee number.
- **Validators**: CURP and NSS check digits, CLABE check digit; RFC is format-only (homoclave not verified).

## Platform console (Phase 2.5)
- `users.is_platform_admin` is global to the user and can only be set from the CLI (`python -m app.create_platform_admin`) or the dev seed. No API route can grant it.
- Separate session: `POST /api/platform/auth/login` sets an httpOnly `hrpay_platform` cookie (path `/api/platform`, SameSite=Strict, 30 min, no refresh). The JWT has `typ=platform` and no company; the tenant decoder rejects it and the platform decoder rejects tenant tokens. State changes use the same double-submit CSRF.
- Login is throttled and answers a non-operator exactly like a wrong password. The flag and `is_active` are re-checked on every request, so revoking an operator takes effect at once.
- Scope is deliberately narrow: companies, member accounts and aggregate counts only. Suspending sets `companies.status`; `get_auth`, refresh, login and company switching all refuse suspended companies. Each change is written to the target company's audit log (`platform.company_suspended` / `platform.company_reactivated`) with the operator as actor.

## Known gaps / deferred
* TOTP MFA and SSO (SAML/OIDC): planned, not built.
* SMTP delivery: emails are queued in `outbox_emails`; links are exposed in dev via `HRPAY_EXPOSE_LINKS`.
* Sign-up is open (anyone can create a company) and reveals whether an email is registered.
