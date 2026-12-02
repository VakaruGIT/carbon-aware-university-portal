# Local settings (SEED_PASSWORD, AUTH_ADMIN_EMAIL) from .env, if it exists; git ignores it.
# Template: .env.example. A value on the command line still wins: make seed SEED_PASSWORD=...
-include .env
export SEED_PASSWORD
# Groq key of anomaly-service (decision 042); empty = template reasons only. Never echoed.
GROQ_API_KEY ?=
export GROQ_API_KEY

CLUSTER_NAME := carbon-portal
CLUSTER_CONFIG := deploy/k3d/cluster.yaml
KUBE_CONTEXT := k3d-$(CLUSTER_NAME)
SERVICE ?= carbon-service
PORT ?= 8000
NAMESPACE := carbon-portal
MONITORING_NAMESPACE := monitoring
# Our services, in deploy order (each has services/<name>/ and deploy/helm/<name>/).
SERVICES := carbon-service region-scheduler demo people-service auth-service schedule-service curriculum-service attendance-service anomaly-service teacher-ui student-ui admin-ui
# Databases of deploy/helm/postgres/values.yaml (a test checks both lists are the same).
POSTGRES_DBS := auth people schedule curriculum attendance anomaly
# Where CI pushes the images (decision 009); CD pulls them from here (decision 044).
REGISTRY := ghcr.io/dumitrulunic
# Pinned chart version: same stack for everyone (deploy/monitoring/README.md).
KPS_VERSION := 92.14.0
# Pinned grafana/tempo chart: the traces of the services (decision 049).
TEMPO_VERSION := 1.24.4
# New tag on every deploy, so Kubernetes always rolls out the freshly built image.
TAG := dev-$(shell date +%Y%m%d%H%M%S)
# Extra helm options, e.g. HELM_ARGS="-f deploy/helm/region-scheduler/values-demo.yaml"
HELM_ARGS ?=
# make up DEMO=1: minimum stay between moves 60 s instead of 10 min (presentation).
DEMO ?=
# make up FORCE=1: reinstall and rebuild everything, also what is already installed.
FORCE ?=
# First admin of auth-service; the password is random and lives only in the Secret auth-admin
# (make seed SEED_PASSWORD=... replaces it, decision 030).
AUTH_ADMIN_EMAIL ?= admin@example.com
# make seed SEED_PASSWORD=adminadmin: one chosen password (10+ characters) for every seed login.
SEED_PASSWORD ?=
M := "$(MAKE)" --no-print-directory
# make phone: the port the phone uses (decision 040).
PHONE_PORT := 9443
PHONE_IP ?=
# make certs (decision 054): the UI hosts of deploy/helm/gateway/values.yaml (a test checks both
# lists are the same) and the Secret of that chart.
CERT_HOSTS := teacher.localhost student.localhost admin.localhost
CERT_SECRET := portal-tls
comma := ,
# Upgrade release $(1) with its last values plus --set $(2) (used by make phone / phone-off / seed).
helm_hosts = helm upgrade $(1) deploy/helm/$(1) --kube-context $(KUBE_CONTEXT) -n $(NAMESPACE) \
	--reuse-values --set "$(2)" --wait --timeout 2m >/dev/null
# Shell test: is Helm release $(1) installed in namespace $(2)? Used by `make up` to skip it.
installed = helm status $(1) --kube-context $(KUBE_CONTEXT) -n $(2) >/dev/null 2>&1

# Shell test: does the portal certificate exist? (decision 054)
has_cert = kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) get secret $(CERT_SECRET) >/dev/null 2>&1

.PHONY: help up down status deploy dev seed passwords \
	cluster-up cluster-rename postgres-up monitoring-up dashboard-up gateway-up auth-secrets auth-up \
	certs certs-check certs-hint certs-create \
	attendance-secrets anomaly-secrets history-off phone phone-off release release-all demo demo-off

# ---------------------------------------------------------------------------------------
# Commands you use. `make help` lists only these (the lines with "## ").
# ---------------------------------------------------------------------------------------

help: ## Show the commands
	@grep -hE '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

