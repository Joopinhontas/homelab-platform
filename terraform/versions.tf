terraform {
  required_version = ">= 1.10"

  required_providers {
    docker = {
      source  = "kreuzwerker/docker"
      version = "~> 4.7"
    }
  }

  # What Terraform knows of what it made. No secret in it.
  backend "local" {
    path = "../state/terraform/terraform.tfstate"
  }
}

provider "docker" {}
