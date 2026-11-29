import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bootstrap"))
import zollo_bootstrap as zb  # noqa: E402


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    return tmp_path


def run(repo: Path, *args: str) -> int:
    return zb.main([str(repo), *args])


def test_fresh_repo_gets_every_managed_file(repo: Path) -> None:
    assert run(repo) == 0
    for rel in [
        ".github/workflows/claude-review.yml",
        ".github/workflows/pr-title.yml",
        "docs/agents/issue-tracker.md",
        "docs/agents/triage-labels.md",
        "docs/agents/domain.md",
        "renovate.json",
        ".claude/settings.json",
        "CLAUDE.md",
    ]:
        assert (repo / rel).exists(), rel
    assert run(repo, "--check") == 0


def test_check_reports_drift_without_writing(repo: Path) -> None:
    assert run(repo, "--check") == 1
    assert not (repo / "renovate.json").exists()


def test_idempotent_and_keeps_existing_content(repo: Path) -> None:
    (repo / "CLAUDE.md").write_text("# CLAUDE.md\n\nApp notes.\n")
    (repo / ".claude").mkdir()
    (repo / ".claude/settings.json").write_text(json.dumps({"permissions": {"allow": ["Bash(git log *)"]}}))
    (repo / "renovate.json").write_text(json.dumps({"extends": ["config:best-practices"]}))

    run(repo)
    first = {p: p.read_text() for p in repo.rglob("*") if p.is_file() and ".git" not in p.parts}
    run(repo)
    second = {p: p.read_text() for p in repo.rglob("*") if p.is_file() and ".git" not in p.parts}
    assert first == second

    md = (repo / "CLAUDE.md").read_text()
    assert md.startswith("# CLAUDE.md\n\nApp notes.\n")
    assert md.count(zb.BEGIN) == 1 and md.count(zb.END) == 1

    settings = json.loads((repo / ".claude/settings.json").read_text())
    assert settings["permissions"] == {"allow": ["Bash(git log *)"]}
    assert settings["enabledPlugins"]["mattpocock-skills@zollo-platform"] is True

    reno = json.loads((repo / "renovate.json").read_text())
    assert reno["extends"] == [zb.RENOVATE_PRESET, "config:best-practices"]


def test_managed_block_is_replaced_in_place(repo: Path) -> None:
    (repo / "CLAUDE.md").write_text(f"# CLAUDE.md\n\n{zb.BEGIN}\nold\n{zb.END}\n\n## After\n\nkept\n")
    run(repo)
    md = (repo / "CLAUDE.md").read_text()
    assert "old" not in md
    assert md.endswith("## After\n\nkept\n")
    assert "## Zollo Platform" in md


def test_infra_disables_automerge_and_can_be_removed(repo: Path) -> None:
    run(repo, "--infra")
    assert not (repo / ".github/workflows/pr-title.yml").exists()
    rules = json.loads((repo / "renovate.json").read_text())["packageRules"]
    assert rules == [zb.INFRA_RULE]
    run(repo)
    assert "packageRules" not in json.loads((repo / "renovate.json").read_text())


def test_templates_point_at_published_workflows() -> None:
    root = Path(__file__).resolve().parents[2]
    for name in ("claude-review.yml", "pr-title.yml"):
        caller = (zb.TEMPLATES / "workflows" / name).read_text()
        assert f"zollo/platform/.github/workflows/{name}@main" in caller
        assert (root / ".github/workflows" / name).exists()


def test_marketplace_lists_enabled_plugins() -> None:
    root = Path(__file__).resolve().parents[2]
    market = json.loads((root / ".claude-plugin/marketplace.json").read_text())
    assert market["name"] == zb.MARKETPLACE
    assert {p["name"] for p in market["plugins"]} == set(zb.PLUGINS)
