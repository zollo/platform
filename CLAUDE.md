# CLAUDE.md

Shared tooling for the Zollo Platform apps. See README.md for the layout; the plan and phases
are in Notion (Homelab → Zollo Platform).

## Commands

```bash
pip install ruff pytest
ruff check . && ruff format --check .
pytest -q tools/tests
python3 tools/bootstrap/zollo_bootstrap.py <repo> [--infra] [--check]
pip install -e "python[dev]" && pytest -q python/tests   # zollo-platform package
python3 charts/zollo-app/tests/check.py                  # library chart (needs helm)
```

## Conventions

- Python for code, standard library only in `tools/` (it runs in any repo checkout).
- `python/` is the `zollo-platform` package the apps install from a GitHub release wheel. Keep
  behaviour backwards compatible; to ship, bump `version` in `python/pyproject.toml` and
  `__init__.py` together (`python-release.yml` publishes `py-v<version>`), then bump the apps.
- `charts/zollo-app/` is the library chart the app charts depend on. Same rule: backwards
  compatible; bump `version` in its Chart.yaml to publish (`chart-release.yml`).
- Every change here reaches every Zollo repo: the reusable workflows are used at `@main` and the
  bootstrap templates are copied into the repos. Keep changes backwards compatible, and after a
  template change re-run the bootstrap on the repos (it is idempotent).
- Third-party plugins in `.claude-plugin/marketplace.json` are pinned by full commit `sha`; bump
  only after reading the upstream diff.
- `tools/bootstrap/templates/agents/*.md` are seeded from mattpocock/skills (MIT); keep the
  attribution line.
- PR titles are Conventional Commits; squash merge.

## Agent skills

### Issue tracker

GitHub Issues for this repo, through `gh`. See `docs/agents/issue-tracker.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root, created when needed. See
`docs/agents/domain.md`.
