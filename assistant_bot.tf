# The CrunchAssistant Lex bot. What it understands is in assistant/locales, one
# file per language.
#
# It is a CloudFormation stack because the AWS provider can create Lex bots but
# cannot build them, create an alias, or connect a Lex V2 alias to an instance.

locals {
  assistant_locales = {
    for id in ["en_US", "es_US"] : id => yamldecode(file("${path.module}/assistant/locales/${id}.yaml"))
  }

  assistant_bot_locales = [
    for id, content in local.assistant_locales : {
      LocaleId               = id
      Description            = content.description
      NluConfidenceThreshold = 0.4
      VoiceSettings          = { VoiceId = content.voice, Engine = "neural" }

      SlotTypes = [
        for name, values in content.slot_types : {
          Name                  = name
          ValueSelectionSetting = { ResolutionStrategy = "TOP_RESOLUTION" }
          SlotTypeValues = [
            for value, synonyms in values : {
              SampleValue = { Value = value }
              Synonyms    = [for synonym in synonyms : { Value = synonym }]
            }
          ]
        }
      ]

      Intents = concat(
        [for name, intent in content.intents : merge(
          {
            Name                = name
            Description         = intent.description
            SampleUtterances    = [for utterance in intent.utterances : { Utterance = utterance }]
            DialogCodeHook      = { Enabled = true }
            FulfillmentCodeHook = { Enabled = true }
          },
          # The Lambda function decides which slot to ask for, so none is required.
          {
            for key, value in {
              SlotPriorities = [
                for index, slot in keys(try(intent.slots, {})) : { Priority = index + 1, SlotName = slot }
              ]
              Slots = [
                for slot, settings in try(intent.slots, {}) : {
                  Name         = slot
                  SlotTypeName = settings.type
                  ValueElicitationSetting = {
                    SlotConstraint = "Optional"
                    PromptSpecification = {
                      AllowInterrupt    = true
                      MaxRetries        = 1
                      MessageGroupsList = [{ Message = { PlainTextMessage = { Value = settings.prompt } } }]
                    }
                  }
                }
              ]
            } : key => value if length(value) > 0
          }
        )],
        [{
          Name                  = "FallbackIntent"
          Description           = "Anything the bot does not understand"
          ParentIntentSignature = "AMAZON.FallbackIntent"
          FulfillmentCodeHook   = { Enabled = true }
        }]
      )
    }
  ]

  # A Lex version is a snapshot, so any change to the bot needs a new one.
  assistant_version_id = "BotVersion${substr(sha256(jsonencode(local.assistant_bot_locales)), 0, 12)}"

  assistant_bot_template = {
    AWSTemplateFormatVersion = "2010-09-09"
    Description              = "CrunchAssistant Lex bot, managed by Terraform"

    Resources = {
      Bot = {
        Type = "AWS::Lex::Bot"
        Properties = {
          Name                    = "CrunchAssistant"
          Description             = "AI voice assistant for the Crunch Co. demo"
          RoleArn                 = aws_iam_role.assistant_lex.arn
          DataPrivacy             = { ChildDirected = false }
          IdleSessionTTLInSeconds = 300
          AutoBuildBotLocales     = true
          BotLocales              = local.assistant_bot_locales
          # Lists the bot in the flow editor.
          BotTags = [{ Key = "AmazonConnectEnabled", Value = "True" }]
        }
      }

      (local.assistant_version_id) = {
        Type = "AWS::Lex::BotVersion"
        Properties = {
          BotId = { Ref = "Bot" }
          BotVersionLocaleSpecification = [
            for id in keys(local.assistant_locales) : {
              LocaleId                = id
              BotVersionLocaleDetails = { SourceBotVersion = "DRAFT" }
            }
          ]
        }
      }

      Alias = {
        Type = "AWS::Lex::BotAlias"
        Properties = {
          BotAliasName              = "live"
          BotId                     = { Ref = "Bot" }
          BotVersion                = { "Fn::GetAtt" = [local.assistant_version_id, "BotVersion"] }
          SentimentAnalysisSettings = { DetectSentiment = true }
          BotAliasLocaleSettings = [
            for id in keys(local.assistant_locales) : {
              LocaleId = id
              BotAliasLocaleSetting = {
                Enabled = true
                CodeHookSpecification = {
                  LambdaCodeHook = {
                    CodeHookInterfaceVersion = "1.0"
                    LambdaArn                = aws_lambda_function.assistant.arn
                  }
                }
              }
            }
          ]
        }
      }

      ConnectAssociation = {
        Type = "AWS::Connect::IntegrationAssociation"
        Properties = {
          InstanceId      = aws_connect_instance.this.arn
          IntegrationType = "LEX_BOT"
          IntegrationArn  = { "Fn::GetAtt" = ["Alias", "Arn"] }
        }
      }
    }

    Outputs = {
      AliasArn = { Value = { "Fn::GetAtt" = ["Alias", "Arn"] } }
    }
  }

  assistant_bot_alias_arn = aws_cloudformation_stack.assistant_bot.outputs["AliasArn"]
}

data "aws_iam_policy_document" "assistant_lex_assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["lexv2.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.assistant.account_id]
    }
  }
}

data "aws_iam_policy_document" "assistant_lex" {
  statement {
    # Neither action supports limiting it to a resource.
    actions   = ["polly:SynthesizeSpeech", "comprehend:DetectSentiment"]
    resources = ["*"]
  }
}

resource "aws_iam_role" "assistant_lex" {
  name               = "crunch-assistant-lex"
  assume_role_policy = data.aws_iam_policy_document.assistant_lex_assume.json
}

resource "aws_iam_role_policy" "assistant_lex" {
  name   = "speech-and-sentiment"
  role   = aws_iam_role.assistant_lex.id
  policy = data.aws_iam_policy_document.assistant_lex.json
}

resource "aws_cloudformation_stack" "assistant_bot" {
  name          = "crunch-assistant-bot"
  template_body = jsonencode(local.assistant_bot_template)

  timeouts {
    create = "30m"
    update = "30m"
  }

  depends_on = [aws_iam_role_policy.assistant_lex]
}
