module "cloudfront_web_app" {
  #checkov:skip=CKV_TF_1:Internal module
  source = "git::https://github.com/danwiltshire/tofu-modules.git?ref=aws/cloudfront_web_app/v1.0.0"

  providers = {
    aws = aws.prod_eu_west_2
  }

  context            = var.context
  domain_name        = "labmon.danielwiltshire.co.uk"
  spa_router_support = true
}
