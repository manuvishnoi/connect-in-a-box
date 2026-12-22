# Builds the configuration against a mocked AWS provider, so it needs no AWS
# account and changes nothing. Run: terraform test -filter=tests/routing.tftest.hcl

mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
  mock_data "aws_connect_security_profile" {
    defaults = { permissions = ["BasicAgentAccess"] }
  }
  mock_resource "aws_connect_instance" {
    defaults = {
      id  = "11111111-2222-3333-4444-555555555555"
      arn = "arn:aws:connect:us-east-1:123456789012:instance/11111111-2222-3333-4444-555555555555"
    }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/mock" }
  }
  mock_resource "aws_lambda_function" {
    defaults = { arn = "arn:aws:lambda:us-east-1:123456789012:function:mock" }
  }
  mock_resource "aws_dynamodb_table" {
    defaults = { arn = "arn:aws:dynamodb:us-east-1:123456789012:table/mock" }
  }
  mock_resource "aws_cloudformation_stack" {
    defaults = {
      outputs = { AliasArn = "arn:aws:lex:us-east-1:123456789012:bot-alias/ABCDEFGHIJ/KLMNOPQRST" }
    }
  }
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
    condition = alltrue([
      for profile in local.routing_profiles : contains(keys(profile.queues), profile.default) && length(profile.queues) <= 10
    ])
    error_message = "Each routing profile must serve its default outbound queue, and at most 10 queues."
  }

  assert {
    condition = alltrue([
      for key in keys(local.routing_queues) : anytrue([
        for name, profile in local.routing_profiles : contains(keys(profile.queues), key) if name != "Crunch Demo Agent"
      ])
    ])
    error_message = "Every queue needs a team that serves it."
  }

  assert {
    condition     = local.routing_queues["recall"].hours == "Crunch Always Open" && local.routing_queues["vip_es"].hours == "Crunch Always Open"
    error_message = "Recall and VIP must never close."
  }
}
