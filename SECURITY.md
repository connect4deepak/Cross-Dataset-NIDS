# Security

This is a research demo, not a production security product.

## Controls in this repository

| Area | Control |
|---|---|
| Code | Bandit static analysis and ruff (with security rules) on every push and pull request |
| Dependencies | exact version pins; pip-audit on every push; Dependabot for pip, Docker and GitHub Actions |
| Secrets | Gitleaks scans the full git history; tokens only in GitHub environment secrets; the deploy hook only in `production` branch |
| Supply chain | every third-party GitHub Action pinned to a full commit SHA; model and data pinned to a Hugging Face tag and checked against SHA-256 hashes |
| Model files | XGBoost native JSON and plain-JSON scaler: no pickle is ever loaded |
| Image | slim base, non-root user (uid 10001), Trivy scan blocks fixable HIGH/CRITICAL findings, CycloneDX SBOM per release |
| Release | only version tags can deploy; a person approves every deployment; Render deploys the exact scanned image digest |
| API | request size limit, schema validation, at most 10,000 flows per request, strict Content-Security-Policy and security headers, no API docs exposed |

## Reporting a problem

Please open a GitHub issue, or contact the repository owner directly for anything sensitive.
