{{/*
A background process with no Service (a Celery worker or beat, an RQ worker) as a
Deployment. It runs the app's image with its own command, gets the hardened pod
defaults, a writable /tmp (HOME=/tmp) on the read-only root filesystem, and the
component's scheduling values.

  {{ include "zollo-app.worker" (dict
       "root" $ "component" "worker" "values" .Values.worker
       "image" (include "app.backendImage" .) "command" (list "celery" ...)
       "replicas" .Values.worker.replicas            # default 1; 0 is allowed
       "autoscaled" true                             # optional: no replicas (HPA/KEDA owns it)
       "envFrom" (include "app.envFrom" .)           # optional, YAML string or list
       "env" (list (dict "name" "X" "value" "y"))    # optional, added after HOME
       "annotations" (include "app.checksums" .)     # optional, YAML string or dict
       "serviceAccountName" (include "app.fullname" .)  # optional; no API token without it
       "singleton" true) }}                          # optional: Recreate, never two at once

The container runs in /tmp (workingDir and HOME), so files a process writes to its
working directory, such as Celery beat's celerybeat-schedule, land on the writable
emptyDir. "singleton" is for a scheduler (Celery beat): it forces one replica and the
Recreate strategy, so a rollout never runs two schedulers. From `values` it reads
podAnnotations (merged over `annotations`), podSecurityContext, securityContext,
livenessProbe, resources and the scheduling keys.
*/}}
{{/* Internal: a YAML string as is, anything else through toYaml. */}}
{{- define "zollo-app._asYaml" -}}
{{- if kindIs "string" . }}{{ . }}{{ else }}{{ toYaml . }}{{ end }}
{{- end }}

{{- define "zollo-app.worker" -}}
{{- $root := .root -}}
{{- $v := .values | default dict -}}
{{- $component := .component -}}
apiVersion: apps/v1
kind: Deployment
metadata:
  name: {{ include "zollo-app.fullname" $root }}-{{ $component }}
  labels:
    {{- include "zollo-app.componentLabels" (list $root $component) | nindent 4 }}
spec:
  {{- if .singleton }}
  # One scheduler, never two during a rollout (any "replicas" given is ignored).
  replicas: 1
  strategy:
    type: Recreate
  {{- else if not .autoscaled }}
  replicas: {{ if kindIs "invalid" .replicas }}1{{ else }}{{ .replicas }}{{ end }}{{/* unset or nil: 1 */}}
  {{- end }}
  selector:
    matchLabels:
      {{- include "zollo-app.selectorLabels" (list $root $component) | nindent 6 }}
  template:
    metadata:
      {{- $annotations := .annotations | default dict }}
      {{- if kindIs "string" $annotations }}{{ $annotations = fromYaml $annotations }}{{ end }}
      {{- /* values.podAnnotations win over the chart's own annotations on the same key. */}}
      {{- $annotations = merge (deepCopy ($v.podAnnotations | default dict)) $annotations }}
      {{- with $annotations }}
      annotations:
        {{- toYaml . | nindent 8 }}
      {{- end }}
      labels:
        {{- include "zollo-app.componentLabels" (list $root $component) | nindent 8 }}
    spec:
      {{- with .serviceAccountName }}
      serviceAccountName: {{ . }}
      {{- else }}
      automountServiceAccountToken: false
      {{- end }}
      {{- with $root.Values.imagePullSecrets }}
      imagePullSecrets:
        {{- toYaml . | nindent 8 }}
      {{- end }}
      securityContext:
        {{- include "zollo-app.podSecurityContext" $v.podSecurityContext | nindent 8 }}
      containers:
        - name: {{ $component }}
          image: {{ .image | quote }}
          imagePullPolicy: {{ dig "image" "pullPolicy" "IfNotPresent" ($root.Values | merge dict) }}
          command:
            {{- toYaml (required "zollo-app.worker needs a command" .command) | nindent 12 }}
          # Writable working directory and home on a read-only root filesystem.
          workingDir: /tmp
          {{- with .envFrom }}
          envFrom:
            {{- include "zollo-app._asYaml" . | nindent 12 }}
          {{- end }}
          env:
            - { name: HOME, value: /tmp }
            {{- with .env }}
            {{- include "zollo-app._asYaml" . | nindent 12 }}
            {{- end }}
          securityContext:
            {{- include "zollo-app.securityContext" $v.securityContext | nindent 12 }}
          {{- with $v.livenessProbe }}
          livenessProbe:
            {{- toYaml . | nindent 12 }}
          {{- end }}
          {{- with $v.resources }}
          resources:
            {{- toYaml . | nindent 12 }}
          {{- end }}
          volumeMounts:
            - { name: tmp, mountPath: /tmp }
      volumes:
        - name: tmp
          emptyDir: {}
      {{- include "zollo-app.scheduling" $v | nindent 6 }}
{{- end }}
