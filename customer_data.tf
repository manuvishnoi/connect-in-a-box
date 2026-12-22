# Made-up customers, orders, and recalled batches for the Crunch Co. demo, and
# the table where cases are saved. See docs/crunch-customer-data.md.

locals {
  crunch_customers = jsondecode(file("${path.module}/data/crunch-customer/customers.json"))
  crunch_orders    = jsondecode(file("${path.module}/data/crunch-customer/orders.json"))
  crunch_batches   = jsondecode(file("${path.module}/data/crunch-customer/batches.json"))

  # DynamoDB needs to know which values are numbers.
  crunch_number_fields = ["orderedDaysAgo", "dueInDays"]
}

resource "aws_dynamodb_table" "crunch_customers" {
  name         = "crunch-customers"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "customerId"

  attribute {
    name = "customerId"
    type = "S"
  }

  attribute {
    name = "phone"
    type = "S"
  }

  global_secondary_index {
    name            = "byPhone"
    projection_type = "ALL"

    key_schema {
      attribute_name = "phone"
      key_type       = "HASH"
    }
  }
}

resource "aws_dynamodb_table" "crunch_orders" {
  name         = "crunch-orders"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "orderId"

  attribute {
    name = "orderId"
    type = "S"
  }

  attribute {
    name = "customerId"
    type = "S"
  }

  attribute {
    name = "orderedDaysAgo"
    type = "N"
  }

  # Sorted by age, so the newest order comes first.
  global_secondary_index {
    name            = "byCustomer"
    projection_type = "ALL"

    key_schema {
      attribute_name = "customerId"
      key_type       = "HASH"
    }

    key_schema {
      attribute_name = "orderedDaysAgo"
      key_type       = "RANGE"
    }
  }
}

resource "aws_dynamodb_table" "crunch_batches" {
  name         = "crunch-recalled-batches"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "batchId"

  attribute {
    name = "batchId"
    type = "S"
  }
}

resource "aws_dynamodb_table" "crunch_cases" {
  name         = "crunch-cases"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "caseId"

  attribute {
    name = "caseId"
    type = "S"
  }

  attribute {
    name = "customerId"
    type = "S"
  }

  attribute {
    name = "createdAt"
    type = "S"
  }

  global_secondary_index {
    name            = "byCustomer"
    projection_type = "ALL"

    key_schema {
      attribute_name = "customerId"
      key_type       = "HASH"
    }

    key_schema {
      attribute_name = "createdAt"
      key_type       = "RANGE"
    }
  }

  # Cases delete themselves after 30 days.
  ttl {
    attribute_name = "expiresAt"
    enabled        = true
  }
}

resource "aws_dynamodb_table_item" "crunch_customers" {
  for_each = { for customer in local.crunch_customers : customer.customerId => customer }

  table_name = aws_dynamodb_table.crunch_customers.name
  hash_key   = aws_dynamodb_table.crunch_customers.hash_key
  item       = jsonencode({ for name, value in each.value : name => { S = value } })
}

resource "aws_dynamodb_table_item" "crunch_orders" {
  for_each = { for order in local.crunch_orders : order.orderId => order }

  table_name = aws_dynamodb_table.crunch_orders.name
  hash_key   = aws_dynamodb_table.crunch_orders.hash_key
  item = jsonencode({
    for name, value in each.value : name => {
      (contains(local.crunch_number_fields, name) ? "N" : "S") = tostring(value)
    }
  })
}

resource "aws_dynamodb_table_item" "crunch_batches" {
  for_each = { for batch in local.crunch_batches : batch.batchId => batch }

  table_name = aws_dynamodb_table.crunch_batches.name
  hash_key   = aws_dynamodb_table.crunch_batches.hash_key
  item       = jsonencode({ for name, value in each.value : name => { S = value } })
}
