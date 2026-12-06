# Security Policy

## Supported Versions

Security fixes are applied to the active `main` branch (`0.1.x`).

| Version | Supported |
| --- | --- |
| `main` / `0.1.x` | Yes |

## Reporting a Vulnerability

Please **do not** report security vulnerabilities through public GitHub issues.

Instead, report them privately using **GitHub Private Vulnerability Reporting**:

- Open a private security advisory: <https://github.com/martinkristiansen/prp/security/advisories/new>

When reporting, please include:
- A clear description of the vulnerability and its potential impact
- Reproduction steps or a minimal proof of concept
- Affected endpoints, configuration, or deployment assumptions (if known)

## Scope

Security reports are especially welcome for:
- Authentication and reverse-proxy trust boundaries (`X-PRP-Proxy-Secret`, identity claim resolution, fail-closed checks)
- Space isolation and role-based access control (`OWNER` / `MEMBER` / `VIEWER`, guest expiry, passive profiles)
- Server-side request forgery (SSRF) and outbound validation in the Home Assistant importer
- Privacy, PII redaction, erasure, and media EXIF/GPS stripping
- Cross-site scripting (XSS), CSRF / origin checks, SQL injection, and database integrity bypasses

## Out of Scope

- **Local development mode (`PRP_AUTH_MODE=dev` / `APP_ENV=development`):** Development mode intentionally binds requests to a local developer identity without an external identity provider. It is strictly for local machines and is not supported for public or shared network exposure. Production and staging deployments must use PostgreSQL and trusted proxy authentication (`PRP_AUTH_MODE=proxy`) as documented in [docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md](docs/PRODUCTION_DEPLOYMENT_RUNBOOK.md).
