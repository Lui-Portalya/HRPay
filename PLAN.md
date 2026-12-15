# HRPay — Multi-Tenant HR Platform: Project Plan (v2)

Status: **proposal for review, no code written yet.**
Changes from v1: offline/air-gapped target environment, no Docker, Mexico as the first payroll country.
Changes in v2.1: **broader HR first, Mexico payroll moved to Phase 7**; pay cycles to be decided later.

---

## 1. Constraints

### 1.1 Environments

| | Local (now) | Target (later) |
|---|---|---|
| OS | macOS | Linux desktop, 4 cores, 16 GB RAM, 200+ GB disk |
| Network | online | **no internet**; pip/npm/cargo/Maven/Gradle via a mirror that may lack new or unusual packages |
| Containers | not required | **no Docker** |
| Runtimes | install matching versions | Python 3.12, Node 22 + npm, git, tmux, vim |
| Databases | SQLite (default) | SQLite, PostgreSQL (installed, **not running until started**), Redis (optional, unused by default) |
| Browsers | Playwright's | system **Chrome + Playwright** already installed |
| Not available | | apt-get, Docker, Go modules, NuGet, Ruby gems, native desktop toolkits |

### 1.2 Consequences for the design

1. **Develop on the lowest common denominator.** Pin Python **3.12** and Node **22** locally (via pyenv/nvm or equivalent). Anything that runs on those versions here runs there.
2. **No runtime internet calls, ever.** No CDN fonts or scripts, no SaaS error tracking, no external email or SMS, no analytics. Fonts are self-hosted (`next/font/local`), icons are bundled, and everything external sits behind an adapter with an offline/local implementation (email → local SMTP sink or outbox table; PAC stamping → stub, see §6).
3. **Small, mainstream dependency set.** The mirror "may lack new or unusual packages", so every dependency must be popular, stable, and pure-Python or shipped with prebuilt wheels. The rule: **fewer than ~40 direct Python deps and a disciplined JS dependency list.** Each dependency is recorded in `docs/dependencies.md` with its reason and a fallback.
4. **Reproducible, vendorable installs.** Lockfiles (`uv.lock`/`requirements.lock` with hashes, `package-lock.json`) are committed. A `make bundle` target produces an offline-installable tarball (source, lockfiles, vendored wheels and npm tarballs for anything doubtful). The cross-platform risk is binary packages built for macOS. The offline bundle is built or verified for **linux x86_64 / CPython 3.12** (`pip download --platform ... --python-version 3.12 --only-binary=:all:`) and Next.js's platform-specific SWC and esbuild binaries.
5. **No Docker → no docker-compose.** Replace it with:
   - `make dev` / `scripts/dev.sh` (starts the API, the web app, and optionally a local Postgres via `pg_ctl` in a project-local data dir)
   - `scripts/pg-start.sh` / `pg-stop.sh` (Postgres in `./.data/pg`, unix socket, no root needed)
   - tmux session recipe for running API + web + worker together.
6. **No CI service → a local CI script.** `make ci` runs lint, typecheck, pytest, Vitest, and Playwright. It must fit 4 cores and 16 GB (Playwright workers capped at 2, pytest sequential or `-n 2`).
7. **Playwright uses the preinstalled Chrome.** The config supports `channel: 'chrome'` / `executablePath` via env var and never triggers a browser download. Locally it can use Playwright's bundled browser. Same tests, different config.
8. **PDFs offline and pure-Python.** Use `reportlab` (payslips, reports). Avoid WeasyPrint (needs system Pango/Cairo) and headless-browser PDF generation. This is the fallback if installing system libraries isn't possible.
9. **PostgreSQL is available on the target, so SQLite → Postgres is testable there.** The test suite runs against both. SQLite is the default for development and for single-user use. The target machine can validate Postgres, and a suite run against it is part of the pre-handoff checklist.
10. **Job queue stays in the database.** Redis is installed but optional, so the default is a DB-backed job table and a small worker process. No Celery, Redis, or broker is needed.
11. **Single-machine deployment shape.** One API process (uvicorn), one Next.js process (`next build` + `next start`), one worker, and one DB. A systemd/tmux run script ships in the repo.

