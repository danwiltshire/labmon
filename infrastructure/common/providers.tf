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

provider "aws" {
  profile = "admin"
  region  = "us-east-1"
  alias   = "prod_us_east_1"

  default_tags {
    tags = local.default_tags
  }
}
