variable "context" {
  type = object({
    application = string
    environment = string
    component   = string
    location = object({
      kind = string
      name = string
    })
    repo_url = string
  })

  description = <<-EOT
    The standard naming context used to derive deterministic resource names.

    - application: The stable application identifier.
    - environment: The deployment environment identifier.
    - component: The stable workload or subsystem identifier.
    - location: The physical location and its kind of the workload.
    - repo_url: The full repository URL.
  EOT

  validation {
    condition     = contains(["region", "datacenter", "saas"], var.context.location.kind)
    error_message = "context.location.kind must be either \"region\" or \"datacenter\" or \"saas\"."
  }
}
