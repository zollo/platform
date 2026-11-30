# Zollo Platform

Shared patterns, tooling and services for the Zollo apps (navi, azuregos, coterie, trove,
certainly, diglett, tabula) and their deployment repo, homelab-k8s. The plan, the agreed patterns
(P1–P17) and the rollout phases are in Notion: Homelab → *Zollo Platform: patterns & shared
services*.

This repo holds everything that is a library or tooling. It grows phase by phase; today (Phase 0)
it contains (Phase 1 adds the Python package):

| Path | What |
|---|---|
| `.claude-plugin/marketplace.json` | Claude Code plugin marketplace `zollo-platform`: the Zollo plugin plus pinned third-party plugins |
| `plugins/zollo-platform/` | The Zollo plugin. Skills: `zollo-pr-ready` |
| `.github/workflows/claude-review.yml` | Reusable workflow: two-axis Claude code review on every PR, one PR comment |
| `.github/workflows/pr-title.yml` | Reusable workflow: Conventional Commit PR titles |
| `.github/workflows/python-ci.yml` | Reusable: ruff, pytest, optional docs check, pip-audit; optional second job with Postgres (alembic upgrade + check, pytest) |
| `.github/workflows/frontend-ci.yml` | Reusable: npm ci, build (tsc + vite), test, npm audit of runtime dependencies |
| `.github/workflows/compose-smoke.yml` | Reusable: boot the base compose stack, wait for a health URL, run the app's own checks, dump logs on failure |
| `.github/workflows/chart-lint.yml` | Reusable: helm dependency build, lint, extra renders and `expect` assertions |
| `.github/workflows/security.yml` | Reusable: gitleaks (CLI image) on the PR's commits or the whole history, CodeQL on public repos |
| `.github/workflows/release.yml` | Reusable: next semver from Conventional Commits (seeded v1.0.0), tag and GitHub release; outputs version and tag |
| `.github/workflows/images.yml` | Reusable: build and push GHCR images with SBOM and provenance, cosign keyless signature, Grype scan (SARIF), SBOM on the release |
| `.github/workflows/chart-publish.yml` | Reusable: package an app chart at the release version, push to `oci://ghcr.io/zollo/charts`, attach to the release |
| `renovate/default.json` | Renovate preset for every Zollo repo |
| `python/` | `zollo-platform` Python package (S1): errors, DB, auth, health, observability, OpenAPI → MCP. See `python/README.md` |
| `.github/workflows/python-release.yml` | Publishes the package as a wheel on release `py-v<version>` when its version changes |
| `charts/zollo-app/` | `zollo-app` Helm library chart (S5): names, labels, hardened pod defaults, Service, ServiceMonitor, PDB. See its README |
| `.github/workflows/chart-release.yml` | Publishes the library chart to `oci://ghcr.io/zollo/charts/zollo-app` when its version changes |
| `tools/bootstrap/` | `zollo_bootstrap.py`: applies or checks the baseline files in a repo |

## Using it in a repo

```bash
python3 tools/bootstrap/zollo_bootstrap.py ../navi            # apply
python3 tools/bootstrap/zollo_bootstrap.py ../homelab-k8s --infra   # no Renovate automerge, no PR-title check
python3 tools/bootstrap/zollo_bootstrap.py ../navi --check    # exit 1 on drift
```

It writes the workflow callers, `renovate.json`, `docs/agents/*.md` (issue tracker, triage labels
and domain docs for the engineering skills), a managed "Zollo Platform" block in `CLAUDE.md`, and
the marketplace + plugins in `.claude/settings.json`. Existing content in those files is kept.

Each repo also needs the `CLAUDE_CODE_OAUTH_TOKEN` Actions secret (Bitwarden item
`claude-code-oauth-token`, custom field of the same name) and the Renovate GitHub App.

## Claude plugins

Trusting the repo's `.claude/settings.json` offers the `zollo-platform` marketplace and enables:

- `zollo-platform`: Zollo skills (`zollo-pr-ready`).
- `mattpocock-skills`, pinned to a reviewed commit of [mattpocock/skills](https://github.com/mattpocock/skills)
  (MIT). Zollo uses `code-review` and `setup-matt-pocock-skills`.
- `logo-design`, pinned to a reviewed commit of
  [kaankiziltug/logo-design-skill](https://github.com/kaankiziltug/logo-design-skill) (MIT). Its
  logo library is other companies' trademarks, for reference only: never copy it into a repo.

Manually: `/plugin marketplace add zollo/platform`, then `/plugin install zollo-platform@zollo-platform`.
To move a third-party plugin to a newer version, review the upstream diff and bump its `sha` in
`.claude-plugin/marketplace.json`.

## Code review

Every PR is reviewed by Claude instead of Copilot, in two layers:

1. **Before the PR is raised**: the `zollo-pr-ready` skill runs the repo's checks, the two-axis
   `code-review` skill (Standards: the repo's documented rules plus a code-smell baseline; Spec:
   does the change do what the issue or request asked) and the built-in bug-focused
   `/code-review`, fixes every reasonable finding, re-commits until clean, and opens the PR with a
   "Review" section.
2. **In CI**: `claude-review.yml` runs the same two-axis review on each same-repo, non-draft PR
   (Renovate and Dependabot PRs are skipped; fork PRs get no secret) and keeps one comment up to
   date. It is advisory for now and becomes a required check at the end of Phase 2.

The reusable workflows are referenced at `@main`; this repo's `main` only changes through
reviewed PRs.

## CI building blocks

App `ci.yml` files are assembled from the reusable workflows above (`uses:
zollo/platform/.github/workflows/<name>.yml@main`); each file's header has a calling example.
App-specific steps stay in the app (the smoke checks are passed in as `checks`). Audits
(pip-audit, npm audit, Grype) are advisory to start with: they report without failing the
build, and become strict per repo once their findings are cleared.
