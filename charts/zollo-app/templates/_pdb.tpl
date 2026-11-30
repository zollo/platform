{{/*
A PodDisruptionBudget for one component, unless .Values.podDisruptionBudget.enabled
is false. maxUnavailable (default 1) instead of minAvailable, so a single-replica
dev deployment never blocks a node drain:
  {{ include "zollo-app.pdb" (dict "root" . "component" "backend") }}
*/}}
{{- define "zollo-app.pdb" -}}
{{- $root := .root -}}
{{- $pdb := $root.Values.podDisruptionBudget | default dict -}}
{{- if ne (toString $pdb.enabled) "false" }}
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: {{ include "zollo-app.fullname" $root }}-{{ .component }}
  labels:
    {{- include "zollo-app.componentLabels" (list $root .component) | nindent 4 }}
spec:
  maxUnavailable: {{ hasKey $pdb "maxUnavailable" | ternary $pdb.maxUnavailable 1 }}
  selector:
    matchLabels:
      {{- include "zollo-app.selectorLabels" (list $root .component) | nindent 6 }}
{{- end }}
{{- end }}
