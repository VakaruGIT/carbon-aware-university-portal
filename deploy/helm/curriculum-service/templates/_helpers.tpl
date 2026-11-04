{{/* Environment shared by the service and the migration Job: the password comes from the Secret, and DATABASE_URL is built from it
     ($(DB_PASSWORD) is filled in by Kubernetes). */}}
{{- define "curriculum-service.databaseEnv" -}}
- name: DB_PASSWORD
  valueFrom:
    secretKeyRef:
      name: {{ .Values.database.secret }}
      key: password
- name: DATABASE_URL
  value: "postgresql+psycopg://{{ .Values.database.user }}:$(DB_PASSWORD)@{{ .Values.database.host }}:{{ .Values.database.port }}/{{ .Values.database.name }}"
- name: AUTH_SERVICE_URL
  value: {{ .Values.auth.url | quote }}
- name: PEOPLE_SERVICE_URL
  value: {{ .Values.people.url | quote }}
- name: PEOPLE_TIMEOUT
  value: {{ .Values.people.timeoutSeconds | quote }}
- name: SCHEDULE_SERVICE_URL
  value: {{ .Values.schedule.url | quote }}
- name: SCHEDULE_TIMEOUT
  value: {{ .Values.schedule.timeoutSeconds | quote }}
{{- end -}}