up: ## Start everything that is not running yet (cluster, Postgres, monitoring, services). DEMO=1, FORCE=1
	@$(M) cluster-up
	@# Parts already installed are skipped (fast); FORCE=1 reinstalls them.
	@if [ -n "$(FORCE)" ] || ! $(call installed,postgres,$(NAMESPACE)); then \
		$(M) postgres-up; else echo "postgres: installed, skipped"; fi
	@# monitoring before the services, so their ServiceMonitors are created
	@if [ -n "$(FORCE)" ] || ! $(call installed,monitoring,$(MONITORING_NAMESPACE)); then \
		$(M) monitoring-up; else echo "monitoring: installed, skipped"; fi
	@if [ -n "$(FORCE)" ] || ! $(call installed,carbon-dashboard,$(MONITORING_NAMESPACE)); then \
		$(M) dashboard-up; else echo "carbon-dashboard: installed, skipped"; fi
	@# optional trusted certificate: creates it or prints a hint, never stops (decision 054)
	@$(M) certs-check || echo "certs: failed (see above), continuing; try again with: make certs"
	@# gateway before the services: the outside routes and HTTPS (decision 025)
	@if [ -n "$(FORCE)" ] || ! $(call installed,gateway,$(NAMESPACE)); then \
		$(M) gateway-up; else echo "gateway: installed, skipped (after a change: make gateway-up)"; fi
	@$(M) auth-secrets
	@$(M) attendance-secrets
	@$(M) anomaly-secrets
	@for s in $(SERVICES); do \
		args=""; \
		if [ "$$s" = region-scheduler ] && [ -n "$(DEMO)" ]; then \
			args="-f deploy/helm/region-scheduler/values-demo.yaml"; \
		elif [ -z "$(FORCE)" ] && $(call installed,$$s,$(NAMESPACE)); then \
			echo "$$s: installed, skipped (after a code change: make deploy SERVICE=$$s)"; continue; \
		fi; \
		$(M) deploy SERVICE=$$s HELM_ARGS="$$args" || exit 1; \
	done
	@$(M) status
	@echo "Ready. Showcase: http://demo.localhost:8080  Teacher UI: https://teacher.localhost:8443  Student UI: https://student.localhost:8443  Admin UI: https://admin.localhost:8443  Grafana: http://grafana.localhost:8080  Logins: make passwords"

down: ## Delete the cluster (all data in it is lost)
	k3d cluster delete $(CLUSTER_NAME)

status: ## Show the nodes with their region and where every pod runs
	@kubectl --context $(KUBE_CONTEXT) get nodes -L role -L region
	@echo
	@kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) get pods -o wide

deploy: ## Rebuild one service and roll it out after a code change (SERVICE=auth-service)
	docker build -t $(SERVICE):$(TAG) services/$(SERVICE)
	k3d image import $(SERVICE):$(TAG) --cluster $(CLUSTER_NAME)
	helm upgrade --install $(SERVICE) deploy/helm/$(SERVICE) \
		--kube-context $(KUBE_CONTEXT) --namespace $(NAMESPACE) --create-namespace \
		--set image.tag=$(TAG) $(HELM_ARGS) --wait --timeout 3m

# CD (decision 044): the image CI built and pushed for commit SHA, never a new build. The caller
# (cd.yml) is logged in to GHCR. --reset-then-reuse-values keeps choices such as DEMO=1 (needs
# Helm 3.14+); --atomic puts the old release back when the rollout fails.
release: ## Roll out the image CI built for one commit (SERVICE=auth-service SHA=<commit sha>); used by CD
	@if [ -z "$(SHA)" ]; then echo "SHA=<full commit sha> is required"; exit 1; fi
	docker pull $(REGISTRY)/$(SERVICE):$(SHA)
	k3d image import $(REGISTRY)/$(SERVICE):$(SHA) --cluster $(CLUSTER_NAME)
	helm upgrade --install $(SERVICE) deploy/helm/$(SERVICE) \
		--kube-context $(KUBE_CONTEXT) --namespace $(NAMESPACE) --create-namespace \
		--reset-then-reuse-values \
		--set image.repository=$(REGISTRY)/$(SERVICE) --set image.tag=$(SHA) \
		--atomic --wait --timeout 5m

