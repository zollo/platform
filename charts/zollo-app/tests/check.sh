#!/usr/bin/env bash
# Renders the sample chart with the library and checks the output. Needs helm.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
helm lint "$here/.."
helm dependency build "$here/sample" > /dev/null
helm lint "$here/sample"

out=$(helm template s "$here/sample" -n ns)
expect() { grep -qF -- "$1" <<<"$out" || { echo "missing: $1"; exit 1; }; }
expect 'kind: ServiceMonitor'
expect 'kind: PodDisruptionBudget'
expect 'maxUnavailable: 1'
expect 'image: "ghcr.io/zollo/sample-backend:1.2.3"'
expect 'app.kubernetes.io/part-of: zollo-platform'
expect 'readOnlyRootFilesystem: true'
expect 'runAsNonRoot: true'
expect 'kubernetes.io/os: linux'
expect 'matchNames: ["ns"]'

off=$(helm template s "$here/sample" -n ns \
  --set metrics.serviceMonitor.enabled=false --set podDisruptionBudget.enabled=false \
  --set image.tag=9.9.9 --set-json 'backend.securityContext={"allowPrivilegeEscalation":false}')
for unwanted in 'kind: ServiceMonitor' 'kind: PodDisruptionBudget' 'readOnlyRootFilesystem'; do
  if grep -qF -- "$unwanted" <<<"$off"; then echo "unexpected: $unwanted"; exit 1; fi
done
grep -qF 'sample-backend:9.9.9' <<<"$off" || { echo "image.tag not used"; exit 1; }
echo "zollo-app: ok"
