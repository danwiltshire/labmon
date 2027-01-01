resource "kubernetes_namespace_v1" "this" {
  provider = kubernetes.prod_frm

  metadata {
    name = "${var.context.application}-${var.context.environment}"
  }
}

module "collector_irsa_service_account_frm" {
  source = "git::https://github.com/danwiltshire/tofu-modules.git?ref=aws/irsa_service_account/v1.0.0"

  providers = {
    aws        = aws.prod_eu_west_2
    kubernetes = kubernetes.prod_frm
  }

  context          = var.context
  namespace        = kubernetes_namespace_v1.this.metadata[0].name
  oidc_idp_name    = "oidc.k3s.frm.danielwiltshire.co.uk"
  policy_documents = [data.aws_iam_policy_document.labmon_collector.json]
}