# Everything CD rolls out for one commit: every service, then the charts without an image.
release-all:
	@if [ -z "$(SHA)" ]; then echo "SHA=<full commit sha> is required"; exit 1; fi
	@for s in $(SERVICES); do $(M) release SERVICE=$$s SHA=$(SHA) || exit 1; done
	@$(M) gateway-up
	@$(M) dashboard-up
	@$(M) status

# Demo mode (services/demo/README.md): before and after the presentation. The seed password goes
# to the script in the environment, never on a command line.
demo: ## Before the talk: faster moves, AI scan, the logins to use, the demo tabs opened
	@$(call helm_hosts,region-scheduler,env.LOOP_SECONDS=5$(comma)env.MIN_STAY_SECONDS=10$(comma)env.MAX_MOVES_PER_ROUND=4) && \
		echo "region-scheduler: decides every 5 s, a service may move again after 10 s, 4 moves per wave"
	@DEMO_PASSWORD="$$(kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) get secret seed-users \
		-o go-template='{{index .data "password" | base64decode}}' 2>/dev/null)" \
		GRAFANA_PASSWORD="$$(kubectl --context $(KUBE_CONTEXT) -n $(MONITORING_NAMESPACE) get secret \
		grafana-admin -o go-template='{{index .data "admin-password" | base64decode}}' 2>/dev/null)" \
		uv run --no-project --python 3.12 python deploy/demo/demo.py on

demo-off: ## After the talk: live data again, no demo holiday, the normal 10 min and waves of 2
	@DEMO_PASSWORD="$$(kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) get secret seed-users \
		-o go-template='{{index .data "password" | base64decode}}' 2>/dev/null)" \
		uv run --no-project --python 3.12 python deploy/demo/demo.py off
	@$(call helm_hosts,region-scheduler,env.LOOP_SECONDS=60$(comma)env.MIN_STAY_SECONDS=600$(comma)env.MAX_MOVES_PER_ROUND=2) && \
		echo "region-scheduler: back to every 60 s, 10 min and 2 moves per wave"

dev: ## Run one service in plain Docker, no Kubernetes (SERVICE=carbon-service PORT=8000), Ctrl+C stops
	docker build -t $(SERVICE):dev services/$(SERVICE)
	@echo "$(SERVICE) on http://localhost:$(PORT)/docs  (Ctrl+C to stop)"
	docker run --rm --name $(SERVICE)-dev -p $(PORT):8000 $(SERVICE):dev

seed: ## Add many test users of every role with logins (about a minute). SEED_PASSWORD=<10+ chars>
	@# One password for every seed login (decisions 027, 028); it lives only in the Secret seed-users.
	@if [ -n "$(SEED_PASSWORD)" ]; then \
		[ $${#SEED_PASSWORD} -ge 10 ] || { echo "SEED_PASSWORD needs at least 10 characters (auth-service rule)"; exit 1; }; \
		kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) create secret generic seed-users \
			--from-literal=password="$$SEED_PASSWORD" --dry-run=client -o yaml | \
			kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) apply -f - >/dev/null; \
		echo "Seed password set; existing seed logins get it too (decision 028)."; \
	elif ! kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) get secret seed-users >/dev/null 2>&1; then \
		kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) create secret generic seed-users \
			--from-literal=password=$$(openssl rand -hex 12) >/dev/null; \
	fi
	@# Decision 042: attendance-service takes past sessions only while the seed runs.
	@$(call helm_hosts,attendance-service,historyImport=true) || \
		echo "attendance-service not installed: the seed adds no attendance history"
	@echo "Seeding through the service APIs, one login after the other (about a minute) ..."
	@# --reset-values: without it Helm would keep resetPasswords=true from the last run.
	@helm upgrade --install seed deploy/helm/seed \
		--kube-context $(KUBE_CONTEXT) --namespace $(NAMESPACE) --wait --timeout 20m \
		--reset-values --set resetPasswords=$(if $(SEED_PASSWORD),true,false) >/dev/null; \
		status=$$?; \
		kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) logs job/seed --tail=15; \
		$(call helm_hosts,attendance-service,historyImport=false) || \
			echo "WARNING: POST /history of attendance-service is still open: run make history-off"; \
		if [ -n "$(SEED_PASSWORD)" ]; then \
			kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) patch secret auth-admin \
				-p "{\"stringData\":{\"password\":\"$$SEED_PASSWORD\"}}" >/dev/null && \
			echo "First admin uses the seed password too (Secret auth-admin updated, decision 030)."; \
		fi; \
		[ $$status -eq 0 ] || { echo "make seed failed: see the lines above; run it again to fill the gaps"; exit 1; }

