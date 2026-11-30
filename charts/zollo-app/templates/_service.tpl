{{/*
A ClusterIP Service for one component, port named "http" (or portName; a ServiceMonitor
scrapes metrics.serviceMonitor.port, default "http", so keep the two in step):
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
      port: {{ required "zollo-app.service: port is required" .port }}
      targetPort: {{ .targetPort | default "http" }}
{{- end }}
