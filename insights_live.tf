# Supervisor view, part 3: the function that follows live calls, and the table
# the dashboard reads.

locals {
  # Matching on the end of the ARN keeps events from other instances out.
  insights_instance_filter = [{ suffix = "instance/${aws_connect_instance.this.id}" }]

  insights_event_patterns = {
    contacts = {
      description = "Calls starting, queueing, being answered, and ending"
      pattern = {
        source      = ["aws.connect"]
        detail-type = ["Amazon Connect Contact Event", "Connect Customer Contact Event"]
        detail = {
          instanceArn = local.insights_instance_filter
          eventType   = ["INITIATED", "QUEUED", "CONNECTED_TO_AGENT", "DISCONNECTED"]
        }
      }
    }
    contact-lens = {
      description = "Contact Lens rules from insights_rules.tf that matched"
      pattern = {
        source      = ["aws.connect"]
        detail-type = ["Contact Lens Realtime Rules Matched", "Contact Lens Post Call Rules Matched"]
        detail = {
          instanceArn = local.insights_instance_filter
          actionName  = [for rule in local.insights_rules : rule.action]
        }
      }
    }
  }
}

data "archive_file" "insights" {
  type        = "zip"
  source_dir  = "${path.module}/lambda/crunch_insights"
  output_path = "${path.module}/.terraform/crunch_insights.zip"
  excludes    = ["__pycache__"]
}

resource "aws_dynamodb_table" "live_contacts" {
  name         = "crunch-live-contacts"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "contactId"

  attribute {
    name = "contactId"
    type = "S"
  }

  # Rows hold callers' names, so they are deleted a day after the call.
  ttl {
    attribute_name = "expiresAt"
    enabled        = true
  }

  server_side_encryption {
    enabled     = true
    kms_key_arn = aws_kms_key.insights.arn
  }
}

data "aws_iam_policy_document" "insights_assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_cloudwatch_log_group" "insights" {
  for_each = toset(["crunch-live-insights", "crunch-live-widget"])

  name              = "/aws/lambda/${each.key}"
  retention_in_days = 14
}

# Follows calls and raises alerts.
resource "aws_iam_role" "insights" {
  name               = "crunch-live-insights"
  assume_role_policy = data.aws_iam_policy_document.insights_assume.json
}

data "aws_iam_policy_document" "insights" {
  statement {
    sid       = "WriteLogs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.insights["crunch-live-insights"].arn}:*"]
  }

  statement {
    sid       = "TrackCalls"
    actions   = ["dynamodb:GetItem", "dynamodb:UpdateItem"]
    resources = [aws_dynamodb_table.live_contacts.arn]
  }

  statement {
    sid = "ReadCallDetails"
    actions = [
      "connect:DescribeQueue",
      "connect:DescribeUser",
      "connect:GetContactAttributes",
      "connect:UpdateContactAttributes",
    ]
    resources = [
      "${aws_connect_instance.this.arn}/agent/*",
      "${aws_connect_instance.this.arn}/contact/*",
      "${aws_connect_instance.this.arn}/queue/*",
    ]
  }

  statement {
    sid       = "SendAlerts"
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.supervisor_alerts.arn]
  }

  statement {
    sid       = "UseKey"
    actions   = ["kms:Decrypt", "kms:GenerateDataKey"]
    resources = [aws_kms_key.insights.arn]
  }
}

resource "aws_iam_role_policy" "insights" {
  name   = "crunch-live-insights"
  role   = aws_iam_role.insights.id
  policy = data.aws_iam_policy_document.insights.json
}

resource "aws_lambda_function" "insights" {
  function_name    = "crunch-live-insights"
  description      = "Follows live calls and alerts supervisors about callers who need help"
  role             = aws_iam_role.insights.arn
  runtime          = "python3.14"
  architectures    = ["arm64"]
  handler          = "insights.handler"
  filename         = data.archive_file.insights.output_path
  source_code_hash = data.archive_file.insights.output_base64sha256
  timeout          = 15
  memory_size      = 256

  environment {
    variables = {
      ALERT_TOPIC_ARN = aws_sns_topic.supervisor_alerts.arn
      CONNECT_URL     = local.insights_connect_url
      INSTANCE_ID     = aws_connect_instance.this.id
      TABLE_NAME      = aws_dynamodb_table.live_contacts.name
    }
  }

  depends_on = [aws_cloudwatch_log_group.insights, aws_iam_role_policy.insights]
}

resource "aws_cloudwatch_event_rule" "insights" {
  for_each = local.insights_event_patterns

  name          = "crunch-${each.key}"
  description   = each.value.description
  event_pattern = jsonencode(each.value.pattern)
}

resource "aws_cloudwatch_event_target" "insights" {
  for_each = local.insights_event_patterns

  rule = aws_cloudwatch_event_rule.insights[each.key].name
  arn  = aws_lambda_function.insights.arn
}

resource "aws_lambda_permission" "insights" {
  for_each = local.insights_event_patterns

  statement_id  = "events-${each.key}"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.insights.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.insights[each.key].arn
}

# Simulated calls arrive on their own bus, so they can't be mistaken for
# events from Amazon Connect.
resource "aws_cloudwatch_event_bus" "demo" {
  name = "crunch-demo"
}

resource "aws_cloudwatch_event_rule" "demo" {
  name           = "crunch-demo-calls"
  description    = "Simulated calls from demo/recall-surge/play.py"
  event_bus_name = aws_cloudwatch_event_bus.demo.name
  event_pattern  = jsonencode({ source = ["crunch.demo"] })
}

resource "aws_cloudwatch_event_target" "demo" {
  rule           = aws_cloudwatch_event_rule.demo.name
  event_bus_name = aws_cloudwatch_event_bus.demo.name
  arn            = aws_lambda_function.insights.arn
}

resource "aws_lambda_permission" "demo" {
  statement_id  = "events-demo"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.insights.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.demo.arn
}

# Draws the "Callers right now" panel. It can only read the table.
resource "aws_iam_role" "insights_widget" {
  name               = "crunch-live-widget"
  assume_role_policy = data.aws_iam_policy_document.insights_assume.json
}

data "aws_iam_policy_document" "insights_widget" {
  statement {
    sid       = "WriteLogs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.insights["crunch-live-widget"].arn}:*"]
  }

  statement {
    sid       = "ReadCalls"
    actions   = ["dynamodb:Scan"]
    resources = [aws_dynamodb_table.live_contacts.arn]
  }

  statement {
    sid       = "UseKey"
    actions   = ["kms:Decrypt"]
    resources = [aws_kms_key.insights.arn]
  }
}

resource "aws_iam_role_policy" "insights_widget" {
  name   = "crunch-live-widget"
  role   = aws_iam_role.insights_widget.id
  policy = data.aws_iam_policy_document.insights_widget.json
}

resource "aws_lambda_function" "insights_widget" {
  function_name    = "crunch-live-widget"
  description      = "Draws the live callers panel on the supervisor dashboard"
  role             = aws_iam_role.insights_widget.arn
  runtime          = "python3.14"
  architectures    = ["arm64"]
  handler          = "widget.handler"
  filename         = data.archive_file.insights.output_path
  source_code_hash = data.archive_file.insights.output_base64sha256
  timeout          = 10
  memory_size      = 256

  environment {
    variables = {
      TABLE_NAME = aws_dynamodb_table.live_contacts.name
    }
  }

  depends_on = [aws_cloudwatch_log_group.insights, aws_iam_role_policy.insights_widget]
}
