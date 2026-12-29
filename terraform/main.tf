# One container: Traefik. It answers on https://app.your-name and hands each
# visit to the right app. Nothing else of the stack is managed here.
#
# It cannot talk to Docker. The list of the apps is in state/traefik/apps.yml.

resource "docker_image" "traefik" {
  name         = var.traefik_image
  keep_locally = true
}

resource "docker_container" "traefik" {
  name    = "traefik"
  image   = docker_image.traefik.image_id
  restart = "unless-stopped"
  user    = var.user

  # No right that it does not need.
  read_only     = true
  security_opts = ["no-new-privileges:true"]
  capabilities {
    drop = ["ALL"]
  }

  labels {
    label = "arr-stack"
    value = "https"
  }

  # The network of the apps, made by Docker Compose.
  networks_advanced {
    name = "arr-stack_default"
  }

  ports {
    internal = 8443
    external = 443
  }

  dynamic "ports" {
    for_each = var.redirect_http ? [80] : []
    content {
      internal = 8080
      external = 80
    }
  }

  # Which name goes to which app.
  volumes {
    host_path      = "${var.project_dir}/state/traefik"
    container_path = "/etc/traefik/apps"
    read_only      = true
  }

  # The certificate, and the key that goes with it.
  volumes {
    host_path      = "${var.project_dir}/state/certificates"
    container_path = "/certificates"
  }

  # The keys of your DNS provider, one per file.
  volumes {
    host_path      = "${var.project_dir}/state/secrets/dns"
    container_path = "/run/dns"
    read_only      = true
  }

  env = concat(
    ["TZ=${var.timezone}"],
    [for name in var.secret_names : "${name}_FILE=/run/dns/${name}"],
    var.dns_provider == "ovh" ? ["OVH_ENDPOINT=ovh-eu"] : [],
  )

  command = concat(
    [
      "--global.checknewversion=false",
      "--global.sendanonymoususage=false",
      "--log.level=INFO",
      "--providers.file.directory=/etc/traefik/apps",

      # https://, with one certificate for every name in front of yours.
      "--entrypoints.websecure.address=:8443",
      "--entrypoints.websecure.http.tls.certresolver=home",
      "--entrypoints.websecure.http.tls.domains[0].main=*.${var.domain}",

      # The name is proven by a line in your DNS: nothing to open on the router.
      "--certificatesresolvers.home.acme.caserver=${var.acme_server}",
      "--certificatesresolvers.home.acme.storage=/certificates/acme.json",
      "--certificatesresolvers.home.acme.dnschallenge.provider=${var.dns_provider}",
      "--certificatesresolvers.home.acme.dnschallenge.resolvers=1.1.1.1:53,9.9.9.9:53",
    ],
    var.redirect_http ? [
      "--entrypoints.web.address=:8080",
      "--entrypoints.web.http.redirections.entrypoint.to=:443",
      "--entrypoints.web.http.redirections.entrypoint.scheme=https",
    ] : [],
  )

  log_opts = {
    max-size = "10m"
    max-file = "3"
  }
}
