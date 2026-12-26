# Contributing

landfall is a hackathon entry (Cloud9 × JetBrains, Sky's The Limit 2026). Issues and small pull requests are welcome.

## Set up

```
make setup          # uv sync + the local data-guard pre-commit hook
make test           # pytest on synthetic fixtures; no GRID data needed
make lint           # ruff
make demo-synthetic # the full app on an invented league
cd web && npm ci && npm test && npm run typecheck
```

## Rules that matter

- **No data in the repo.** The GRID data is licensed per participant. Never commit data, extracts, caches, databases or
  fitted parameters. `make guard` and CI check this; do not bypass the hook.
- **Numbers trace to evidence.** A figure in a doc or the UI must come from a file in `evidence/` or a measured run.
- **Say what is not proven.** Results that fail their pre-registered bar are reported as failed, not hidden.
- Keep commits small with real messages. Run `make test lint guard` before pushing.

By contributing you agree your work is released under the MIT licence (see [LICENSE](LICENSE)).
