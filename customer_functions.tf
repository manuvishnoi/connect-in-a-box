# The functions that recognize a caller, look up an order, and open a case.
# Their inputs and outputs are in docs/crunch-customer-data.md.

variable "crunch_demo_callers" {
  description = "Real phone numbers that play a made-up customer during a demo, such as { \"+1XXXXXXXXXX\" = \"C1001\" }. Set this in terraform.tfvars, not in Git."
  type        = map(string)
  default     = {}
  sensitive   = true

  validation {
    condition     = alltrue([for phone in keys(var.crunch_demo_callers) : can(regex("^\\+[1-9][0-9]{7,14}$", phone))])
    error_message = "Each phone number must be in E.164 format, such as +12025550123."
  }

  validation {
    condition     = alltrue([for id in values(var.crunch_demo_callers) : can(regex("^C[0-9]{4}$", id))])
    error_message = "Each value must be a customer ID from data/crunch-customer/customers.json, such as C1001."
  }
}

data "aws_caller_identity" "crunch" {}

data "archive_file" "crunch_customer" {
  type        = "zip"
  source_dir  = "${path.module}/lambda/crunch-customer"
  output_path = "${path.module}/.terraform/crunch-customer.zip"
  excludes    = ["__pycache__/**"]
}

locals {
  crunch_customer_function_defaults = {
    runtime = "python3.14"
    timeout = 6
    memory  = 512
  }

  crunch_customer_tables = {
    CUSTOMERS_TABLE = aws_dynamodb_table.crunch_customers.name
    ORDERS_TABLE    = aws_dynamodb_table.crunch_orders.name
    BATCHES_TABLE   = aws_dynamodb_table.crunch_batches.name
    CASES_TABLE     = aws_dynamodb_table.crunch_cases.name
    DEMO_CALLERS    = jsonencode(var.crunch_demo_callers)
  }

  # What each function may do. Nothing can delete data or change the fake
  # customers, orders, and batches.
  crunch_customer_permissions = {
    "crunch-customer-lookup" = [
      { actions = ["dynamodb:GetItem"], resources = [aws_dynamodb_table.crunch_customers.arn, aws_dynamodb_table.crunch_batches.arn] },
      { actions = ["dynamodb:Query"], resources = [
        "${aws_dynamodb_table.crunch_customers.arn}/index/byPhone",
        "${aws_dynamodb_table.crunch_orders.arn}/index/byCustomer",
        "${aws_dynamodb_table.crunch_cases.arn}/index/byCustomer",
      ] },
    ]
    "crunch-order-status" = [
      { actions = ["dynamodb:GetItem"], resources = [
        aws_dynamodb_table.crunch_customers.arn,
        aws_dynamodb_table.crunch_orders.arn,
        aws_dynamodb_table.crunch_batches.arn,
      ] },
      { actions = ["dynamodb:Query"], resources = [
        "${aws_dynamodb_table.crunch_customers.arn}/index/byPhone",
        "${aws_dynamodb_table.crunch_orders.arn}/index/byCustomer",
      ] },
    ]
    "crunch-create-case" = [
      { actions = ["dynamodb:GetItem"], resources = [
        aws_dynamodb_table.crunch_customers.arn,
        aws_dynamodb_table.crunch_batches.arn,
        aws_dynamodb_table.crunch_cases.arn,
      ] },
      { actions = ["dynamodb:Query"], resources = ["${aws_dynamodb_table.crunch_customers.arn}/index/byPhone"] },
      { actions = ["dynamodb:PutItem", "dynamodb:UpdateItem"], resources = [aws_dynamodb_table.crunch_cases.arn] },
    ]
  }

  crunch_customer_function_arns = {
    "crunch-customer-lookup" = aws_lambda_function.crunch_customer_lookup.arn
    "crunch-order-status"    = aws_lambda_function.crunch_order_status.arn
    "crunch-create-case"     = aws_lambda_function.crunch_create_case.arn
  }
}

data "aws_iam_policy_document" "crunch_customer_assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

data "aws_iam_policy_document" "crunch_customer" {
  for_each = local.crunch_customer_permissions

  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.crunch_customer[each.key].arn}:*"]
  }

  dynamic "statement" {
    for_each = each.value

    content {
      actions   = statement.value.actions
      resources = statement.value.resources
    }
  }
}

