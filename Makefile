CLUSTER_NAME := carbon-portal
CLUSTER_CONFIG := deploy/k3d/cluster.yaml
KUBE_CONTEXT := k3d-$(CLUSTER_NAME)
SERVICE ?= carbon-service
PORT ?= 8000

.PHONY: help cluster-up cluster-status cluster-down dev

help: ## Show available commands
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-16s %s\n", $$1, $$2}'

cluster-up: ## Create the local k3d cluster (skips if it exists)
	@if k3d cluster get $(CLUSTER_NAME) >/dev/null 2>&1; then \
		echo "Cluster $(CLUSTER_NAME) already exists."; \
		kubectl config use-context $(KUBE_CONTEXT); \
	else \
		k3d cluster create --config $(CLUSTER_CONFIG) --wait; \
	fi

cluster-status: ## Show nodes with their role and region labels
	kubectl --context $(KUBE_CONTEXT) get nodes -L role -L region

cluster-down: ## Delete the local k3d cluster (all data in it is lost)
	k3d cluster delete $(CLUSTER_NAME)

dev: ## Build and run a service in Docker (SERVICE=carbon-service, PORT=8000), Ctrl+C stops
	docker build -t $(SERVICE):dev services/$(SERVICE)
	@echo "$(SERVICE) on http://localhost:$(PORT)/docs  (Ctrl+C to stop)"
	docker run --rm --name $(SERVICE)-dev -p $(PORT):8000 $(SERVICE):dev
