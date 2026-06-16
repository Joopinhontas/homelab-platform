variable "domain" {
  description = "Base domain used for Traefik routing labels (e.g. lab.example.com). Use a dummy value if you don't have a real domain yet."
  type        = string
  default     = "lab.local"
}

variable "acme_email" {
  description = "Email used for Let's Encrypt certificate registration."
  type        = string
  default     = "admin@lab.local"
}

variable "enable_tls" {
  description = "Set to false to run Traefik in plain HTTP for local testing (no real domain / port 80-443 access needed)."
  type        = bool
  default     = false
}

variable "watchtower_poll_interval" {
  description = "Seconds between watchtower update checks."
  type        = number
  default     = 3600
}
