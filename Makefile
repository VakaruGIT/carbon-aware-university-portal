CLUSTER_NAME := carbon-portal
CLUSTER_CONFIG := deploy/k3d/cluster.yaml
KUBE_CONTEXT := k3d-$(CLUSTER_NAME)
SERVICE ?= carbon-service
PORT ?= 8000
NAMESPACE := carbon-portal
MONITORING_NAMESPACE := monitoring
# Databases of deploy/helm/postgres/values.yaml (a test checks both lists are the same).
POSTGRES_DBS := auth people classes
# Pinned chart version: same stack for everyone (deploy/monitoring/README.md).
KPS_VERSION := 92.14.0
# New tag on every deploy, so Kubernetes always rolls out the freshly built image.
TAG := dev-$(shell date +%Y%m%d%H%M%S)
# First admin of auth-service; the password is random and lives only in the Secret auth-admin.
AUTH_ADMIN_EMAIL ?= admin@uni.example
# Extra helm options, e.g. HELM_ARGS="-f deploy/helm/region-scheduler/values-demo.yaml"
HELM_ARGS ?=

.PHONY: help cluster-up cluster-rename cluster-status cluster-down dev deploy undeploy monitoring-up monitoring-down grafana-password dashboard-up dashboard-down postgres-up postgres-down auth-up auth-admin-password

help: ## Show available commands
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-16s %s\n", $$1, $$2}'

cluster-up: ## Create the local k3d cluster (skips if it exists)
	@if k3d cluster get $(CLUSTER_NAME) >/dev/null 2>&1; then \
		echo "Cluster $(CLUSTER_NAME) already exists."; \
		kubectl config use-context $(KUBE_CONTEXT); \
	else \
		k3d cluster create --config $(CLUSTER_CONFIG) --wait && "$(MAKE)" --no-print-directory cluster-rename; \
	fi

cluster-rename: ## Give the node containers readable names in Docker (platform, west, central, south)
	@docker rename k3d-$(CLUSTER_NAME)-server-0 platform
	@docker rename k3d-$(CLUSTER_NAME)-agent-0 west
	@docker rename k3d-$(CLUSTER_NAME)-agent-1 central
	@docker rename k3d-$(CLUSTER_NAME)-agent-2 south
	@echo "Docker containers renamed: platform, west, central, south"

cluster-status: ## Show nodes with their role and region labels
	kubectl --context $(KUBE_CONTEXT) get nodes -L role -L region

cluster-down: ## Delete the local k3d cluster (all data in it is lost)
	k3d cluster delete $(CLUSTER_NAME)

dev: ## Build and run a service in Docker (SERVICE=carbon-service, PORT=8000), Ctrl+C stops
	docker build -t $(SERVICE):dev services/$(SERVICE)
	@echo "$(SERVICE) on http://localhost:$(PORT)/docs  (Ctrl+C to stop)"
	docker run --rm --name $(SERVICE)-dev -p $(PORT):8000 $(SERVICE):dev

deploy: ## Build a service, load it into k3d and install its Helm chart (SERVICE=carbon-service)
	docker build -t $(SERVICE):$(TAG) services/$(SERVICE)
	k3d image import $(SERVICE):$(TAG) --cluster $(CLUSTER_NAME)
	helm upgrade --install $(SERVICE) deploy/helm/$(SERVICE) \
		--kube-context $(KUBE_CONTEXT) --namespace $(NAMESPACE) --create-namespace \
		--set image.tag=$(TAG) $(HELM_ARGS) --wait --timeout 3m
	kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) get pods -o wide

undeploy: ## Remove a service's Helm release from the cluster (SERVICE=carbon-service)
	helm uninstall $(SERVICE) --kube-context $(KUBE_CONTEXT) --namespace $(NAMESPACE)

