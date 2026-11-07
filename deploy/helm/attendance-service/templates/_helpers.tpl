{{/* Environment shared by the service and the migration Job: the password comes from the Secret, and DATABASE_URL is built from it
     ($(DB_PASSWORD) is filled in by Kubernetes). */}}
{{- define "attendance-service.databaseEnv" -}}
- name: DB_PASSWORD
  valueFrom:
    secretKeyRef:
      name: {{ .Values.database.secret }}
      key: password
- name: DATABASE_URL
  value: "postgresql+psycopg://{{ .Values.database.user }}:$(DB_PASSWORD)@{{ .Values.database.host }}:{{ .Values.database.port }}/{{ .Values.database.name }}"
{{- end -}}

{{/* Labels every pod of the service carries; the Service and the PDB select only these, so they
     cover both Deployments (decision 037). */}}
{{- define "attendance-service.podLabels" -}}
app.kubernetes.io/name: {{ .Chart.Name }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}