resource "aws_cloudwatch_log_group" "crunch_customer" {
  for_each = toset(["crunch-customer-lookup", "crunch-order-status", "crunch-create-case"])

  name              = "/aws/lambda/${each.key}"
  retention_in_days = 14
}

resource "aws_iam_role" "crunch_customer" {
  for_each = local.crunch_customer_permissions

  name               = each.key
  assume_role_policy = data.aws_iam_policy_document.crunch_customer_assume.json
}

resource "aws_iam_role_policy" "crunch_customer" {
  for_each = local.crunch_customer_permissions

  name   = "access"
  role   = aws_iam_role.crunch_customer[each.key].id
  policy = data.aws_iam_policy_document.crunch_customer[each.key].json
}

resource "aws_lambda_function" "crunch_customer_lookup" {
  function_name    = "crunch-customer-lookup"
  description      = "Recognizes a Crunch Co. caller"
  handler          = "customer_lookup.handler"
  role             = aws_iam_role.crunch_customer["crunch-customer-lookup"].arn
  filename         = data.archive_file.crunch_customer.output_path
  source_code_hash = data.archive_file.crunch_customer.output_base64sha256
  architectures    = ["arm64"]
  runtime          = local.crunch_customer_function_defaults.runtime
  timeout          = local.crunch_customer_function_defaults.timeout
  memory_size      = local.crunch_customer_function_defaults.memory

  environment {
    variables = local.crunch_customer_tables
  }

  depends_on = [aws_cloudwatch_log_group.crunch_customer, aws_iam_role_policy.crunch_customer]
}

resource "aws_lambda_function" "crunch_order_status" {
  function_name    = "crunch-order-status"
  description      = "Looks up a Crunch Co. order"
  handler          = "order_status.handler"
  role             = aws_iam_role.crunch_customer["crunch-order-status"].arn
  filename         = data.archive_file.crunch_customer.output_path
  source_code_hash = data.archive_file.crunch_customer.output_base64sha256
  architectures    = ["arm64"]
  runtime          = local.crunch_customer_function_defaults.runtime
  timeout          = local.crunch_customer_function_defaults.timeout
  memory_size      = local.crunch_customer_function_defaults.memory

  environment {
    variables = local.crunch_customer_tables
  }

  depends_on = [aws_cloudwatch_log_group.crunch_customer, aws_iam_role_policy.crunch_customer]
}

resource "aws_lambda_function" "crunch_create_case" {
  function_name    = "crunch-create-case"
  description      = "Opens a Crunch Co. case"
  handler          = "create_case.handler"
  role             = aws_iam_role.crunch_customer["crunch-create-case"].arn
  filename         = data.archive_file.crunch_customer.output_path
  source_code_hash = data.archive_file.crunch_customer.output_base64sha256
  architectures    = ["arm64"]
  runtime          = local.crunch_customer_function_defaults.runtime
  timeout          = local.crunch_customer_function_defaults.timeout
  memory_size      = local.crunch_customer_function_defaults.memory

  environment {
    variables = local.crunch_customer_tables
  }

  depends_on = [aws_cloudwatch_log_group.crunch_customer, aws_iam_role_policy.crunch_customer]
}

resource "aws_lambda_permission" "crunch_customer_connect" {
  for_each = local.crunch_customer_function_arns

  statement_id   = "AllowConnectInstance"
  action         = "lambda:InvokeFunction"
  function_name  = each.value
  principal      = "connect.amazonaws.com"
  source_arn     = aws_connect_instance.this.arn
  source_account = data.aws_caller_identity.crunch.account_id
}

# Makes the functions available to the instance's flows.
resource "aws_connect_lambda_function_association" "crunch_customer" {
  for_each = local.crunch_customer_function_arns

  instance_id  = aws_connect_instance.this.id
  function_arn = each.value

  depends_on = [aws_lambda_permission.crunch_customer_connect]
}

output "crunch_customer_function_arns" {
  description = "ARNs of the Crunch Co. customer data functions, keyed by name."
  value       = local.crunch_customer_function_arns
}
