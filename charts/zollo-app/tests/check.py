"""Render the sample chart with the zollo-app library and check the output (needs helm).

python3 charts/zollo-app/tests/check.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAMPLE = HERE / "sample"


def helm(*args: str) -> str:
    return subprocess.run(["helm", *args], check=True, capture_output=True, text=True).stdout


def render(*extra: str) -> str:
    return helm("template", "s", str(SAMPLE), "-n", "ns", *extra)


def main() -> int:
    helm("lint", str(HERE.parent))
    helm("dependency", "build", str(SAMPLE))
    helm("lint", str(SAMPLE))
    failures: list[str] = []

    def expect(text: str, out: str, present: bool = True) -> None:
        if (text in out) != present:
            failures.append(f"{'missing' if present else 'unexpected'}: {text}")

    out = render()
    for text in (
        "kind: ServiceMonitor",
        "kind: PodDisruptionBudget",
        "maxUnavailable: 1",
        'image: "ghcr.io/zollo/sample-backend:1.2.3"',
        "app.kubernetes.io/part-of: zollo-platform",
        "readOnlyRootFilesystem: true",
        "runAsNonRoot: true",
        "kubernetes.io/os: linux",
        'matchNames: ["ns"]',
    ):
        expect(text, out)

    off = render(
        "--set", "metrics.serviceMonitor.enabled=false",
        "--set", "podDisruptionBudget.enabled=false",
        "--set-string", "image.tag=1.10",
        "--set-json", 'backend.securityContext={"allowPrivilegeEscalation":false}',
    )  # fmt: skip
    for text in ("kind: ServiceMonitor", "kind: PodDisruptionBudget", "readOnlyRootFilesystem"):
        expect(text, off, present=False)
    expect("sample-backend:1.10", off)

    expect("maxUnavailable: 0", render("--set", "podDisruptionBudget.maxUnavailable=0"))

    # The packaged library ships templates only, never the sample (which vendors a copy).
    listing = subprocess.run(
        ["sh", "-c", f"cd {HERE.parent.parent} && helm package zollo-app -d /tmp/zollo-app-pkg >/dev/null "
         "&& tar tzf /tmp/zollo-app-pkg/zollo-app-*.tgz"],
        check=True, capture_output=True, text=True,
    ).stdout  # fmt: skip
    expect("zollo-app/tests/", listing, present=False)
    expect("zollo-app/templates/_names.tpl", listing)

    for failure in failures:
        print(failure)
    print("zollo-app: " + ("FAILED" if failures else "ok"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