---

## 2. Technology Decisions

| Area | Choice | Notes |
|---|---|---|
| Backend | **FastAPI**, Pydantic v2, SQLAlchemy 2.0, Alembic, uvicorn | Mainstream, wheels available for CPython 3.12. |
| Dependency mgmt | `uv` locally if it can be vendored, else `pip-tools` with hashed lockfile | Target only needs plain `pip` to install from the vendored wheelhouse or mirror. |
| Auth | argon2-cffi (fallback: stdlib `hashlib.scrypt` if the wheel is unavailable), JWT in httpOnly cookies with rotating refresh, optional TOTP MFA | |
| Authorization | Per-company RBAC with permission checks on the server | |
| Frontend | Next.js (App Router) + TypeScript, Tailwind + shadcn/ui (source is copied in, so no runtime dependency), TanStack Query, react-hook-form + zod | `openapi-typescript` generates API types from the backend schema. |
| i18n | `next-intl`, **es-MX and en from day one** | Mexican users are the first customers. |
| Tests | pytest, Vitest + Testing Library + MSW, Playwright | As specified. |
| Money | `Decimal`/`Numeric(18,2)`, never floats; currency code stored (MXN default) | |
| Time | UTC in DB; tenant timezone (default `America/Mexico_City`) for display | Mexico abolished DST in 2022. |
| Files | Storage interface with local-disk implementation | |
| Email | Adapter: SMTP, or **outbox table + local file sink** (default offline) | |
| DB | SQLAlchemy only, no raw dialect SQL, UUID keys, WAL mode on SQLite | |

---

## 3. Repository Layout (monorepo)

```
HRPay/
  PLAN.md
  Makefile                 # dev, test, ci, bundle, db-up, db-down
  scripts/                 # dev.sh, pg-start.sh, pg-stop.sh, bundle.sh, offline-install.sh, verify-env.sh
  backend/
    pyproject.toml, requirements.lock
    app/
      core/                # config, security, tenancy, db, errors, jobs, storage, mail adapters
      modules/             # identity, org, employees, leave, time, workflow, recruiting,
                           # performance, onboarding, reports, payroll/
      modules/payroll/
        engine/            # country-agnostic: pay runs, concepts, calculations pipeline
        countries/mx/      # Mexico: ISR, subsidy, IMSS, Infonavit, aguinaldo, PTU, CFDI
      migrations/
    tests/
  frontend/
    src/app, src/features, src/lib/api, src/i18n
    tests/unit, tests/e2e
  docs/                    # architecture, ADRs, dependencies.md, offline-handoff.md, payroll-mx.md
  vendor/                  # (generated by `make bundle`) wheels + npm tarballs
```

---

## 4. Multi-Tenancy Design (unchanged)

- Shared DB, `company_id` on every tenant-owned table, with a tenant-scoped repository base so a forgotten filter is hard to write.
- `Company` (tenant), `User` (global identity), `Membership` (user ↔ company ↔ role). One person can belong to several companies.
- A parametrized **tenant-isolation test suite** covers every endpoint (Company A cannot read or write Company B).
- Per-tenant settings: locale, currency, timezone, fiscal calendar, holidays, branding, custom fields, **legal entity data** (RFC, registro patronal, régimen fiscal, domicilio fiscal) needed for Mexico payroll.
- Immutable audit log.
- On PostgreSQL, Row-Level Security can be added later as a second layer.

---

## 5. Functional Modules

Core: identity & access, company setup (departments, locations, positions, cost centers), employee profiles, documents.
Time: leave/PTO, time tracking, scheduling (later).
Pay: benefits, expenses, then **payroll (Mexico first, built after the broader HR modules)**.
Talent: recruiting (ATS), onboarding/offboarding, performance, learning.
Platform: workflow/approval engine, notifications, reports, self-service portal, import/export, GDPR-style data tools, audit viewer, API keys/webhooks.

