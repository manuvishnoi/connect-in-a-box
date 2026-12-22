# Supervisor view, part 2: Contact Lens rules that spot callers who need help.
#
# Each rule labels the call in Amazon Connect and sends an EventBridge event.
# The action name in that event tells the function in insights_live.tf what
# happened. The AWS provider has no resource for these rules, so CloudFormation
# creates them.

locals {
  customer_only = { Type = "ParticipantRole", Data = "CUSTOMER" }

  # What a caller says, in English and Spanish. Contact Lens matches these
  # words exactly, in the language it hears.
  insights_phrases = {
    safety = [
      "allergic reaction", "allergic to peanuts", "can't breathe", "trouble breathing",
      "emergency room", "in the hospital", "broke out in hives", "throat is swelling",
      "got really sick", "throwing up",
      "reacción alérgica", "alérgico al cacahuate", "alérgica al cacahuate", "alérgico al maní",
      "alérgica al maní", "no puede respirar", "no puedo respirar", "sala de emergencias",
      "en el hospital", "le salieron ronchas", "se puso muy enfermo", "se puso muy enferma", "vomitando",
    ]
    manager = [
      "speak to a manager", "talk to a manager", "speak to your manager", "speak to a supervisor",
      "cancel my subscription", "never buying from you again", "my lawyer",
      "hablar con un gerente", "hablar con el gerente", "hablar con un supervisor",
      "cancelar mi suscripción", "nunca más les compro", "mi abogado",
    ]
  }

  insights_real_time_conditions = {
    sentiment = {
      for name, state in { upset = "NEGATIVE", calmer = "POSITIVE" } : name => {
        Operator                 = "EQUALS"
        Operands                 = [state]
        ComparisonValue          = "$.ContactLens.RealTimeCall.Sentiment.State"
        Negate                   = false
        FilterClause = {
          LogicOperator = "AND"
          Filters = [
            local.customer_only,
            { Type = "RealTimeCallContactPeriodSeconds", Data = { Past = 60 } },
          ]
        }
      }
    }
    phrases = {
      for name, phrases in local.insights_phrases : name => {
        Operator        = "CONTAINS_ANY"
        Operands        = phrases
        ComparisonValue = "$.ContactLens.RealTimeCall.ExactMatch.Transcript"
        Negate          = false
        FilterClause    = { LogicOperator = "AND", Filters = [local.customer_only] }
      }
    }
  }

  # Scores run from -5 (very negative) to 5 (very positive).
  insights_score_conditions = {
    for name, score in {
      started_badly = { part = "Beginning", operator = "NumberLessOrEqualTo", value = -1 }
      ended_well    = { part = "End", operator = "NumberGreaterOrEqualTo", value = 1 }
      ended_badly   = { part = "End", operator = "NumberLessOrEqualTo", value = -2 }
      } : name => {
      Operator        = score.operator
      Operands        = [score.value]
      ComparisonValue = "$.ContactLens.PostCall.Sentiment.Score.${score.part}"
      Negate          = false
      FilterClause    = { LogicOperator = "AND", Filters = [local.customer_only] }
    }
  }

  insights_rules = {
    SafetyReport = {
      name       = "crunch-safety-report"
      action     = "SAFETY_REPORT"
      trigger    = "OnRealTimeCallAnalysisAvailable"
      conditions = [jsonencode(local.insights_real_time_conditions.phrases.safety)]
    }
    UpsetCaller = {
      name       = "crunch-upset-caller"
      action     = "UPSET_CALLER"
      trigger    = "OnRealTimeCallAnalysisAvailable"
      conditions = [jsonencode(local.insights_real_time_conditions.sentiment.upset)]
    }
    WantsManager = {
      name       = "crunch-wants-manager"
      action     = "WANTS_MANAGER"
      trigger    = "OnRealTimeCallAnalysisAvailable"
      conditions = [jsonencode(local.insights_real_time_conditions.phrases.manager)]
    }
    CallerCalmer = {
      name       = "crunch-caller-calmer"
      action     = "CALLER_CALMER"
      trigger    = "OnRealTimeCallAnalysisAvailable"
      conditions = [jsonencode(local.insights_real_time_conditions.sentiment.calmer)]
    }
    TurnedAround = {
      name    = "crunch-turned-around"
      action  = "TURNED_AROUND"
      trigger = "OnPostCallAnalysisAvailable"
      conditions = [
        jsonencode(local.insights_score_conditions.started_badly),
        jsonencode(local.insights_score_conditions.ended_well),
      ]
    }
    StillUpset = {
      name       = "crunch-still-upset"
      action     = "STILL_UPSET"
      trigger    = "OnPostCallAnalysisAvailable"
      conditions = [jsonencode(local.insights_score_conditions.ended_badly)]
    }
  }

  # CloudFormation can garble accented letters, so they are sent as JSON
  # escapes, which Amazon Connect turns back into letters.
  insights_rule_functions = {
    for key, rule in local.insights_rules : key => replace(replace(replace(replace(replace(
      "{\"Version\":\"2022-11-25\",\"RuleFunction\":{\"Operator\":\"AND\",\"Operands\":[${join(",", rule.conditions)}]}}",
    "á", "\\u00e1"), "é", "\\u00e9"), "í", "\\u00ed"), "ó", "\\u00f3"), "ñ", "\\u00f1")
  }
}

resource "aws_cloudformation_stack" "insights_rules" {
  name = "crunch-contact-lens-rules"

  template_body = jsonencode({
    AWSTemplateFormatVersion = "2010-09-09"
    Description              = "Contact Lens rules for the Crunch Co. supervisor view"
    Resources = {
      for key, rule in local.insights_rules : key => {
        Type = "AWS::Connect::Rule"
        Properties = {
          InstanceArn        = aws_connect_instance.this.arn
          Name               = rule.name
          PublishStatus      = "PUBLISHED"
          TriggerEventSource = { EventSourceName = rule.trigger }
          Function           = local.insights_rule_functions[key]
          Actions = {
            AssignContactCategoryActions = [{}]
            EventBridgeActions           = [{ Name = rule.action }]
          }
        }
      }
    }
  })
}
