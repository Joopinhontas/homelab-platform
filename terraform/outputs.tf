output "edge_network" {
  value = docker_network.edge.name
}

output "traefik_dashboard" {
  value = "http://localhost:8081"
}