monitoring-up: ## Install or upgrade Prometheus + Grafana (needs internet once, for the chart)
	helm repo add prometheus-community https://prometheus-community.github.io/helm-charts --force-update
	kubectl --context $(KUBE_CONTEXT) create namespace $(MONITORING_NAMESPACE) --dry-run=client -o yaml | kubectl --context $(KUBE_CONTEXT) apply -f -
	@kubectl --context $(KUBE_CONTEXT) -n $(MONITORING_NAMESPACE) get secret grafana-admin >/dev/null 2>&1 || \
		kubectl --context $(KUBE_CONTEXT) -n $(MONITORING_NAMESPACE) create secret generic grafana-admin \
			--from-literal=admin-user=admin --from-literal=admin-password=$$(openssl rand -hex 12)
	helm upgrade --install monitoring prometheus-community/kube-prometheus-stack --version $(KPS_VERSION) \
		--kube-context $(KUBE_CONTEXT) --namespace $(MONITORING_NAMESPACE) \
		--values deploy/monitoring/values.yaml --wait --timeout 8m
	@echo "Grafana: http://grafana.localhost:8080  user: admin  password: make grafana-password"

monitoring-down: ## Uninstall Prometheus + Grafana (metrics volume and Secret stay)
	helm uninstall monitoring --kube-context $(KUBE_CONTEXT) --namespace $(MONITORING_NAMESPACE)

grafana-password: ## Print the Grafana admin password
	@kubectl --context $(KUBE_CONTEXT) -n $(MONITORING_NAMESPACE) get secret grafana-admin -o go-template='{{index .data "admin-password" | base64decode}}{{"\n"}}'

dashboard-up: ## Install or upgrade the energy rules and Grafana dashboard (needs make monitoring-up first)
	helm upgrade --install carbon-dashboard deploy/helm/carbon-dashboard \
		--kube-context $(KUBE_CONTEXT) --namespace $(MONITORING_NAMESPACE) --wait --timeout 3m
	@echo "Dashboard: http://grafana.localhost:8080 -> Dashboards -> Carbon-aware portal"

dashboard-down: ## Uninstall the energy rules and the dashboard
	helm uninstall carbon-dashboard --kube-context $(KUBE_CONTEXT) --namespace $(MONITORING_NAMESPACE)

postgres-up: ## Install or upgrade PostgreSQL (creates its Secrets once; needs a running cluster)
	kubectl --context $(KUBE_CONTEXT) create namespace $(NAMESPACE) --dry-run=client -o yaml | kubectl --context $(KUBE_CONTEXT) apply -f -
	@for name in admin $(POSTGRES_DBS); do \
		kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) get secret postgres-$$name >/dev/null 2>&1 || \
			kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) create secret generic postgres-$$name \
				--from-literal=password=$$(openssl rand -hex 16); \
	done
	helm upgrade --install postgres deploy/helm/postgres \
		--kube-context $(KUBE_CONTEXT) --namespace $(NAMESPACE) --wait --timeout 5m
	kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) get pods,pvc -l app.kubernetes.io/name=postgres

postgres-down: ## Uninstall PostgreSQL (the data volume and the Secrets stay)
	helm uninstall postgres --kube-context $(KUBE_CONTEXT) --namespace $(NAMESPACE)

auth-up: ## Create the auth-service Secrets once (signing key, first admin), then deploy it (needs make postgres-up)
	@kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) get secret auth-signing-key >/dev/null 2>&1 || { \
		umask 077; \
		openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out auth-signing-key.pem 2>/dev/null && \
		kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) create secret generic auth-signing-key \
			--from-file=private.pem=auth-signing-key.pem; \
		status=$$?; rm -f auth-signing-key.pem; [ $$status -eq 0 ]; \
	}
	@kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) get secret auth-admin >/dev/null 2>&1 || \
		kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) create secret generic auth-admin \
			--from-literal=email=$(AUTH_ADMIN_EMAIL) --from-literal=password=$$(openssl rand -hex 16)
	"$(MAKE)" --no-print-directory deploy SERVICE=auth-service
	@echo "First admin: $(AUTH_ADMIN_EMAIL)  password: make auth-admin-password"

auth-admin-password: ## Print the first admin's e-mail and password of auth-service
	@kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) get secret auth-admin -o go-template='{{index .data "email" | base64decode}}  {{index .data "password" | base64decode}}{{"\n"}}'
