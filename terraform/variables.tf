# The values are in terraform.tfvars, written by ./install.sh --https or by the
# dashboard. No secret here: only the names of the files that hold them.

variable "project_dir" {
  description = "Full path of this project on this computer."
  type        = string
}

variable "domain" {
  description = "Your name, for example myhome.duckdns.org. Every app gets a name in front of it."
  type        = string
}

variable "dns_provider" {
  description = "Where the name comes from, in the words of Traefik."
  type        = string

  validation {
    condition     = contains(["duckdns", "cloudflare", "gandiv5", "ovh"], var.dns_provider)
    error_message = "Pick duckdns, cloudflare, gandiv5 or ovh."
  }
}

variable "secret_names" {
  description = "Files of state/secrets/dns. Traefik reads them, Terraform never does."
  type        = list(string)
}

variable "user" {
  description = "Account that runs Traefik, as user:group."
  type        = string
  default     = "1000:1000"
}

variable "redirect_http" {
  description = "Also answer on port 80, to send http:// to https://."
  type        = bool
  default     = true
}

variable "timezone" {
  type    = string
  default = "Etc/UTC"
}

variable "traefik_image" {
  type    = string
  default = "traefik:v3.8.3"
}

variable "acme_server" {
  description = "Who makes the certificate."
  type        = string
  default     = "https://acme-v02.api.letsencrypt.org/directory"
}
