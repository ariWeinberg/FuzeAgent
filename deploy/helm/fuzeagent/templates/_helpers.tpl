{{/* Full release name, capped at 63 chars. */}}
{{- define "fuzeagent.fullname" -}}
{{- .Release.Name | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{/* ServiceAccount name used by the orchestrator (and RBAC). */}}
{{- define "fuzeagent.serviceAccountName" -}}
{{- if .Values.serviceAccount.name -}}
{{- .Values.serviceAccount.name -}}
{{- else -}}
{{- include "fuzeagent.fullname" . }}-orchestrator
{{- end -}}
{{- end -}}

{{/* Name of the Secret the workloads read from (SealedSecret provides it). */}}
{{- define "fuzeagent.secretName" -}}
{{- if .Values.secret.existingSecret -}}
{{- .Values.secret.existingSecret -}}
{{- else -}}
fuzeagent-secrets
{{- end -}}
{{- end -}}

{{/* Common labels. */}}
{{- define "fuzeagent.labels" -}}
app.kubernetes.io/part-of: fuzeagent
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version }}
{{- end -}}

{{/*
Shared DB/queue/cache env vars for the backend services (orchestrator, hierarchy-api).
DATABASE_URL comes from the FuzeInfra handoff Secret. RABBITMQ_PASSWORD comes from
the app SealedSecret and is referenced by RABBITMQ_URL via $(VAR) interpolation.
Redis and RabbitMQ remain in this namespace; PostgreSQL is the FuzeInfra service.
*/}}
{{- define "fuzeagent.telemetryEnv" -}}
- name: LOG_LEVEL
  value: {{ .Values.telemetry.logLevel | default "info" | quote }}
{{- with .Values.telemetry.otelExporterOtlpEndpoint }}
- name: OTEL_EXPORTER_OTLP_ENDPOINT
  value: {{ . | quote }}
{{- end }}
{{- with .Values.telemetry.otelExporterOtlpProtocol }}
- name: OTEL_EXPORTER_OTLP_PROTOCOL
  value: {{ . | quote }}
{{- end }}
{{- with .Values.telemetry.otelTracesSampler }}
- name: OTEL_TRACES_SAMPLER
  value: {{ . | quote }}
{{- end }}
{{- with .Values.telemetry.otelTracesSamplerArg }}
- name: OTEL_TRACES_SAMPLER_ARG
  value: {{ . | quote }}
{{- end }}
{{- end -}}

{{- define "fuzeagent.backendEnv" -}}
{{ include "fuzeagent.telemetryEnv" . }}

- name: RABBITMQ_PASSWORD
  valueFrom:
    secretKeyRef:
      name: {{ include "fuzeagent.secretName" . }}
      key: RABBITMQ_PASSWORD
- name: DATABASE_URL
  valueFrom:
    secretKeyRef:
      name: {{ .Values.database.existingSecret }}
      key: DATABASE_URL
- name: REDIS_URL
  value: "redis://redis:{{ .Values.redis.port }}"
- name: RABBITMQ_URL
  value: "amqp://{{ .Values.rabbitmq.user }}:$(RABBITMQ_PASSWORD)@rabbitmq:{{ .Values.rabbitmq.port }}/"
{{- end -}}
