{{/*
A ServiceMonitor (Prometheus Operator) scraping one component's Service, when
.Values.metrics.serviceMonitor.enabled. The apps serve Prometheus metrics at
/metrics on their http port (zollo_platform.observability):
  {{ include "zollo-app.serviceMonitor" (dict "root" . "component" "backend") }}

Values (all optional):
  metrics:
    serviceMonitor:
      enabled: false
      interval: 30s
      scrapeTimeout: 10s
      path: /metrics
      port: http
      labels: {}      # e.g. the label your Prometheus selects ServiceMonitors by
*/}}
{{- define "zollo-app.serviceMonitor" -}}
{{- $root := .root -}}
{{- $sm := (($root.Values.metrics | default dict).serviceMonitor | default dict) -}}
{{- if $sm.enabled }}
apiVersion: monitoring.coreos.com/v1
kind: ServiceMonitor
metadata:
  name: {{ include "zollo-app.fullname" $root }}-{{ .component }}
  labels:
    {{- include "zollo-app.componentLabels" (list $root .component) | nindent 4 }}
    {{- with $sm.labels }}
    {{- toYaml . | nindent 4 }}
    {{- end }}
spec:
  selector:
    matchLabels:
      {{- include "zollo-app.selectorLabels" (list $root .component) | nindent 6 }}
  namespaceSelector:
    matchNames: [{{ $root.Release.Namespace | quote }}]
  endpoints:
    - port: {{ $sm.port | default "http" }}
      path: {{ $sm.path | default "/metrics" }}
      interval: {{ $sm.interval | default "30s" }}
      scrapeTimeout: {{ $sm.scrapeTimeout | default "10s" }}
{{- end }}
{{- end }}