passwords: ## Print the logins: Grafana admin, the portal's first admin and the seed users
	@printf "Grafana  http://grafana.localhost:8080  admin  "
	@kubectl --context $(KUBE_CONTEXT) -n $(MONITORING_NAMESPACE) get secret grafana-admin -o go-template='{{index .data "admin-password" | base64decode}}{{"\n"}}'
	@printf "Portal   auth-service                   "
	@kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) get secret auth-admin -o go-template='{{index .data "email" | base64decode}}  {{index .data "password" | base64decode}}{{"\n"}}'
	@printf "Seed     firstname.lastname@example.com, admin.1@example.com  "
	@kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) get secret seed-users -o go-template='{{index .data "password" | base64decode}}{{"\n"}}' 2>/dev/null || echo "(run make seed first)"

certs: ## Trusted HTTPS certificate with mkcert: no browser warning (FORCE=1 replaces it)
	@command -v mkcert >/dev/null 2>&1 || { $(M) certs-hint; exit 1; }
	mkcert -install
	@if [ -n "$(FORCE)" ] || ! $(has_cert); then \
		$(M) certs-create; else echo "certs: Secret $(CERT_SECRET) exists (replace it: make certs FORCE=1)"; fi
	@$(M) gateway-up

phone: ## Open the portal to a phone on this Wi-Fi until Ctrl+C (PHONE_IP=<address> if the guess is wrong)
	@# Decision 040, docs/testing-check-in.md. The address: PHONE_IP, else macOS, Linux, Windows.
	@ip="$(PHONE_IP)"; \
	[ -n "$$ip" ] || ip=$$(ipconfig getifaddr en0 2>/dev/null); \
	[ -n "$$ip" ] || ip=$$(ip -4 route get 1.1.1.1 2>/dev/null | awk '{for (i = 1; i < NF; i++) if ($$i == "src") print $$(i + 1)}'); \
	[ -n "$$ip" ] || ip=$$(ipconfig 2>/dev/null | grep -i "IPv4" | head -n 1 | awk -F': ' '{print $$2}' | tr -d '\r '); \
	[ -n "$$ip" ] || { echo "No Wi-Fi address found: make phone PHONE_IP=<this computer's address>"; exit 1; }; \
	dns=$$(echo "$$ip" | tr . -).sslip.io; \
	echo "Adding teacher.$$dns and student.$$dns to the gateway and the UIs ..."; \
	$(call helm_hosts,gateway,extraHosts={teacher.$$dns$(comma)student.$$dns}) && \
	$(call helm_hosts,teacher-ui,ingress.extraHosts={teacher.$$dns}) && \
	$(call helm_hosts,student-ui,ingress.extraHosts={student.$$dns}) || exit 1; \
	echo ""; \
	echo "  Teacher (this computer): https://teacher.$$dns:$(PHONE_PORT)"; \
	echo "  Student (phone):         https://student.$$dns:$(PHONE_PORT)"; \
	echo "  Accept the certificate warning once per host. Ctrl+C closes the portal to the Wi-Fi again."; \
	echo ""; \
	kubectl --context $(KUBE_CONTEXT) -n kube-system port-forward --address 0.0.0.0 svc/traefik $(PHONE_PORT):443

