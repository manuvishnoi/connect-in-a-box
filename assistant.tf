# The AI voice assistant for the Crunch Co. demo: a Lex bot in English and
# Spanish, the Lambda function that decides what it says, and the flow module
# that runs it on a call. How it behaves is described in docs/assistant.md.
#
# It uses the functions and recall data from customer_functions.tf and
# customer_data.tf.

data "aws_caller_identity" "assistant" {}

data "archive_file" "assistant" {
  type        = "zip"
  source_dir  = "${path.module}/assistant/lambda"
  output_path = "${path.module}/.terraform/assistant.zip"
  excludes    = ["__pycache__/**"]
}

locals {
  assistant_backend_arns = {
    CUSTOMER_LOOKUP_ARN = aws_lambda_function.crunch_customer_lookup.arn
    ORDER_STATUS_ARN    = aws_lambda_function.crunch_order_status.arn
    CREATE_CASE_ARN     = aws_lambda_function.crunch_create_case.arn
  }
}

# Lambda function that Lex calls on every turn

data "aws_iam_policy_document" "assistant_lambda_assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

data "aws_iam_policy_document" "assistant_lambda" {
  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.assistant.arn}:*"]
  }

  statement {
    actions   = ["lambda:InvokeFunction"]
    resources = values(local.assistant_backend_arns)
  }
}

resource "aws_cloudwatch_log_group" "assistant" {
  name              = "/aws/lambda/crunch-assistant"
  retention_in_days = 14
}

resource "aws_iam_role" "assistant_lambda" {
  name               = "crunch-assistant-lambda"
  assume_role_policy = data.aws_iam_policy_document.assistant_lambda_assume.json
}

resource "aws_iam_role_policy" "assistant_lambda" {
  name   = "access"
  role   = aws_iam_role.assistant_lambda.id
  policy = data.aws_iam_policy_document.assistant_lambda.json
}

resource "aws_lambda_function" "assistant" {
  function_name    = "crunch-assistant"
  description      = "Decides what CrunchAssistant says and when a person takes over"
  handler          = "handler.lambda_handler"
  role             = aws_iam_role.assistant_lambda.arn
  filename         = data.archive_file.assistant.output_path
  source_code_hash = data.archive_file.assistant.output_base64sha256
  architectures    = ["arm64"]
  runtime          = "python3.14"
  timeout          = 15
  memory_size      = 512

  environment {
    variables = merge(local.assistant_backend_arns, {
      RECALLED_BATCHES = jsonencode(local.crunch_batches)
    })
  }

  depends_on = [aws_cloudwatch_log_group.assistant, aws_iam_role_policy.assistant_lambda]
}

resource "aws_lambda_permission" "assistant_lex" {
  statement_id   = "AllowCrunchAssistantBot"
  action         = "lambda:InvokeFunction"
  function_name  = aws_lambda_function.assistant.function_name
  principal      = "lexv2.amazonaws.com"
  source_arn     = local.assistant_bot_alias_arn
  source_account = data.aws_caller_identity.assistant.account_id
}

# Flow module that the main flow calls

