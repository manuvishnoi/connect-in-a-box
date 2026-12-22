# Checks the supervisor view against a simulated AWS. It creates nothing and
# needs no credentials. Run: terraform test

mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
  mock_resource "aws_connect_instance" {
    defaults = {
      id  = "11111111-2222-3333-4444-555555555555"
      arn = "arn:aws:connect:us-east-1:123456789012:instance/11111111-2222-3333-4444-555555555555"
    }
  }
  mock_resource "aws_kms_key" {
    defaults = { arn = "arn:aws:kms:us-east-1:123456789012:key/mock" }
  }
  mock_resource "aws_s3_bucket" {
    defaults = { arn = "arn:aws:s3:::mock" }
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
  mock_resource "aws_sns_topic" {
    defaults = { arn = "arn:aws:sns:us-east-1:123456789012:mock" }
  }
  mock_resource "aws_cloudwatch_event_rule" {
    defaults = { arn = "arn:aws:events:us-east-1:123456789012:rule/mock" }
  }
  mock_resource "aws_cloudwatch_metric_alarm" {
    defaults = { arn = "arn:aws:cloudwatch:us-east-1:123456789012:alarm:mock" }
  }
}

variables {
  instance_alias = "crunch-test"
}

run "supervisor_view" {
  assert {
    condition = alltrue([
      for resource in jsondecode(aws_cloudformation_stack.insights_rules.template_body).Resources :
      jsondecode(resource.Properties.Function).Version == "2022-11-25"
    ])
    error_message = "Each Contact Lens rule needs a function that is valid JSON."
  }

  assert {
    condition     = can(regex("^[ -~]*$", aws_cloudformation_stack.insights_rules.template_body))
    error_message = "The CloudFormation template may only contain ASCII."
  }

  assert {
    condition = contains(
      jsondecode(jsondecode(aws_cloudformation_stack.insights_rules.template_body).Resources.SafetyReport.Properties.Function).RuleFunction.Operands[0].Operands,
      "reacción alérgica"
    )
    error_message = "Spanish phrases must survive the trip through CloudFormation."
  }

  assert {
    condition = alltrue([
      for widget in jsondecode(aws_cloudwatch_dashboard.supervisor.dashboard_body).widgets : widget.x + widget.width <= 24
    ])
    error_message = "Dashboard widgets must fit the 24-column grid."
  }

  assert {
    condition     = aws_s3_bucket.recordings.bucket == "crunch-test-recordings-123456789012"
    error_message = "The bucket name should include the instance and account."
  }

  assert {
    condition     = length(aws_sns_topic_subscription.supervisor_email) == 0
    error_message = "No one should get email unless alert_emails is set."
  }
}

run "email_alerts" {
  variables {
    alert_emails = ["supervisor@example.com"]
  }

  assert {
    condition     = length(aws_sns_topic_subscription.supervisor_email) == 1
    error_message = "Each address needs a subscription."
  }
}
