locals {
  default_tags = {
    app  = var.context.application
    env  = var.context.environment
    repo = var.context.repo_url
  }
}

terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.75.0"
    }
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "3.6.0"
    }
  }
}

provider "aws" {
  profile = "admin"
  region  = "eu-west-2"
  alias   = "prod_eu_west_2"

  default_tags {
    tags = local.default_tags
  }
}

ephemeral "aws_secretsmanager_secret_version" "kubernetes_provisioner" {
  provider = aws.prod_eu_west_2

  secret_id = "/automation-credentials/kubernetes/frm/k3s/tofu-provisioner"
}

locals {
  kubernetes_provisioner = jsondecode(
    ephemeral.aws_secretsmanager_secret_version.kubernetes_provisioner.secret_string
  )
}

provider "kubernetes" {
  alias                  = "prod_frm"
  host                   = local.kubernetes_provisioner.host
  token                  = local.kubernetes_provisioner.token
  cluster_ca_certificate = local.kubernetes_provisioner.cluster_ca_certificate
}
