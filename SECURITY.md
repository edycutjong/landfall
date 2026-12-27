# Security policy

## Reporting a vulnerability

Please report privately through GitHub: **Security → Report a vulnerability** on this repository
(private vulnerability reporting). Do not open a public issue for a vulnerability.
Expect an acknowledgement within a few days; this is a hackathon project maintained by one person, so there is no SLA.

## Scope

- landfall runs locally against your own copy of the licensed GRID data and binds to `127.0.0.1`.
  It holds no accounts, passwords or payment data. The live demo (https://landfall.edycu.dev/)
  is static files: results derived from GRID data (no GRID file, no player, series, game or team id). The
  invented-data copy (https://edycutjong.github.io/landfall/) is static files too.
- The repository must never contain GRID data, extracts, caches, fitted parameters or secrets.
  `.gitignore`, `scripts/guard_no_data.py` (pre-commit and CI) and gitleaks enforce that.
  If you find any of these in the tree or the history, report it as a vulnerability.
