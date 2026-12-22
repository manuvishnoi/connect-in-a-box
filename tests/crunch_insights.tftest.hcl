# Checks the supervisor view against a simulated AWS. It creates nothing and
# needs no credentials. Run: terraform test

mock_provider "aws" {
  source = "./tests/mocks"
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
