{{/* Environment shared by the service and the migration Job: the password comes from the
     Secret, and DATABASE_URL is built from it ($(DB_PASSWORD) is filled in by Kubernetes). */}}
{{- define "anomaly-service.databaseEnv" -}}
- name: DB_PASSWORD
  valueFrom:
    secretKeyRef:
      name: {{ .Values.database.secret }}
      key: password
- name: DATABASE_URL
  value: "postgresql+psycopg://{{ .Values.database.user }}:$(DB_PASSWORD)@{{ .Values.database.host }}:{{ .Values.database.port }}/{{ .Values.database.name }}"
{{- end -}}
