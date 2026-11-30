{{/*
A ClusterIP Service for one component, port named "http":
  {{ include "zollo-app.service" (dict "root" . "component" "backend" "port" .Values.service.backendPort) }}
*/}}
{{- define "zollo-app.service" -}}
{{- $root := .root -}}
apiVersion: v1
kind: Service
metadata:
  name: {{ include "zollo-app.fullname" $root }}-{{ .component }}
  labels:
    {{- include "zollo-app.componentLabels" (list $root .component) | nindent 4 }}
spec:
  type: ClusterIP
  selector:
    {{- include "zollo-app.selectorLabels" (list $root .component) | nindent 4 }}
  ports:
    - name: {{ .portName | default "http" }}
      port: {{ .port }}
      targetPort: {{ .targetPort | default "http" }}
{{- end }}
