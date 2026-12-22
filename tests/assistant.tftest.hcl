# Checks the AI voice assistant against a mocked AWS, so nothing is created.
# Run: terraform test -filter=tests/assistant.tftest.hcl

mock_provider "aws" {
  mock_resource "aws_connect_instance" {
    defaults = {
      id  = "11111111-2222-3333-4444-555555555555"
      arn = "arn:aws:connect:us-east-1:123456789012:instance/11111111-2222-3333-4444-555555555555"
    }
  }

  mock_resource "aws_lambda_function" {
    defaults = {
      arn = "arn:aws:lambda:us-east-1:123456789012:function:mock"
    }
  }

  mock_resource "aws_iam_role" {
    defaults = {
      arn = "arn:aws:iam::123456789012:role/mock"
    }
  }

  mock_resource "aws_cloudformation_stack" {
    defaults = {
      outputs = { AliasArn = "arn:aws:lex:us-east-1:123456789012:bot-alias/ABCDEFGHIJ/KLMNOPQRST" }
    }
  }

  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }

  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }

  mock_data "aws_connect_security_profile" {
    defaults = { permissions = ["BasicAgentAccess"] }
  }
}

variables {
  instance_alias = "assistant-test"
  users          = {}
  user_passwords = {}
}

run "bot" {
  assert {
    condition     = length(aws_cloudformation_stack.assistant_bot.template_body) <= 51200
    error_message = "The bot's CloudFormation template is over the 51,200 byte limit."
  }

  assert {
    condition = alltrue([
      for locale in local.assistant_bot_locales :
      toset([for intent in locale.Intents : intent.Name]) == toset(["OrderStatus", "NewOrder", "Support", "RecallReport", "SpeakToAgent", "Goodbye", "FallbackIntent"])
    ])
    error_message = "Both languages need the same intents."
  }

  assert {
    condition = alltrue([
      for content in local.assistant_locales :
      length(flatten([for intent in content.intents : intent.utterances])) == length(distinct([for u in flatten([for intent in content.intents : intent.utterances]) : lower(u)]))
    ])
    error_message = "Lex refuses to build a bot that has the same utterance twice."
  }

  assert {
    condition = alltrue(flatten([
      for content in local.assistant_locales : [for intent in content.intents : [
        for u in intent.utterances : can(regex("^[\\p{L}0-9 ,.'_{}-]+$", u))
      ]]
    ]))
    error_message = "Utterances can contain only letters, digits, spaces, and , . ' - _"
  }

  assert {
    condition = alltrue(flatten([
      for content in local.assistant_locales : [for intent in content.intents : [
        for u in intent.utterances : [for slot in regexall("\\{(\\w+)\\}", u) : contains(keys(try(intent.slots, {})), slot[0])]
      ]]
    ]))
    error_message = "An utterance uses a slot that its intent does not have."
  }

  assert {
    condition = alltrue([
      for name, values in local.assistant_locales.en_US.slot_types :
      toset(keys(values)) == toset(keys(local.assistant_locales.es_US.slot_types[name]))
    ])
    error_message = "Slot type values must match in both languages."
  }
}

run "flow_module" {
  assert {
    condition     = length(distinct([for a in local.assistant_actions : a.Identifier])) == length(local.assistant_actions)
    error_message = "Two steps in the flow module have the same identifier."
  }

  assert {
    condition = alltrue([
      for next in flatten([
        for a in local.assistant_actions : a.Type == "EndFlowModuleExecution" ? [] : concat(
          [a.Transitions.NextAction],
          [for e in a.Transitions.Errors : e.NextAction],
          [for c in a.Transitions.Conditions : c.NextAction],
        )
      ]) : contains([for a in local.assistant_actions : a.Identifier], next)
    ])
    error_message = "A step in the flow module leads nowhere."
  }
}
