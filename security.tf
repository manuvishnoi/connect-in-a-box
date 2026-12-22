locals {
  # Profiles used by users or as a base that are not defined in
  # var.security_profiles must already exist in the instance, such as the
  # built-in Agent and Admin.
  existing_security_profiles = setunion(
    setsubtract(
      toset(flatten([for user in var.users : user.security_profiles])),
      keys(var.security_profiles)
    ),
    toset([for profile in var.security_profiles : profile.base_profile if profile.base_profile != null])
  )

  security_profile_ids = merge(
    { for name, profile in aws_connect_security_profile.this : name => profile.security_profile_id },
    { for name, profile in data.aws_connect_security_profile.existing : name => profile.security_profile_id }
  )

  routing_profile_ids = merge(
    { (aws_connect_routing_profile.routing.name) = aws_connect_routing_profile.routing.routing_profile_id },
    { for name, profile in data.aws_connect_routing_profile.existing : name => profile.routing_profile_id }
  )
}

resource "aws_connect_security_profile" "this" {
  for_each = var.security_profiles

  instance_id = aws_connect_instance.this.id
  name        = each.key
  description = each.value.description
  permissions = setsubtract(
    setunion(
      each.value.permissions,
      each.value.base_profile == null ? [] : data.aws_connect_security_profile.existing[each.value.base_profile].permissions
    ),
    each.value.excluded_permissions
  )
}

data "aws_connect_security_profile" "existing" {
  for_each = local.existing_security_profiles

  instance_id = aws_connect_instance.this.id
  name        = each.value
}

data "aws_connect_routing_profile" "existing" {
  # Leaves out the profile that Terraform creates in routing.tf.
  for_each = setsubtract(
    toset([for user in var.users : user.routing_profile]),
    [aws_connect_routing_profile.routing.name]
  )

  instance_id = aws_connect_instance.this.id
  name        = each.value
}

resource "aws_connect_user" "this" {
  for_each = var.users

  instance_id          = aws_connect_instance.this.id
  name                 = each.key
  password             = var.identity_management_type == "CONNECT_MANAGED" ? lookup(var.user_passwords, each.key, null) : null
  routing_profile_id   = local.routing_profile_ids[each.value.routing_profile]
  security_profile_ids = [for name in each.value.security_profiles : local.security_profile_ids[name]]

  identity_info {
    first_name = each.value.first_name
    last_name  = each.value.last_name
    email      = each.value.email
  }

  phone_config {
    phone_type                    = each.value.desk_phone_number == null ? "SOFT_PHONE" : "DESK_PHONE"
    desk_phone_number             = each.value.desk_phone_number
    auto_accept                   = each.value.auto_accept
    after_contact_work_time_limit = each.value.after_contact_work_seconds
  }

  lifecycle {
    # The password only sets the first sign-in. Later resets happen in Connect.
    ignore_changes = [password]

    precondition {
      condition     = var.identity_management_type != "SAML" || each.value.email == null
      error_message = "User \"${each.key}\": email cannot be set when identity_management_type is SAML."
    }

    precondition {
      condition     = var.identity_management_type != "CONNECT_MANAGED" || length(each.key) <= 20
      error_message = "User \"${each.key}\": user names can have at most 20 characters unless you use SAML."
    }
  }
}
