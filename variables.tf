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

variable "security_profiles" {
  description = "Security profiles to create, keyed by profile name. base_profile copies the permissions of a profile that already exists in the instance, permissions adds to them, and excluded_permissions removes from them."
  type = map(object({
    description          = optional(string)
    base_profile         = optional(string)
    permissions          = optional(set(string), [])
    excluded_permissions = optional(set(string), [])
  }))
  default = {
    "Team Admin" = {
      description  = "Full administration of the instance"
      base_profile = "Admin"
    }
    "Team Supervisor" = {
      description  = "Manages agents, queues, and reporting"
      base_profile = "CallCenterManager"
      # Lets supervisors see step-by-step guides, such as the Crunch Co. screen.
      permissions = ["CustomViews.Access"]
      # Left to admins: actions that are hard to undo, and managing users and
      # profiles, which would let a supervisor make themselves an admin.
      # Permissions that the base profile doesn't have are ignored.
      excluded_permissions = [
        "ContactFlowModules.Delete",
        "ContactFlows.Delete",
        "DeleteCallRecordings",
        "PhoneNumbers.Release",
        "SecurityProfiles.Create",
        "SecurityProfiles.Delete",
        "SecurityProfiles.Edit",
        "Users.Create",
        "Users.Delete",
        "Users.Edit",
        "Users.EditPermission",
      ]
    }
    "Team Agent" = {
      description  = "Handles contacts in the Contact Control Panel"
      base_profile = "Agent"
      # Lets agents see step-by-step guides, such as the Crunch Co. screen.
      permissions = ["CustomViews.Access"]
      # A stolen agent password should not be able to place calls. Check on a
      # live call that agents can still take queued callbacks without this.
      excluded_permissions = ["OutboundCallAccess"]
    }
  }

  validation {
    condition = length(setintersection(
      [for name in keys(var.security_profiles) : lower(name)],
      ["admin", "agent", "callcentermanager", "qualityanalyst"]
    )) == 0
    error_message = "Admin, Agent, CallCenterManager, and QualityAnalyst are built in. Use a different profile name."
  }

  validation {
    condition     = alltrue([for profile in var.security_profiles : profile.base_profile != null || length(profile.permissions) > 0])
    error_message = "Each security profile needs a base_profile, permissions, or both."
  }
}

variable "users" {
  description = "Users to create, keyed by sign-in name. security_profiles takes names from var.security_profiles or profiles that already exist in the instance."
  type = map(object({
    first_name                 = string
    last_name                  = string
    email                      = optional(string)
    security_profiles          = set(string)
    routing_profile            = optional(string, "Basic Routing Profile")
    desk_phone_number          = optional(string)
    auto_accept                = optional(bool, false)
    after_contact_work_seconds = optional(number, 0)
  }))
  default = {}

  validation {
    condition     = alltrue([for name in keys(var.users) : can(regex("^[a-zA-Z0-9_.@-]{1,64}$", name))])
    error_message = "User names can contain only letters, digits, and the characters _ - . @"
  }

  validation {
    condition     = alltrue([for user in var.users : length(user.security_profiles) >= 1 && length(user.security_profiles) <= 10])
    error_message = "Each user needs between 1 and 10 security profiles."
  }

  validation {
    condition     = alltrue([for user in var.users : user.desk_phone_number == null || can(regex("^\\+[1-9][0-9]{1,14}$", user.desk_phone_number))])
    error_message = "desk_phone_number must be in E.164 format, such as +12025550123."
  }
}

variable "user_passwords" {
  description = "Initial passwords, keyed by sign-in name. Required for each new user with CONNECT_MANAGED. Terraform stores these in its state file."
  type        = map(string)
  default     = {}
  sensitive   = true

  validation {
    condition = alltrue([
      for password in values(var.user_passwords) :
      can(regex("^\\S{8,64}$", password)) &&
      can(regex("[a-z]", password)) &&
      can(regex("[A-Z]", password)) &&
      can(regex("[0-9]", password))
    ])
    error_message = "Each password needs 8 to 64 characters without spaces, including a lowercase letter, an uppercase letter, and a digit."
  }
}
