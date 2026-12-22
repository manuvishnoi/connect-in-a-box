# Turns a short description of a flow into Amazon Connect flow language JSON.
# It creates nothing. Each inner list of var.rows is one row of blocks in the
# flow designer, so rows only affect the layout, not the behavior.

variable "start" {
  description = "ID of the first action."
  type        = string
}

variable "rows" {
  description = "Rows of actions. Each action has id and type, and optionally params, next, when (conditions, checked in order), and errors (error type => next action). An action without next ends the flow. An action with enabled = false is left out."
  type        = any
}

locals {
  actions = flatten([for row in var.rows : [for action in row : action if try(action.enabled, true)]])
}

output "json" {
  description = "Flow content for aws_connect_contact_flow or aws_connect_contact_flow_module."
  value = jsonencode({
    Version     = "2019-10-30"
    StartAction = var.start
    Metadata = {
      EntryPointPosition = { x = 20, y = 20 }
      ActionMetadata = merge([
        for y, row in var.rows : {
          for x, action in row : action.id => { Position = { x = 200 + 260 * x, y = 20 + 320 * y } } if try(action.enabled, true)
        }
      ]...)
    }
    Actions = [
      for action in local.actions : {
        Identifier = action.id
        Type       = action.type
        Parameters = try(action.params, {})
        # Actions that end the flow must have no transitions at all.
        Transitions = { for key, value in {
          NextAction = try(action.next, null)
          Errors     = [for type, next in try(action.errors, {}) : { ErrorType = type, NextAction = next }]
          Conditions = [for condition in try(action.when, []) : {
            NextAction = condition.next
            Condition  = { Operator = try(condition.op, "Equals"), Operands = [condition.is] }
          }]
        } : key => value if can(action.next) }
      }
    ]
  })
}
