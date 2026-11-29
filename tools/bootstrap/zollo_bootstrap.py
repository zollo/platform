"""Apply (or check) the Zollo Platform baseline in a repo checkout.

Writes the managed files every Zollo repo shares:

- `.github/workflows/claude-review.yml` and `pr-title.yml`: callers of the reusable workflows
- `renovate.json`: extends the platform preset (merged into an existing file)
- `docs/agents/*.md`: issue tracker, triage labels and domain-doc notes for the engineering skills
- `CLAUDE.md`: the "Zollo Platform" + "Agent skills" block between managed markers
- `.claude/settings.json`: the zollo-platform marketplace and plugins (merged, other keys kept)

Usage:
    python tools/bootstrap/zollo_bootstrap.py PATH [--infra] [--check]

`--infra` is for infrastructure repos (homelab-k8s): Renovate never automerges there, and PR
titles are not forced into Conventional Commits (nothing is versioned from them).
`--check` writes nothing and exits 1 if any managed file would change.
Standard library only.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

TEMPLATES = Path(__file__).resolve().parent / "templates"

MARKETPLACE = "zollo-platform"
MARKETPLACE_SOURCE = {"source": {"source": "github", "repo": "zollo/platform"}}
PLUGINS = ["zollo-platform", "mattpocock-skills", "logo-design"]
RENOVATE_PRESET = "github>zollo/platform//renovate/default"
INFRA_RULE = {
    "description": "Infrastructure repo: never automerge (zollo/platform bootstrap --infra).",
    "matchUpdateTypes": ["major", "minor", "patch", "pin", "digest"],
    "automerge": False,
}

BEGIN = "<!-- zollo-platform:begin (managed by zollo/platform tools/bootstrap; edit there) -->"
END = "<!-- zollo-platform:end -->"


def _template(name: str) -> str:
    return (TEMPLATES / name).read_text()


def _dump_json(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def _load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    text = path.read_text().strip()
    return json.loads(text) if text else {}


def claude_md(current: str | None) -> str:
    block = f"{BEGIN}\n{_template('claude-md-section.md').rstrip()}\n{END}\n"
    if current is None:
        return "# CLAUDE.md\n\n" + block
    if BEGIN in current and END in current:
        head, rest = current.split(BEGIN, 1)
        _, tail = rest.split(END, 1)
        return head + block.rstrip("\n") + tail if tail.strip() else head + block
    return current.rstrip("\n") + "\n\n" + block


def renovate(current: dict, infra: bool) -> dict:
    data = {"$schema": "https://docs.renovatebot.com/renovate-schema.json", **current}
    extends = [e for e in data.get("extends", []) if e != RENOVATE_PRESET]
    data["extends"] = [RENOVATE_PRESET, *extends]
    rules = [r for r in data.get("packageRules", []) if r.get("description") != INFRA_RULE["description"]]
    if infra:
        rules.append(INFRA_RULE)
    if rules:
        data["packageRules"] = rules
    else:
        data.pop("packageRules", None)
    return data


def claude_settings(current: dict) -> dict:
    data = dict(current)
    markets = dict(data.get("extraKnownMarketplaces", {}))
    markets[MARKETPLACE] = MARKETPLACE_SOURCE
    data["extraKnownMarketplaces"] = markets
    enabled = dict(data.get("enabledPlugins", {}))
    for plugin in PLUGINS:
        enabled[f"{plugin}@{MARKETPLACE}"] = True
    data["enabledPlugins"] = enabled
    return data


def planned_files(repo: Path, infra: bool) -> dict[Path, str]:
    """Return {path: desired content} for every managed file."""
    files = {repo / ".github/workflows/claude-review.yml": _template("workflows/claude-review.yml")}
    if not infra:
        files[repo / ".github/workflows/pr-title.yml"] = _template("workflows/pr-title.yml")
    for name in ("issue-tracker.md", "triage-labels.md", "domain.md"):
        files[repo / "docs/agents" / name] = _template(f"agents/{name}")

    renovate_path = repo / "renovate.json"
    files[renovate_path] = _dump_json(renovate(_load_json(renovate_path), infra))

    settings_path = repo / ".claude/settings.json"
    files[settings_path] = _dump_json(claude_settings(_load_json(settings_path)))

    md_path = repo / "CLAUDE.md"
    files[md_path] = claude_md(md_path.read_text() if md_path.exists() else None)
    return files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo", type=Path, help="path to the repo checkout")
    parser.add_argument(
        "--infra", action="store_true", help="infrastructure repo: no Renovate automerge, no PR-title check"
    )
    parser.add_argument("--check", action="store_true", help="exit 1 if anything would change; write nothing")
    args = parser.parse_args(argv)

    repo = args.repo.resolve()
    if not (repo / ".git").exists():
        parser.error(f"{repo} is not a git checkout")

    changed = []
    for path, content in planned_files(repo, args.infra).items():
        if path.exists() and path.read_text() == content:
            continue
        changed.append(path.relative_to(repo))
        if not args.check:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)

    verb = "would change" if args.check else "updated"
    for rel in changed:
        print(f"{verb}: {rel}")
    if not changed:
        print("up to date")
    return 1 if args.check and changed else 0


if __name__ == "__main__":
    sys.exit(main())