locals {
  assistant_voices = {
    en = {
      locale   = "en-US"
      voice    = local.assistant_locales.en_US.voice
      question = "How can I help you today? You can ask about an order, buy some snacks, or tell me you're calling about the recall."
      retry    = "Sorry, I missed that. How can I help you today?"
    }
    es = {
      locale   = "es-US"
      voice    = local.assistant_locales.es_US.voice
      question = "¿En qué le puedo ayudar hoy? Puede preguntar por un pedido, comprar productos, o decirme que llama por el retiro del producto."
      retry    = "Disculpe, no le escuché. ¿En qué le puedo ayudar hoy?"
    }
  }

  # What the bot gets to know about the call. The keys that start with
  # x-amz-lex tune how long Lex listens, so callers have time to read out a
  # number, and end keypad entry at the last digit.
  assistant_session_attributes = {
    customerId    = "$.Attributes.customerId"
    callContactId = "$.ContactId"
    phone         = "$.CustomerEndpoint.Address"

    "x-amz-lex:audio:start-timeout-ms:*:*"                    = "5000"
    "x-amz-lex:audio:end-timeout-ms:OrderStatus:OrderNumber"  = "1500"
    "x-amz-lex:audio:end-timeout-ms:OrderStatus:PostalCode"   = "1500"
    "x-amz-lex:audio:end-timeout-ms:RecallReport:BatchCode"   = "1500"
    "x-amz-lex:audio:start-timeout-ms:RecallReport:BatchCode" = "10000"
    "x-amz-lex:dtmf:max-length:OrderStatus:OrderNumber"       = "5"
    "x-amz-lex:dtmf:max-length:OrderStatus:PostalCode"        = "5"
    "x-amz-lex:dtmf:max-length:RecallReport:BatchCode"        = "4"
  }

  # The same steps for each language: set the voice, ask, and ask once more if
  # Lex hears nothing or fails.
  assistant_language_actions = flatten([
    for language, settings in local.assistant_voices : [
      {
        Identifier = "voice-${language}"
        Type       = "UpdateContactTextToSpeechVoice"
        Parameters = {
          TextToSpeechVoice  = settings.voice
          TextToSpeechEngine = "neural"
          TextToSpeechStyle  = "None"
        }
        Transitions = {
          NextAction = "language-${language}"
          Errors     = [{ ErrorType = "NoMatchingError", NextAction = "language-${language}" }]
          Conditions = []
        }
      },
      {
        # Lex picks the bot's locale from this.
        Identifier = "language-${language}"
        Type       = "UpdateContactData"
        Parameters = { LanguageCode = settings.locale, TargetContact = "Current" }
        Transitions = {
          NextAction = "ask-${language}"
          Errors     = [{ ErrorType = "NoMatchingError", NextAction = "end" }]
          Conditions = []
        }
      },
      [for step, next in { ask = "retry-${language}", retry = "end" } : {
        Identifier             = "${step}-${language}"
        Type                   = "ConnectParticipantWithLexBot"
        Parameters = {
          Text                 = step == "ask" ? settings.question : settings.retry
          LexV2Bot             = { AliasArn = local.assistant_bot_alias_arn }
          LexSessionAttributes = local.assistant_session_attributes
        }
        Transitions = {
          NextAction = "save-result"
          Errors = [
            { ErrorType = "NoMatchingCondition", NextAction = "save-result" },
            { ErrorType = "InputTimeLimitExceeded", NextAction = next },
            { ErrorType = "NoMatchingError", NextAction = next },
          ]
          Conditions = []
        }
      }],
    ]
  ])

  assistant_actions = concat(
    [{
      Identifier = "check-language"
      Type       = "Compare"
      Parameters = { ComparisonValue = "$.Attributes.language" }
      Transitions = {
        NextAction = "voice-en"
        Errors     = [{ ErrorType = "NoMatchingCondition", NextAction = "voice-en" }]
        Conditions = [{
          NextAction = "voice-es"
          Condition  = { Operator = "Equals", Operands = ["es"] }
        }]
      }
    }],
    local.assistant_language_actions,
    [
      {
        # The main flow set all of these before, so a failed bot leaves intent
        # as "none" and the main flow offers its keypad menu.
        Identifier = "save-result"
        Type       = "UpdateContactAttributes"
        Parameters = {
          TargetContact = "Current"
          Attributes = {
            for name in ["intent", "urgency", "illness", "assistantOutcome", "assistantSummary", "orderId", "batchId", "caseId"] :
            name => "$.Lex.SessionAttributes.${name}"
          }
        }
        Transitions = {
          NextAction = "end"
          Errors     = [{ ErrorType = "NoMatchingError", NextAction = "end" }]
          Conditions = []
        }
      },
      {
        Identifier  = "end"
        Type        = "EndFlowModuleExecution"
        Parameters  = {}
        Transitions = {}
      },
    ]
  )
}

resource "aws_connect_contact_flow_module" "assistant" {
  instance_id = aws_connect_instance.this.id
  name        = "Crunch Assistant"
  description = "Runs CrunchAssistant, then sets intent, urgency, illness, and assistantOutcome"

  content = jsonencode({
    Version     = "2019-10-30"
    StartAction = "check-language"
    Metadata = {
      entryPointPosition = { x = 20, y = 20 }
      ActionMetadata = {
        for index, action in local.assistant_actions :
        action.Identifier => { position = { x = 200 + 260 * (index % 5), y = 40 + 260 * floor(index / 5) } }
      }
    }
    Actions = local.assistant_actions
  })

  depends_on = [aws_lambda_permission.assistant_lex]
}

output "assistant_flow_module_id" {
  description = "ID of the flow module that runs the AI voice assistant."
  value       = aws_connect_contact_flow_module.assistant.contact_flow_module_id
}

output "assistant_bot_alias_arn" {
  description = "ARN of the live alias of the CrunchAssistant Lex bot."
  value       = local.assistant_bot_alias_arn
}
