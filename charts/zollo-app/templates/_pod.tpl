{{/*
Pod defaults. The hardened baseline (P5): non-root, RuntimeDefault seccomp, no
privilege escalation, read-only root filesystem, no capabilities. The UID is the
image's own (numeric) USER; set runAsUser/fsGroup in the app's values when a volume
needs them. Apps that need
less (nginx images that start as root) pass their own values instead.
*/}}

{{- define "zollo-app.defaultPodSecurityContext" -}}
runAsNonRoot: true
seccompProfile:
  type: RuntimeDefault
{{- end }}

{{- define "zollo-app.defaultSecurityContext" -}}
allowPrivilegeEscalation: false
readOnlyRootFilesystem: true
capabilities:
  drop: [ALL]
{{- end }}

{{/* Pod security context: the component's value, or the hardened default when it is unset. */}}
{{- define "zollo-app.podSecurityContext" -}}
{{- if kindIs "invalid" . }}
{{- include "zollo-app.defaultPodSecurityContext" "" }}
{{- else }}
{{- toYaml . }}
{{- end }}
{{- end }}

{{/* Container security context: the component's value, or the hardened default when it is unset. */}}
{{- define "zollo-app.securityContext" -}}
{{- if kindIs "invalid" . }}
{{- include "zollo-app.defaultSecurityContext" "" }}
{{- else }}
{{- toYaml . }}
{{- end }}
{{- end }}

{{/*
Scheduling for a pod spec, from one component's values (nodeSelector, tolerations,
affinity, topologySpreadConstraints). Indent it to the pod spec:
  {{- include "zollo-app.scheduling" .Values.backend | nindent 6 }}
*/}}
{{- define "zollo-app.scheduling" -}}
{{- $v := . | default dict }}
{{- with $v.nodeSelector }}
nodeSelector:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- with $v.tolerations }}
tolerations:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- with $v.affinity }}
affinity:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- with $v.topologySpreadConstraints }}
topologySpreadConstraints:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- end }}
