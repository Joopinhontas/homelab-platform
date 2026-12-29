.PHONY: up down plan apply destroy monitoring-up monitoring-down backup

up: apply monitoring-up

down: monitoring-down destroy

# Written by ./install.sh --https --token, with your name in it.
terraform/terraform.tfvars:
	@echo "Run ./install.sh --https --token first: it asks for your name." && exit 1

plan: terraform/terraform.tfvars
	scripts/terraform.sh init -input=false
	scripts/terraform.sh plan

apply: terraform/terraform.tfvars
	scripts/terraform.sh init -input=false
	scripts/terraform.sh apply -auto-approve
	./install.sh --https --check

destroy:
	./install.sh --no-https

monitoring-up:
	./install.sh --monitoring

monitoring-down:
	./install.sh --no-monitoring

backup:
	./scripts/backup.sh
