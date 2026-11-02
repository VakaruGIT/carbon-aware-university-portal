{{- /* Labels shared by every object of the chart. */}}
{{- define "gateway.labels" -}}
app.kubernetes.io/name: {{ .Chart.Name }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{- /* How an Ingress annotation names a Middleware of this chart: <namespace>-<name>@kubernetescrd. */}}
{{- define "gateway.middleware" -}}
{{ .root.Release.Namespace }}-{{ .name }}@kubernetescrd
{{- end }}

{{- /* Middlewares of every /api route, in order: refuse big bodies, add headers, strip /api/<name>. */}}
{{- define "gateway.apiMiddlewares" -}}
{{ include "gateway.middleware" (dict "root" . "name" "gateway-body-limit") }},
{{- include "gateway.middleware" (dict "root" . "name" "gateway-api-headers") }},
{{- include "gateway.middleware" (dict "root" . "name" "gateway-strip-prefix") }}
{{- end }}

{{- /* Annotations of an /api Ingress: HTTPS only (websecure, Traefik's default certificate). */}}
{{- define "gateway.httpsAnnotations" -}}
traefik.ingress.kubernetes.io/router.entrypoints: websecure
traefik.ingress.kubernetes.io/router.tls: "true"
{{- end }}
