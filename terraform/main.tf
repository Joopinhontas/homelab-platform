resource "docker_network" "edge" {
  name = "edge"
}

resource "docker_volume" "traefik_acme" {
  name = "traefik_acme"
}

resource "docker_image" "traefik" {
  name = "traefik:v3.1"
}

resource "docker_container" "traefik" {
  name    = "traefik"
  image   = docker_image.traefik.image_id
  restart = "unless-stopped"

  networks_advanced {
    name = docker_network.edge.name
  }

  ports {
    internal = 80
    external = 80
  }

  dynamic "ports" {
    for_each = var.enable_tls ? [443] : []
    content {
      internal = 443
      external = 443
    }
  }

  ports {
    internal = 8080
    external = 8081
  }

  volumes {
    host_path      = "/var/run/docker.sock"
    container_path = "/var/run/docker.sock"
    read_only      = true
  }

  volumes {
    volume_name    = docker_volume.traefik_acme.name
    container_path = "/letsencrypt"
  }

  command = concat(
    [
      "--api.insecure=true",
      "--providers.docker=true",
      "--providers.docker.exposedbydefault=false",
      "--providers.docker.network=edge",
      "--entrypoints.web.address=:80",
    ],
    var.enable_tls ? [
      "--entrypoints.websecure.address=:443",
      "--certificatesresolvers.le.acme.email=${var.acme_email}",
      "--certificatesresolvers.le.acme.storage=/letsencrypt/acme.json",
      "--certificatesresolvers.le.acme.httpchallenge.entrypoint=web",
    ] : []
  )
}

resource "docker_image" "watchtower" {
  name = "containrrr/watchtower:latest"
}

resource "docker_container" "watchtower" {
  name    = "watchtower"
  image   = docker_image.watchtower.image_id
  restart = "unless-stopped"

  volumes {
    host_path      = "/var/run/docker.sock"
    container_path = "/var/run/docker.sock"
    read_only      = true
  }

  env = [
    "WATCHTOWER_CLEANUP=true",
    "WATCHTOWER_POLL_INTERVAL=${var.watchtower_poll_interval}",
    "WATCHTOWER_INCLUDE_RESTARTING=true",
    # watchtower's bundled docker client defaults to an old API version and
    # fails against recent dockerd unless pinned explicitly.
    "DOCKER_API_VERSION=1.44",
  ]
}
