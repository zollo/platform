{{/*
Names and labels. Every helper takes the chart's root context (.), so an app chart
can wrap it under its own name, e.g.
  {{- define "navi.fullname" -}}{{ include "zollo-app.fullname" . }}{{- end }}
*/}}

{{- define "zollo-app.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{- define "zollo-app.fullname" -}}
{{- if .Values.fullnameOverride }}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- $name := default .Chart.Name .Values.nameOverride }}
{{- if contains $name .Release.Name }}
{{- .Release.Name | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" }}
{{- end }}
{{- end }}
{{- end }}

{{- define "zollo-app.chart" -}}
{{- printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{- define "zollo-app.labels" -}}
helm.sh/chart: {{ include "zollo-app.chart" . }}
app.kubernetes.io/name: {{ include "zollo-app.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- if .Chart.AppVersion }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
{{- end }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
app.kubernetes.io/part-of: zollo-platform
{{- end }}

{{/* Selector labels for one component: include "zollo-app.selectorLabels" (list . "backend") */}}
{{- define "zollo-app.selectorLabels" -}}
{{- $root := index . 0 -}}
app.kubernetes.io/name: {{ include "zollo-app.name" $root }}
app.kubernetes.io/instance: {{ $root.Release.Name }}
app.kubernetes.io/component: {{ index . 1 }}
{{- end }}

{{/* Labels for one component's objects and pods: (list . "backend") */}}
{{- define "zollo-app.componentLabels" -}}
{{- include "zollo-app.labels" (index . 0) }}
app.kubernetes.io/component: {{ index . 1 }}
{{- end }}

{{/*
Pod-template labels that never change between releases: (list . "postgres"). Use them for
a StatefulSet whose pod should restart only when its spec really changes (a database).
componentLabels carry the chart and app versions, so every release would restart it.
*/}}
{{- define "zollo-app.stablePodLabels" -}}
{{- include "zollo-app.selectorLabels" . }}
app.kubernetes.io/managed-by: {{ (index . 0).Release.Service }}
app.kubernetes.io/part-of: zollo-platform
{{- end }}

{{/* Image tag: .Values.image.tag (quote numeric tags like "1.10" in values), else the chart appVersion (a published chart), else "latest". */}}
{{- define "zollo-app.tag" -}}
{{- dig "image" "tag" "" (.Values | merge dict) | toString | default .Chart.AppVersion | default "latest" }}
{{- end }}

{{/* "<repository>:<tag>" for one image repository: (list . .Values.image.backend) */}}
{{- define "zollo-app.image" -}}
{{- printf "%s:%s" (index . 1) (include "zollo-app.tag" (index . 0)) }}
{{- end }}