phone-off: ## Remove the phone host names that make phone added
	@$(call helm_hosts,gateway,extraHosts={}) && \
	$(call helm_hosts,teacher-ui,ingress.extraHosts={}) && \
	$(call helm_hosts,student-ui,ingress.extraHosts={}) && echo "Phone host names removed."

# ---------------------------------------------------------------------------------------
# Steps of `make up`. Each one is safe to run again and can be run alone, e.g. after
# changing deploy/monitoring/values.yaml: make monitoring-up. To remove one part:
# helm uninstall <release> -n <namespace>.
# ---------------------------------------------------------------------------------------

cluster-up:
	@# Without this check a stopped Docker looks like "no cluster" and k3d tries to create one.
	@docker info >/dev/null 2>&1 || { echo "Docker is not running: start Docker Desktop first."; exit 1; }
	@if k3d cluster get $(CLUSTER_NAME) >/dev/null 2>&1; then \
		echo "Cluster $(CLUSTER_NAME) already exists; starting it if it was stopped."; \
		k3d cluster start $(CLUSTER_NAME) --wait >/dev/null && \
		kubectl config use-context $(KUBE_CONTEXT); \
	else \
		k3d cluster create --config $(CLUSTER_CONFIG) --wait && $(M) cluster-rename; \
	fi

# Readable container names in Docker (platform, west, central, south).
cluster-rename:
	@docker rename k3d-$(CLUSTER_NAME)-server-0 platform
	@docker rename k3d-$(CLUSTER_NAME)-agent-0 west
	@docker rename k3d-$(CLUSTER_NAME)-agent-1 central
	@docker rename k3d-$(CLUSTER_NAME)-agent-2 south
	@echo "Docker containers renamed: platform, west, central, south"

# PostgreSQL; creates its Secrets once.
postgres-up:
	kubectl --context $(KUBE_CONTEXT) create namespace $(NAMESPACE) --dry-run=client -o yaml | kubectl --context $(KUBE_CONTEXT) apply -f -
	@for name in admin $(POSTGRES_DBS); do \
		kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) get secret postgres-$$name >/dev/null 2>&1 || \
			kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) create secret generic postgres-$$name \
				--from-literal=password=$$(openssl rand -hex 16); \
	done
	helm upgrade --install postgres deploy/helm/postgres \
		--kube-context $(KUBE_CONTEXT) --namespace $(NAMESPACE) --wait --timeout 5m

# Prometheus + Grafana + Tempo (needs internet once, for the charts); creates Grafana's password once.
monitoring-up:
	helm repo add prometheus-community https://prometheus-community.github.io/helm-charts --force-update
	kubectl --context $(KUBE_CONTEXT) create namespace $(MONITORING_NAMESPACE) --dry-run=client -o yaml | kubectl --context $(KUBE_CONTEXT) apply -f -
	@kubectl --context $(KUBE_CONTEXT) -n $(MONITORING_NAMESPACE) get secret grafana-admin >/dev/null 2>&1 || \
		kubectl --context $(KUBE_CONTEXT) -n $(MONITORING_NAMESPACE) create secret generic grafana-admin \
			--from-literal=admin-user=admin --from-literal=admin-password=$$(openssl rand -hex 12)
	helm upgrade --install monitoring prometheus-community/kube-prometheus-stack --version $(KPS_VERSION) \
		--kube-context $(KUBE_CONTEXT) --namespace $(MONITORING_NAMESPACE) \
		--values deploy/monitoring/values.yaml --wait --timeout 8m
	helm repo add grafana https://grafana.github.io/helm-charts --force-update
	helm upgrade --install tempo grafana/tempo --version $(TEMPO_VERSION) \
		--kube-context $(KUBE_CONTEXT) --namespace $(MONITORING_NAMESPACE) \
		--values deploy/monitoring/tempo-values.yaml --wait --timeout 5m

# Energy recording rules and the Grafana dashboard (needs monitoring-up).
dashboard-up:
	helm upgrade --install carbon-dashboard deploy/helm/carbon-dashboard \
		--kube-context $(KUBE_CONTEXT) --namespace $(MONITORING_NAMESPACE) --wait --timeout 3m

