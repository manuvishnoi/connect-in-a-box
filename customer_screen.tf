# What the agent sees when a Crunch Co. call arrives. The main flow turns this
# on with the DefaultAgentUI event hook. Connect runs it as a separate contact
# that copies the call's attributes, so the lookup function finds the customer
# through the customerId attribute.

locals {
  crunch_view_arn = "arn:aws:connect:${var.aws_region}:aws:view"

  # How long a page may stay open before the screen closes. This has no effect
  # on the call.
  crunch_screen_seconds = 3600
}

resource "aws_connect_contact_flow" "crunch_agent_screen" {
  instance_id = aws_connect_instance.this.id
  name        = "Crunch Agent Screen"
  description = "Shows the agent who is calling, their orders, and any recall, and lets them open a case"
  type        = "CONTACT_FLOW"

  content = jsonencode({
    Version     = "2019-10-30"
    StartAction = "lookup"
    Actions = [
      {
        Identifier = "lookup"
        Type       = "InvokeLambdaFunction"
        Parameters = {
          LambdaFunctionARN          = aws_lambda_function.crunch_customer_lookup.arn
          InvocationTimeLimitSeconds = "8"
          ResponseValidation         = { ResponseType = "STRING_MAP" }
        }
        Transitions = {
          NextAction = "show-customer"
          Errors     = [{ ErrorType = "NoMatchingError", NextAction = "show-lookup-failed" }]
          Conditions = []
        }
      },
      {
        Identifier = "show-customer"
        Type       = "ShowView"
        Parameters = {
          ViewResource               = { Id = "${local.crunch_view_arn}/detail:1" }
          InvocationTimeLimitSeconds = tostring(local.crunch_screen_seconds)
          ViewData = {
            Heading     = "$.External.screenHeading"
            Description = "$.External.screenNextStep"
            AttributeBar = [
              { Label = "Customer", Value = "$.External.screenCustomerId" },
              { Label = "VIP", Value = "$.External.screenVip" },
              { Label = "Language", Value = "$.External.screenLanguage" },
              { Label = "Urgency", Value = "$.External.screenUrgency" },
            ]
            Sections = [
              {
                Heading = "This call"
                Columns = 2
                Items = [
                  { Label = "Reason", Value = "$.External.screenIntent" },
                  { Label = "Mood", Value = "$.External.screenSentiment" },
                ]
              },
              {
                Heading = "Recall"
                Columns = 1
                Items   = [{ Label = "Affected order", Value = "$.External.screenRecall" }]
              },
              {
                Heading = "Customer"
                Columns = 1
                Items = [
                  { Label = "Profile", Value = "$.External.screenProfile" },
                  { Label = "Latest order", Value = "$.External.screenOrder" },
                  { Label = "Open case", Value = "$.External.screenCase" },
                ]
              },
            ]
            Actions = ["Open a case"]
          }
        }
        Transitions = {
          NextAction = "close"
          Conditions = [{
            NextAction = "create-case"
            Condition  = { Operator = "Equals", Operands = ["ActionSelected"] }
          }]
          Errors = [
            { ErrorType = "NoMatchingCondition", NextAction = "close" },
            { ErrorType = "NoMatchingError", NextAction = "close" },
            { ErrorType = "TimeLimitExceeded", NextAction = "close" },
          ]
        }
      },
      {
        Identifier = "create-case"
        Type       = "InvokeLambdaFunction"
        Parameters = {
          LambdaFunctionARN          = aws_lambda_function.crunch_create_case.arn
          InvocationTimeLimitSeconds = "8"
          # The call's own contact ID, so that a case the assistant already
          # opened for this call is reused.
          LambdaInvocationAttributes = {
            contactId = "$.Attributes.callContactId"
            orderId   = "$.External.recallOrderId"
            batchId   = "$.External.recallBatchId"
          }
          ResponseValidation = { ResponseType = "STRING_MAP" }
        }
        Transitions = {
          NextAction = "show-case"
          Errors     = [{ ErrorType = "NoMatchingError", NextAction = "show-case-failed" }]
          Conditions = []
        }
      },
      {
        Identifier = "show-case"
        Type       = "ShowView"
        Parameters = {
          ViewResource               = { Id = "${local.crunch_view_arn}/confirmation:1" }
          InvocationTimeLimitSeconds = tostring(local.crunch_screen_seconds)
          ViewData = {
            Heading    = "$.External.caseId"
            SubHeading = "The case is open. Give the caller this number."
            Graphic    = { Include = true }
            AttributeBar = [
              { Label = "Reason", Value = "$.External.intent" },
              { Label = "Urgency", Value = "$.External.urgency" },
            ]
            Next = { Label = "Back to customer" }
          }
        }
        Transitions = {
          NextAction = "close"
          Conditions = [{
            NextAction = "lookup"
            Condition  = { Operator = "Equals", Operands = ["Next"] }
          }]
          Errors = [
            { ErrorType = "NoMatchingCondition", NextAction = "close" },
            { ErrorType = "NoMatchingError", NextAction = "close" },
            { ErrorType = "TimeLimitExceeded", NextAction = "close" },
          ]
        }
      },
      # Each failure page waits for the agent before it tries again, so a
      # broken function cannot make the flow loop by itself.
      {
        Identifier = "show-lookup-failed"
        Type       = "ShowView"
        Parameters = {
          ViewResource               = { Id = "${local.crunch_view_arn}/confirmation:1" }
          InvocationTimeLimitSeconds = tostring(local.crunch_screen_seconds)
          ViewData = {
            Heading    = "Customer details did not load"
            SubHeading = "Ask the caller for a name and an order number."
            Graphic    = { Include = false }
            Next       = { Label = "Try again" }
          }
        }
        Transitions = {
          NextAction = "close"
          Conditions = [{
            NextAction = "lookup"
            Condition  = { Operator = "Equals", Operands = ["Next"] }
          }]
          Errors = [
            { ErrorType = "NoMatchingCondition", NextAction = "close" },
            { ErrorType = "NoMatchingError", NextAction = "close" },
            { ErrorType = "TimeLimitExceeded", NextAction = "close" },
          ]
        }
      },
      {
        Identifier = "show-case-failed"
        Type       = "ShowView"
        Parameters = {
          ViewResource               = { Id = "${local.crunch_view_arn}/confirmation:1" }
          InvocationTimeLimitSeconds = tostring(local.crunch_screen_seconds)
          ViewData = {
            Heading    = "The case was not opened"
            SubHeading = "Write down what the caller needs, then go back and try again."
            Graphic    = { Include = false }
            Next       = { Label = "Back to customer" }
          }
        }
        Transitions = {
          NextAction = "close"
          Conditions = [{
            NextAction = "lookup"
            Condition  = { Operator = "Equals", Operands = ["Next"] }
          }]
          Errors = [
            { ErrorType = "NoMatchingCondition", NextAction = "close" },
            { ErrorType = "NoMatchingError", NextAction = "close" },
            { ErrorType = "TimeLimitExceeded", NextAction = "close" },
          ]
        }
      },
      {
        Identifier  = "close"
        Type        = "DisconnectParticipant"
        Parameters  = {}
        Transitions = {}
      },
    ]
  })

  depends_on = [aws_connect_lambda_function_association.crunch_customer]
}

output "crunch_agent_screen_flow_arn" {
  description = "ARN of the flow that shows agents who is calling. Use it for the DefaultAgentUI event hook."
  value       = aws_connect_contact_flow.crunch_agent_screen.arn
}
