# The table where Crunch Co. cases are saved. The made-up customers, orders, and
# recalled batches never change at run time, so they are JSON files packed with
# the functions. See docs/crunch-customer-data.md.

locals {
  # The assistant also needs to know which batches are recalled.
  crunch_batches = jsondecode(file("${path.module}/lambda/crunch-customer/data/batches.json"))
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
