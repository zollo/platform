---
name: zollo-pr-ready
description: Get a branch ready for a pull request in a Zollo app repo, then open it. Runs the repo's checks, reviews the diff against main with the two-axis code-review skill (standards + spec) and a bug-focused pass, fixes every reasonable finding, re-commits until the review is clean, and opens the PR with a review summary. Use before raising any PR in a Zollo repo, and when asked to "get this PR-ready", "review and open a PR", or to address Claude review findings on an open PR.
---

# Zollo PR-ready

Every Zollo PR goes through this loop **before** it is raised. The `claude-review` check in CI
runs the same review again as a backstop; it should find nothing new.

## 1. Preconditions

- You are on a feature branch, not `main`, and the work is committed.
- `git fetch origin main` so the comparison point is current.
- Know the **spec**: the GitHub issue the work closes (`gh issue view <n>`), otherwise the
  request you were given in this conversation. Write it down in one or two sentences; it becomes
  the Spec axis input and the PR description's summary.

## 2. Run the repo's own checks

Use the commands in the repo's CLAUDE.md (backend lint + tests, migrations check, frontend build +
tests, OpenAPI / MCP / generated-file freshness). Fix failures before reviewing: a review of
broken code wastes a round. If this machine can't run a check (missing toolchain), say which and
rely on CI for it.

## 3. Review

Run both reviews on `origin/main...HEAD`:

1. **Two-axis review**: the `mattpocock-skills:code-review` skill with fixed point `origin/main`.
   The tracker is GitHub Issues (`docs/agents/issue-tracker.md`). Give it the spec from step 1 if
   no issue is referenced in the commits.
2. **Bug pass**: Claude Code's built-in `/code-review` on the same diff, if it is available here
   (it looks for correctness bugs, which the two-axis review does not).

## 4. Fix

Sort every finding into one of two lists:

- **Fix**: a documented-standard violation, a spec gap or wrong implementation, a real bug, or a
  smell that is cheap to fix and makes the change clearer.
- **Skip, with a one-line reason**: a judgement-call smell where the current shape is the better
  trade-off, something outside this PR's scope (note it as a follow-up issue if it matters), or a
  finding that is wrong.

"Reasonable" means a careful reviewer would expect it fixed in this PR. When unsure, fix it.

Apply the fixes, re-run the affected checks from step 2, and commit
(`git commit -m "fix: address review findings"` or fold into the relevant commit). Then run
step 3 again. Stop when a round produces nothing in the Fix list, or after three rounds (report
what is left).

## 5. Open the PR

- Title: a Conventional Commit (`feat:`, `fix:`, `chore:`, ...): it becomes the squash commit
  and drives the version bump.
- Body: the repo's PR template if it has one, plus a section:

  ```markdown
  ## Review
  Reviewed with zollo-pr-ready (code-review: standards + spec, plus bug pass), N rounds.
  - Fixed: <one line each>
  - Skipped: <finding>: <reason>
  ```

## 6. After the PR is open

When the `claude-review` comment arrives (or a human review), treat its findings the same way:
fix the reasonable ones, push, and reply with what was fixed or skipped. Do not re-raise the PR.
