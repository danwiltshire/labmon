terraform {
  backend "s3" {
    bucket       = "dwlab-infra-prod-opentofu-state-storage"
    key          = "${var.context.application}/${var.context.environment}/${var.context.location.kind}/${var.context.location.name}/${var.context.component}/terraform.tfstate"
    region       = "eu-west-2"
    profile      = "admin"
    use_lockfile = true
  }
}
