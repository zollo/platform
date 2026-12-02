# zollo-app (library chart, S5)

Shared Helm helpers for the Zollo app charts, so every chart names, labels, secures, exposes and
monitors its pods the same way.

```yaml
# Chart.yaml of an app chart
dependencies:
  - name: zollo-app
    version: 0.3.0
    repository: oci://ghcr.io/zollo/charts
```

Run `helm dependency build charts/<app>` before `helm lint` / `helm template` / `helm package`
(the packaged app chart carries the library, so Argo CD needs nothing extra).

| Helper | What |
|---|---|
| `zollo-app.name`, `.fullname`, `.chart` | Standard names (`nameOverride` / `fullnameOverride`) |
| `zollo-app.labels`, `.selectorLabels (list . "c")`, `.componentLabels (list . "c")` | Recommended labels plus `app.kubernetes.io/part-of: zollo-platform` |
| `zollo-app.stablePodLabels (list . "c")` | Pod-template labels with no chart or app version, for a StatefulSet (Postgres) that must not restart on every release |
| `zollo-app.tag`, `.image (list . repo)` | Image tag from `image.tag`, else the chart appVersion, else `latest` |
| `zollo-app.podSecurityContext v`, `.securityContext v` | The value given, or the hardened default (non-root, RuntimeDefault seccomp, read-only root, no capabilities) when unset |
| `zollo-app.scheduling v` | nodeSelector / tolerations / affinity / topologySpreadConstraints of one component |
| `zollo-app.service (dict "root" . "component" "c" "port" N)` | ClusterIP Service, port `http` |
| `zollo-app.serviceMonitor (dict "root" . "component" "c")` | ServiceMonitor on `/metrics` when `metrics.serviceMonitor.enabled` |
| `zollo-app.pdb (dict "root" . "component" "c")` | PodDisruptionBudget, `maxUnavailable: 1` unless `podDisruptionBudget.enabled: false` |
| `zollo-app.worker (dict "root" . "component" "c" "values" v "image" i "command" list …)` | Deployment for a process with no Service (Celery worker/beat, RQ worker): hardened defaults, runs in a writable `/tmp`, optional `replicas` (or `autoscaled: true` to leave them to an HPA/KEDA), `env`, `envFrom`, `annotations`, `serviceAccountName` (no API token without one); `singleton: true` = one replica, Recreate (a scheduler) |

`tests/` holds a tiny chart that uses every helper; CI renders it (`helm template`) and checks
the output.

The GHCR package `charts/zollo-app` must be **public** (like the app charts), so app CI and
`helm dependency build` can pull it without credentials. New GHCR packages start private: after
the first release, set its visibility once in the package settings.
