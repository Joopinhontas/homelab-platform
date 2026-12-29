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
	./install.sh --monitoring

monitoring-down:
	./install.sh --no-monitoring

backup:
	./scripts/backup.sh
