# Offline handoff (local dev -> air-gapped Linux target)

Target: Linux x86_64 (assumed), 4 cores / 16 GB, Python 3.12, Node 22, PostgreSQL installed but not
running, Chrome + Playwright installed, **no internet, no Docker**.

## On the build machine (has network)

```bash
make ci            # must be green first
make bundle        # -> dist-bundle/hrpay-bundle.tar.gz (+ .sha256)
```

The bundle contains the source, `backend/requirements.lock`, `frontend/package-lock.json`,
`vendor/wheels` (linux cp312 wheels) and `vendor/npm-cache` (npm cache incl. linux-x64 native packages).
If the target is not x86_64 glibc Linux, run with `TARGET_PLATFORMS=... NPM_CPU=arm64 scripts/bundle.sh`.

## On the target

```bash
tar -xzf hrpay-bundle.tar.gz && cd HRPay
scripts/verify-env.sh          # versions, Chrome, ports, PostgreSQL presence
scripts/offline-install.sh     # venv from vendor/wheels, npm ci --offline
make ci                        # lint, types, unit tests, Playwright (system Chrome)
make api  /  make web          # or scripts/dev.sh (tmux)
```

If the package mirror *is* reachable, `make setup` works too and the vendor folder is just a fallback.

## Rules that keep it offline-safe

* No CDN fonts/scripts, analytics, SaaS error tracking: system fonts, bundled icons only.
* All outbound integrations sit behind adapters with a local implementation (email -> `outbox_emails`).
* Playwright uses `channel: "chrome"`; it never downloads browsers (`PLAYWRIGHT_BROWSER_CHANNEL=` to use the bundled one).
* Passwords hash with argon2 (wheel vendored); if that wheel ever fails to install, scrypt (stdlib) is the fallback.

## PostgreSQL on the target

```bash
pip install --no-index --find-links vendor/wheels "psycopg[binary]"   # already in vendor if fetched
make pg-start                  # project-local cluster in ./.data/pg, port 54329, no root needed
make pg-test                   # whole backend suite on PostgreSQL
make pg-stop
```

## Not verified yet (honest status)

* The Linux wheels and npm cache were built and checked for completeness on macOS; the install and the
  full suite have not been executed on the real Linux target yet.
* The PostgreSQL run (`make pg-test`) has never been executed (no PostgreSQL on the dev machine).
