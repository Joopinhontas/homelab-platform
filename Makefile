.PHONY: up down plan apply destroy monitoring-up monitoring-down backup

up: apply monitoring-up

down: monitoring-down destroy

plan:
	terraform -chdir=terraform init -input=false
	terraform -chdir=terraform plan

apply:
	terraform -chdir=terraform init -input=false
	terraform -chdir=terraform apply -auto-approve

destroy:
	terraform -chdir=terraform destroy -auto-approve

monitoring-up:
	docker compose -f docker-compose.monitoring.yml up -d

monitoring-down:
	docker compose -f docker-compose.monitoring.yml down

backup:
	./scripts/backup.sh
