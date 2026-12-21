variable "aws_region" {
  description = "AWS Region to create the instance in. It must be a Region that supports Amazon Connect."
  type        = string
  default     = "us-east-1"
}

variable "instance_alias" {
  description = "Name of the instance, used in its access URL. Must be unique across all of Amazon Connect, not only your account."
  type        = string

  validation {
    condition = (
      length(var.instance_alias) <= 45 &&
      can(regex("^[0-9A-Za-z]([0-9A-Za-z-]*[0-9A-Za-z])?$", var.instance_alias)) &&
      !startswith(var.instance_alias, "d-")
    )
    error_message = "Use 1 to 45 letters, digits, or hyphens. The alias must start and end with a letter or digit and must not start with \"d-\"."
  }
}

variable "identity_management_type" {
  description = "How users sign in: CONNECT_MANAGED (users stored in Amazon Connect) or SAML. This cannot be changed after the instance is created."
  type        = string
  default     = "CONNECT_MANAGED"

  validation {
    condition     = contains(["CONNECT_MANAGED", "SAML"], var.identity_management_type)
    error_message = "Use CONNECT_MANAGED or SAML."
  }
}

variable "inbound_calls_enabled" {
  description = "Whether the instance accepts incoming calls."
  type        = bool
  default     = true
}

variable "outbound_calls_enabled" {
  description = "Whether the instance can make outgoing calls."
  type        = bool
  default     = true
}

variable "contact_flow_logs_enabled" {
  description = "Whether flow logs are enabled for the instance. Logs go to Amazon CloudWatch."
  type        = bool
  default     = true
}

variable "contact_lens_enabled" {
  description = "Whether Contact Lens conversational analytics is available on the instance."
  type        = bool
  default     = true
}

variable "tags" {
  description = "Tags applied to every resource."
  type        = map(string)
  default = {
    Project   = "connect-in-a-box"
    ManagedBy = "terraform"
  }
}
