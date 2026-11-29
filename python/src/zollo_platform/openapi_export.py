"""Write an app's OpenAPI spec (and MCP tool list) to files.

    python -m zollo_platform.openapi_export app.main:app ../docs/openapi.json \\
        [--mcp app.main:mcp --mcp-tools ../docs/mcp-tools.json] [--version X.Y.Z]

CI checks that the committed files are current and attaches versioned copies to every
release. Apps usually keep a two-line `app/openapi_export.py` that calls `export()`.
"""

from __future__ import annotations

import argparse
import importlib
import json
from pathlib import Path
from typing import Any


def _load(target: str) -> Any:
    module, _, attr = target.partition(":")
    if not attr:
        raise SystemExit(f"{target!r}: expected 'module:attribute'")
    return getattr(importlib.import_module(module), attr)


def _write(path: Path, doc: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2, sort_keys=False) + "\n")


def export(
    app: Any,
    output: Path,
    *,
    mcp: Any = None,
    mcp_tools: Path | None = None,
    version: str | None = None,
) -> None:
    spec = app.openapi()
    if version:
        spec = {**spec, "info": {**spec["info"], "version": version}}
    _write(output, spec)
    print(f"Wrote {output} ({len(spec['paths'])} paths)")
    if mcp_tools is not None:
        if mcp is None:
            raise SystemExit("--mcp-tools needs the app's OpenAPIMCP instance")
        from zollo_platform.mcp import tools_document

        doc = tools_document(mcp)
        _write(mcp_tools, doc)
        print(f"Wrote {mcp_tools} ({len(doc['tools'])} tools)")


def cli(
    argv: list[str] | None = None, *, app_target: str | None = None, mcp_target: str | None = None
) -> None:
    """Command line. Apps pass their own targets so their wrapper keeps its old usage:
    `python -m app.openapi_export OUTPUT [--mcp-tools FILE] [--version X]`."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    if app_target is None:
        parser.add_argument("app", help="module:attribute of the FastAPI app")
    parser.add_argument("output", type=Path)
    if mcp_target is None:
        parser.add_argument("--mcp", default=None, help="module:attribute of the OpenAPIMCP instance")
    parser.add_argument("--mcp-tools", type=Path, default=None, help="Also write the MCP tool list.")
    parser.add_argument("--version", default=None, help="Override info.version.")
    args = parser.parse_args(argv)
    app = _load(app_target or args.app)
    mcp_ref = mcp_target or getattr(args, "mcp", None)
    mcp = _load(mcp_ref) if (mcp_ref and args.mcp_tools) else None
    export(app, args.output, mcp=mcp, mcp_tools=args.mcp_tools, version=args.version)


if __name__ == "__main__":
    cli()