# Gateway: /api routes and HTTPS on the k3s Traefik (decision 025); no image, no pods.
gateway-up:
	helm upgrade --install gateway deploy/helm/gateway \
		--kube-context $(KUBE_CONTEXT) --namespace $(NAMESPACE) --create-namespace --wait --timeout 2m

# Certificate step of `make up` (decision 054). No `mkcert -install` here: it changes the computer's
# trust store and can ask for a password, so only `make certs` runs it.
certs-check:
	@if $(has_cert); then \
		echo "certs: installed, skipped"; \
	elif ! command -v mkcert >/dev/null 2>&1; then \
		$(M) certs-hint; \
	elif [ ! -f "$$(mkcert -CAROOT)/rootCA.pem" ]; then \
		echo "certs: mkcert has no local CA yet. Optional, to remove the browser warning: make certs"; \
	else \
		$(M) certs-create && $(M) gateway-up; \
	fi

certs-hint:
	@echo "certs: mkcert not found, using the self-signed certificate (the browser will warn)."
	@echo "       Optional, to remove the warning: install mkcert, then run: make certs"
	@echo "         Windows: winget install FiloSottile.mkcert  (then open a new terminal)"
	@echo "         macOS:   brew install mkcert"
	@echo "         Linux:   sudo apt install mkcert libnss3-tools"

# The key is on disk only until the Secret exists; the trap removes it on failure and Ctrl+C too.
certs-create:
	@umask 077; \
	trap 'rm -f portal-tls.pem portal-tls-key.pem' EXIT; trap 'exit 1' INT TERM; \
	mkcert -cert-file portal-tls.pem -key-file portal-tls-key.pem $(CERT_HOSTS) && \
	kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) create secret tls $(CERT_SECRET) \
		--cert=portal-tls.pem --key=portal-tls-key.pem --dry-run=client -o yaml | \
		kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) apply -f -

# auth-service Secrets, created once: RSA signing key and the first admin (decision 019).
auth-secrets:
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

# attendance-service Secret, created once: HMAC key of the rotating QR codes (decision 038).
attendance-secrets:
	@kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) get secret attendance-qr-key >/dev/null 2>&1 || \
		kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) create secret generic attendance-qr-key \
			--from-literal=key=$$(openssl rand -hex 32)

# Decision 042: close POST /history by hand, e.g. after Ctrl+C during make seed.
history-off:
	@$(call helm_hosts,attendance-service,historyImport=false) && echo "POST /history closed."

# anomaly-service Secret: the Groq API key from GROQ_API_KEY in .env (decision 042). Applied on
# every run; when it changed, a running anomaly-service is restarted to read it. Without a key
# nothing is created (an old Secret stays: delete it with kubectl to turn the LLM off).
# Quotes around the value in .env are removed: make reads .env literally, Groq would refuse them.
# The key goes through a private temporary file (as auth-secrets does), never on a command line
# or into the output.
anomaly-secrets:
	@key="$$GROQ_API_KEY"; key="$${key#\"}"; key="$${key%\"}"; key="$${key#\'}"; key="$${key%\'}"; \
	if [ -n "$$key" ]; then \
		umask 077; printf '%s' "$$key" > groq-api-key.txt; \
		out=$$(kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) create secret generic groq-api \
			--from-file=api-key=groq-api-key.txt --dry-run=client -o yaml | \
			kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) apply -f -); \
		status=$$?; rm -f groq-api-key.txt; [ $$status -eq 0 ] || exit 1; \
		case "$$out" in *unchanged*) echo "groq-api: Secret unchanged";; *) \
			echo "groq-api: Secret set from GROQ_API_KEY"; \
			kubectl --context $(KUBE_CONTEXT) -n $(NAMESPACE) rollout restart deployment/anomaly-service \
				>/dev/null 2>&1 && echo "anomaly-service restarted to read the new key" || true;; esac; \
	else echo "groq-api: no GROQ_API_KEY in .env, anomaly-service uses template reasons"; fi

# auth-service alone (Secrets + deploy), as decision 019 describes it.
auth-up: auth-secrets
	@$(M) deploy SERVICE=auth-service