Mexico-specific HR data in the core employee model (needed by payroll): CURP, RFC, NSS, fecha de ingreso (seniority drives vacation and aguinaldo), tipo de contrato, tipo de jornada, régimen de contratación, periodicidad de pago, salario diario/mensual, salario base de cotización (SBC) with history, banco/CLABE (encrypted), Infonavit credit info, FONACOT, pensión alimenticia, and unidad de medida for UMA-based calculations.

---

## 6. Payroll: Mexico (first country)

### 6.1 Architecture

- **Country-agnostic engine** + **country pack** (`countries/mx`). The engine handles pay periods, pay runs, concepts (percepciones/deducciones), calculation order, approval, and locking. The country pack supplies rules.
- **Versioned parameter tables** (JSON/YAML data files loaded into DB with `valid_from`/`valid_to`) instead of constants in code: UMA, UMI, salario mínimo (general and zona frontera), ISR tariff tables per period type (weekly, 10-day, biweekly, monthly), subsidio para el empleo parameters, IMSS rates and caps, Infonavit, aguinaldo/vacation/prima parameters. Yearly updates become data changes, not code changes.
- A **calculation trace** stored for every employee-period (each concept, its inputs, and the rule version used). This makes any payslip explainable and auditable.
- Pay runs are draft → calculated → reviewed → approved → closed. Closed runs are immutable; corrections happen via adjustment runs.

### 6.2 Scope of the first Mexico release (MVP)

1. **Pay periods:** **TBD, to be reviewed with the product owner before Phase 7.** Candidates are weekly, biweekly (quincenal) and monthly; the engine is designed so period types are configuration, not code.
2. **Percepciones:** salary, overtime (horas extra dobles/triples with exempt/taxable split), prima dominical, prima vacacional (25% minimum), aguinaldo (15-day minimum), vacation pay, bonuses, vales de despensa/fondo de ahorro with exempt limits.
3. **Deducciones:** ISR (with subsidio para el empleo where applicable), IMSS employee share, Infonavit credit discount (by percentage, fixed amount, or VSM), FONACOT, pensión alimenticia, loans/advances, other.
4. **SBC calculation:** daily salary × integration factor (aguinaldo + prima vacacional + vacation), variable-pay bimonthly averaging, caps (25 UMA), history with effective dates.
5. **Employer charges (cuotas obrero-patronales):** IMSS branches (enfermedad y maternidad, invalidez y vida, retiro/cesantía y vejez with the progressive employer rate schedule, guarderías, riesgo de trabajo by company class/prima), Infonavit 5%, and **ISN** (state payroll tax, rate by state, configured per company).
6. **Vacation entitlement** per the 2023 reform schedule, seniority-based, tied to the leave module.
7. **PTU** (profit sharing) calculation, including the cap rules and the two distribution factors.
8. **Finiquito / liquidación:** proportional aguinaldo, vacation and prima vacacional, plus severance (3 months, 20 days per year, prima de antigüedad) with exempt/taxable ISR treatment.
9. **Outputs:** payslip PDF (recibo de nómina), payroll register, IMSS/Infonavit bimonthly summaries, **ISR and IMSS reports as CSV/Excel**, accounting export (poliza), and per-employee annual summary.
10. **Validations:** RFC, CURP, NSS, CLABE formats and check digits; SAT catalog values.

### 6.3 CFDI 4.0 Nómina 1.2 (electronic payslip) — the offline problem

Legally, Mexican payroll receipts must be a CFDI stamped (timbrado) by a PAC and cancellable via SAT, which **requires internet and a PAC contract**. The target machine has no internet. Plan:

- Build a **CFDI XML generator** (Comprobante 4.0 + Complemento Nómina 1.2) with schema validation against the SAT XSD files, bundled locally.
- Define a **`StampingProvider` interface** with two implementations: `LocalStubProvider` (default; produces unsigned XML and a "pre-stamp" PDF for testing) and a later `PacProvider` for a real PAC, only enabled where internet exists.
- Certificates (CSD .cer/.key) are stored encrypted per tenant; signing (sello) is local and doesn't need internet, but the PAC timbre does.
- **The MVP delivers valid unsigned XML and the stamping hook**, not live stamping. Real stamping is a follow-on once a PAC is chosen.

