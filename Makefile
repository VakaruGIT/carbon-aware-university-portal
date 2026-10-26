CLUSTER_NAME := carbon-portal
CLUSTER_CONFIG := deploy/k3d/cluster.yaml
KUBE_CONTEXT := k3d-$(CLUSTER_NAME)
SERVICE ?= carbon-service
PORT ?= 8000
NAMESPACE := carbon-portal
# New tag on every deploy, so Kubernetes always rolls out the freshly built image.
TAG := dev-$(shell date +%Y%m%d%H%M%S)
# Extra helm options, e.g. HELM_ARGS="-f deploy/helm/region-scheduler/values-demo.yaml"
HELM_ARGS ?=

.PHONY: help cluster-up cluster-rename cluster-status cluster-down dev deploy undeploy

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
