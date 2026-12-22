# Builds the configuration against a mocked AWS provider, so it needs no AWS
# account and changes nothing. Run: terraform test -filter=tests/routing.tftest.hcl

mock_provider "aws" {
  source = "./tests/mocks"
}

# The flow checks tell the functions apart by these names.
override_resource {
  target = aws_lambda_function.crunch_customer_lookup
  values = { arn = "arn:aws:lambda:us-east-1:123456789012:function:customer_lookup" }
}

override_resource {
  target = aws_lambda_function.crunch_create_case
  values = { arn = "arn:aws:lambda:us-east-1:123456789012:function:create_case" }
}

variables {
  instance_alias = "crunch-test"
}

run "routing" {
  command = apply

  assert {
    condition     = length(aws_connect_queue.routing) == 8
    error_message = "Expected four queues in each of two languages."
  }

  assert {
    condition     = length(aws_connect_routing_profile.routing.queue_configs) == 8
    error_message = "The demo agent must take every queue."
  }

  assert {
    condition     = length(aws_connect_phone_number.routing) == 0
    error_message = "No phone number may be claimed unless routing_phone_number is true."
  }
}

run "routing_phone_number" {
  command = plan

  variables {
    routing_phone_number        = true
    routing_phone_number_linked = false
  }

  assert {
    condition     = length(aws_connect_phone_number.routing) == 1 && length(aws_connect_phone_number_contact_flow_association.routing) == 0
    error_message = "An unlinked number must be kept, but not reach the flow."
  }
}