### 6.4 Accuracy and compliance risk (important)

- Tax tables, UMA, and IMSS rules change **every year** (and sometimes mid-year). I must not rely on memory for numbers. Each parameter pack must be sourced from the official publications (DOF, SAT Anexo 8 of the RMF, IMSS, INEGI for UMA, CONASAMI for salario mínimo) and **cross-checked by someone qualified in Mexican payroll** (a contador/nómina specialist).
- Development is on a machine that is online, so parameters can be gathered there and shipped as data files. The offline target never needs to fetch them.
- Acceptance is by **golden test cases**: a set of employee scenarios with expected net pay, ISR, and IMSS values computed independently (from an accountant's workbook or an established payroll tool). Unit tests assert exact-centavo matches, with rounding rules documented.
- Disclaimer in-product: the software is a calculation aid until validated by the customer's accountant.

---

## 7. Delivery Phases

Estimates are rough, for one developer with AI assistance.

**Phase 0 — Foundation & offline pipeline (≈1–2 wks)**
- Pin Python 3.12 / Node 22, repo scaffold, Makefile, lint/typecheck, `make ci`
- Backend and frontend skeletons, generated API client, es-MX/en i18n shell
- **Offline pipeline**: lockfiles, `make bundle`, `offline-install.sh`, `verify-env.sh`, Playwright system-Chrome config, Postgres helper scripts
- Exit criteria: a "hello" feature passes pytest, Vitest, and Playwright locally, **and a bundle install + test run is documented and repeatable on the target**.

**Phase 1 — Tenancy & auth (≈2 wks):** companies, users, memberships, invitations, login/refresh, RBAC, audit log, isolation test harness, UI for login/signup/company switch/users & roles.

**Phase 2 — Core HR (≈2–3 wks):** org structure, employee profiles (incl. Mexico fields), documents, change history, CSV import, directory, org chart. Sensitive field encryption.

**Phase 2.5 — Platform super admin (done):** a platform operator (`users.is_platform_admin`, set only by CLI/seed) with a separate, short-lived session (`hrpay_platform` cookie, token `typ=platform`, 30 min, no refresh) that cannot act as a tenant session and vice versa. Console at `/platform`: company list and detail (member accounts and counts only; no employee, salary or document data), stats, suspend/reactivate with reason. A suspended company's members are refused immediately (`403 company_suspended`) on every request, refresh, login and company switch; each action is recorded in the affected company's audit log. Not yet: creating companies from the console, operator impersonation ("view as"), and MFA for operators (Phase 8).

**Phase 3 — Leave & time (≈3 wks):** workflow engine, leave policies and accruals (including the Mexican vacation schedule), time tracking, calendars, notifications (outbox/in-app).

**Phase 4 — Onboarding, performance, reporting (≈3 wks):** onboarding/offboarding checklists, review cycles, goals/OKRs, 360 feedback, headcount/absence/turnover dashboards, CSV/PDF export.

**Phase 5 — Recruiting (≈2–3 wks):** job postings, careers page, candidate pipeline, interview scorecards, offers, hire → employee conversion.

**Phase 6 — Benefits & expenses (≈2–3 wks):** benefit plans and enrollment, expense claims with approvals. These later feed payroll as inputs (reimbursements, deductions).

**Phase 7 — Payroll Mexico (≈6–8 wks)**: the payroll engine, parameter packs, SBC, ISR, IMSS, Infonavit, aguinaldo, PTU, finiquito, payslips, reports, CFDI XML. Pay cycles are **to be reviewed with you before this phase starts** (see §6.2). Sub-milestones:
  - 7a Engine + pay runs + parameter tables + trace
  - 7b ISR + subsidio + salary concepts (golden tests)
  - 7c SBC + IMSS + Infonavit + employer costs
  - 7d Aguinaldo, vacation, prima, PTU, finiquito
  - 7e Payslip PDF, reports, accounting export
  - 7f CFDI XML + stamping interface

**Phase 8 — Hardening & handoff (≈2 wks):** security review, rate limiting, backups, accessibility, **full suite on PostgreSQL**, performance test on a 4-core/16 GB profile, final offline bundle and handoff doc.

**Payroll readiness while building broader HR first:**
- Phase 2 already captures the Mexico-specific employee fields (CURP, RFC, NSS, salary history, SBC history, contract type, CLABE, Infonavit/FONACOT data), so payroll doesn't force a data migration later.
- Leave (Phase 3), time (Phase 3), expenses and benefits (Phase 6) expose clean, versioned data that the payroll engine will consume (absences, overtime, reimbursements, deductions).
- Company legal-entity data (RFC, registro patronal, régimen fiscal) is collected during company setup in Phase 1–2.
- Mexico-specific parameter research (official tables, golden-case sources) can start in parallel with earlier phases, since it needs no code.

---

## 8. Testing Strategy

- **pytest:** unit (services, calculation rules), API tests with a per-test in-memory SQLite DB, tenant-isolation suite, payroll **golden-case suite**. Also runnable against Postgres via an env var (`DATABASE_URL`).
- **Vitest + Testing Library + MSW:** components, hooks, forms (zod validation, es-MX formats).
- **Playwright:** critical journeys only (signup → invite → employee CRUD → leave request/approval → run payroll → download payslip), with 2 workers, traces on failure, using system Chrome on the target.
- **`make ci` gates:** ruff, mypy, ESLint, tsc, all tests, OpenAPI-drift check, a license/dependency check against the allowed list.
- **Offline smoke test:** `scripts/verify-env.sh` checks versions, DB availability, Chrome path, and that nothing tries to reach the network (tests run with outbound network blocked where possible).

---

## 9. Handoff Checklist (local → offline Linux target)

1. `make ci` is green locally on SQLite and on Postgres.
2. `make bundle` builds the tarball: source, lockfiles, vendored wheels (linux x86_64, cp312), npm offline cache/tarballs, a prebuilt Next.js production build (optional), parameter packs, and SAT XSD/catalog files.
3. `docs/offline-handoff.md` documents the exact install commands, using the mirror where it works and the vendored files where it doesn't.
4. On the target: `verify-env.sh` → install → `pg-start.sh` → migrate → `make ci`.
5. Anything native that fails to install is recorded in `docs/dependencies.md` with its fallback.

---

## 10. Other Cross-Cutting Concerns

- **Security:** application-level encryption for salary, CLABE, NSS, CURP/RFC; separate permission for payroll data; access logging on sensitive records; CSRF, rate limiting, strict CORS. Encryption keys come from local config, with rotation documented.
- **Compliance:** LFPDPPP (Mexican data-protection law) and general data-subject tools; retention settings (payroll records must be kept for years under Mexican law).
- **SQLite caveats:** WAL mode, short transactions, a single writer. Fine for development and small use, but plan on Postgres for real multi-tenant load.
- **Resource budget:** `next build` and Playwright are the heavy parts on 4 cores / 16 GB, so builds run one at a time, and Playwright is limited to 2 workers.

---

## 11. Open Questions

1. **Payroll validation:** do you have an accountant or an existing payroll workbook/tool to generate golden test cases? This is the biggest accuracy risk.
2. **CFDI stamping:** will you eventually need real timbrado? If so, do you have a preferred PAC? (MVP ships unsigned XML plus the interface.)
3. **Payroll period types:** deferred; we'll review pay cycles together before Phase 7.
4. **Regimes:** only *sueldos y salarios* employees at first? (Assimilados a salarios, honorarios, and sindicalizados would be later.)
5. **Local machine:** what Python/Node versions are installed here, and what CPU architecture (Apple Silicon vs. Intel)? This affects the wheelhouse build.
6. **Target CPU architecture:** I'm assuming linux x86_64, so please confirm.
7. **SSO, languages, branding:** is es-MX + en enough, and do you need SAML/OIDC at launch?
