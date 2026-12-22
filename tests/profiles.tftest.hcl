# What the default security profiles leave out, whether or not the built-in
# profile they copy has it. Runs against a mocked AWS, so it changes nothing.

mock_provider "aws" {
  source = "./tests/mocks"
}

override_data {
  target = data.aws_connect_security_profile.existing["Agent"]
  values = { permissions = ["BasicAgentAccess", "OutboundCallAccess"] }
}

# Has some of the excluded permissions, but not all of them.
override_data {
  target = data.aws_connect_security_profile.existing["CallCenterManager"]
  values = { permissions = ["Queues.Edit", "Users.Create", "Users.EditPermission", "Users.View"] }
}

run "default_profiles" {
  command = apply

  variables {
    instance_alias = "crunch-test"
  }

  assert {
    condition     = aws_connect_security_profile.this["Team Agent"].permissions == toset(["BasicAgentAccess", "CustomViews.Access"])
    error_message = "Agents must not be able to dial out."
  }

  assert {
    condition     = aws_connect_security_profile.this["Team Supervisor"].permissions == toset(["CustomViews.Access", "Queues.Edit", "Users.View"])
    error_message = "Supervisors must not be able to manage users."
  }
}
