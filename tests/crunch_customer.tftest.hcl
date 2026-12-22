# Plans and applies against a simulated AWS. It creates nothing and needs no
# credentials. Run: terraform test

mock_provider "aws" {
  source = "./tests/mocks"
}

variables {
  instance_alias = "crunch-test"
}

run "customer_data" {
  assert {
    condition     = length(aws_dynamodb_table_item.crunch_orders) == length(local.crunch_orders)
    error_message = "Every order needs its own item."
  }

  assert {
    condition     = jsondecode(aws_dynamodb_table_item.crunch_orders["CR-20418"].item).orderedDaysAgo.N == "2"
    error_message = "Order ages must be stored as numbers."
  }

  assert {
    condition     = jsondecode(aws_dynamodb_table_item.crunch_orders["CR-20418"].item).customerId.S == "C1001"
    error_message = "Order fields must be stored as text."
  }
}

run "agent_screen" {
  assert {
    condition = alltrue(flatten([
      for action in jsondecode(aws_connect_contact_flow.crunch_agent_screen.content).Actions : [
        for next in concat(
          [try(action.Transitions.NextAction, "close")],
          [for branch in try(action.Transitions.Errors, []) : branch.NextAction],
          [for branch in try(action.Transitions.Conditions, []) : branch.NextAction],
        ) : contains([for target in jsondecode(aws_connect_contact_flow.crunch_agent_screen.content).Actions : target.Identifier], next)
      ]
    ]))
    error_message = "A step in the agent's screen leads to a step that does not exist."
  }
}

run "rejects_bad_demo_caller" {
  command = plan

  variables {
    crunch_demo_callers = { "555-0101" = "C1001" }
  }

  expect_failures = [var.crunch_demo_callers]
}
