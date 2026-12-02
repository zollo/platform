"""Render the sample chart with the zollo-app library and check the output (needs helm).

python3 charts/zollo-app/tests/check.py
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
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
        "--set-json", 'worker.securityContext={"allowPrivilegeEscalation":false}',
    )  # fmt: skip
    for text in ("kind: ServiceMonitor", "kind: PodDisruptionBudget", "readOnlyRootFilesystem"):
        expect(text, off, present=False)
    expect("sample-backend:1.10", off)
    off_worker = off.split("name: s-sample-worker", 1)[1].split("\n---", 1)[0]
    expect("allowPrivilegeEscalation: false", off_worker)

    expect("maxUnavailable: 0", render("--set", "podDisruptionBudget.maxUnavailable=0"))

    # A release must not change the Postgres pod template (that would restart the database).
    sts = out.split("kind: StatefulSet", 1)[1]
    pod_labels = sts.split("template:", 1)[1].split("spec:", 1)[0]
    expect("app.kubernetes.io/component: postgres", pod_labels)
    expect("app.kubernetes.io/part-of: zollo-platform", pod_labels)
    for text in ("helm.sh/chart", "app.kubernetes.io/version"):
        expect(text, pod_labels, present=False)

    # Workers: no Service, hardened, writable /tmp; beat is a Recreate singleton.
    worker = out.split("name: s-sample-worker", 1)[1].split("\n---", 1)[0]
    for text in (
        "replicas: 2",
        "app.kubernetes.io/component: worker",
        "checksum/config: user",
        'extra: "yes"',
        "name: sample-secrets",
        "name: QUEUE",
        "readOnlyRootFilesystem: true",
        "mountPath: /tmp",
        "workingDir: /tmp",
        "value: /tmp",
        "automountServiceAccountToken: false",
        "kubernetes.io/os: linux",
        "cpu: 10m",
    ):
        expect(text, worker)
    expect("strategy:", worker, present=False)
    expect("checksum/config: abc", worker, present=False)  # podAnnotations win
    scaled = out.split("name: s-sample-scaled", 1)[1].split("\n---", 1)[0]
    for text in ("serviceAccountName: sample-sa", "name: sample-config", 'a: "1"'):
        expect(text, scaled)
    for text in ("replicas:", "automountServiceAccountToken", "map["):
        expect(text, scaled, present=False)
    zero = render("--set", "worker.replicas=0").split("name: s-sample-worker", 1)[1]
    expect("replicas: 0", zero.split("\n---", 1)[0])
    beat = out.split("name: s-sample-beat", 1)[1].split("\n---", 1)[0]
    for text in ("replicas: 1", "type: Recreate", "- beat"):
        expect(text, beat)

    # The packaged library ships templates only, never the sample (which vendors a copy).
    with tempfile.TemporaryDirectory() as pkg:
        helm("package", str(HERE.parent), "-d", pkg)
        (tgz,) = Path(pkg).glob("zollo-app-*.tgz")
        listing = subprocess.run(["tar", "tzf", str(tgz)], check=True, capture_output=True, text=True).stdout
    expect("zollo-app/tests/", listing, present=False)
    expect("zollo-app/templates/_names.tpl", listing)

    for failure in failures:
        print(failure)
    print("zollo-app: " + ("FAILED" if failures else "ok"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
