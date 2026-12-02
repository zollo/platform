{{/*
A background process with no Service (a Celery worker or beat, an RQ worker) as a
Deployment. It runs the app's image with its own command, gets the hardened pod
defaults, a writable /tmp (HOME=/tmp) on the read-only root filesystem, and the
component's scheduling values.

  {{ include "zollo-app.worker" (dict
       "root" $ "component" "worker" "values" .Values.worker
       "image" (include "app.backendImage" .) "command" (list "celery" ...)
       "replicas" .Values.worker.replicas
       "envFrom" (include "app.envFrom" .)          # optional, YAML list
       "annotations" (include "app.checksums" .)    # optional, YAML map
       "serviceAccountName" (include "app.fullname" .)  # optional
       "singleton" true) }}                         # optional: Recreate, never two at once

"singleton" is for a scheduler (Celery beat): it forces one replica and the Recreate
strategy, so a rollout never runs two schedulers. From `values` it reads
podAnnotations, podSecurityContext, securityContext, livenessProbe, resources and the
scheduling keys.
*/}}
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
  replicas: {{ if .singleton }}1{{ else }}{{ .replicas | default 1 }}{{ end }}
  {{- if .singleton }}
  strategy:
    type: Recreate
  {{- end }}
  selector:
    matchLabels:
      {{- include "zollo-app.selectorLabels" (list $root $component) | nindent 6 }}
  template:
    metadata:
      {{- if or .annotations $v.podAnnotations }}
      annotations:
        {{- with .annotations }}
        {{- . | nindent 8 }}
        {{- end }}
        {{- with $v.podAnnotations }}
        {{- toYaml . | nindent 8 }}
        {{- end }}
      {{- end }}
      labels:
        {{- include "zollo-app.componentLabels" (list $root $component) | nindent 8 }}
    spec:
      {{- with .serviceAccountName }}
      serviceAccountName: {{ . }}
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
            {{- toYaml .command | nindent 12 }}
          {{- with .envFrom }}
          envFrom:
            {{- . | nindent 12 }}
          {{- end }}
          env:
            # Writable home on a read-only root filesystem.
            - { name: HOME, value: /tmp }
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
