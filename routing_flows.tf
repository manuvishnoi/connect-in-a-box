# Call flows for the Crunch Co. demo.
#
#   Crunch Main Inbound      recognize the caller, pick a language, find out what they need
#     -> Crunch Route Call   open a recall case, choose queue and priority, offer a callback when busy
#       -> Crunch In Queue   hold messages, a callback offer every 45 seconds, a longest wait
#   Crunch Agent Whisper     tells the agent who is calling before they are connected
#   Crunch Callback Whisper  what customers hear first when Crunch Co. calls them
#
# modules/flow-json turns the rows below into Amazon Connect flow language.

locals {
  routing_languages = {
    en = { voice = "Joanna", code = "en-US", queue = "" }
    es = { voice = "Lupe", code = "es-US", queue = "_es" }
  }

  routing_say = {
    en = {
      notice       = "This call may be recorded to help us improve."
      menu         = "For the status of an order, press 1. To place a new order, press 2. For help with something else, press 3. If you are calling about our snack recall, press 4."
      menu_again   = "Sorry, I didn't get that."
      sick         = "Please stop eating the recalled snack. If anyone has felt sick after eating it, press 1. Otherwise, press 2."
      goodbye      = "Goodbye."
      busy         = "Everyone is helping other customers right now. To keep your place in line and get a call back, press 1. To stay on the line, press 2."
      number       = "We'll call the number you're calling from. If that's right, press 1. To use a different number, press 2."
      number_enter = "Enter your ten digit phone number, starting with the area code."
      number_again = "Sorry, that number didn't work."
      callback_ok  = "You're all set. We'll call you back as soon as someone is free. Goodbye."
      callback_bad = "Sorry, we couldn't set up your callback. Please try calling us again a little later. Goodbye."
      problem      = "Sorry, something went wrong on our side. Please call us again in a few minutes."
      hold_hello   = "Thanks for waiting. Your call is in line, and we'll be with you as soon as we can."
      hold_facts = [
        "Here's one for the break room. Potato chips are thin because that's what makes them snap. The crunch really is the point.",
        "If you're calling about the recall, it helps to have the bag nearby. The batch code is printed next to the best by date.",
      ]
      hold_recall = [
        "While you wait, please don't eat the recalled snack, and don't give it to anyone else.",
        "Please keep the bag, even if it's open. The batch code is printed next to the best by date, and we may ask you for it.",
        "If someone is having trouble breathing or feels very ill, hang up and call 9 1 1 now.",
      ]
      hold_offer = "Would you rather get a call back? You'll keep your place in line. Press 1 for a callback, or stay on the line."
      hold_end   = "Thank you for your patience. You've waited long enough, so we'll call you back instead."
      calling    = "Hello, this is Crunch Co. calling. This call may be recorded. One moment while I connect you."
    }
    es = {
      notice       = "Esta llamada puede ser grabada para ayudarnos a mejorar."
      menu         = "Para saber el estado de un pedido, oprima 1. Para hacer un pedido nuevo, oprima 2. Si necesita ayuda con otra cosa, oprima 3. Si llama por el retiro de nuestros productos, oprima 4."
      menu_again   = "Disculpe, no entendí."
      sick         = "Por favor, deje de comer el producto retirado. Si alguien se ha sentido mal después de comerlo, oprima 1. Si no, oprima 2."
      goodbye      = "Hasta luego."
      busy         = "En este momento todos están atendiendo a otros clientes. Para conservar su lugar en la fila y recibir una llamada, oprima 1. Para seguir en la línea, oprima 2."
      number       = "Le llamaremos al número desde el que nos llama. Si es correcto, oprima 1. Para usar otro número, oprima 2."
      number_enter = "Marque su número de teléfono de diez dígitos, empezando por el código de área."
      number_again = "Disculpe, ese número no funcionó."
      callback_ok  = "Listo. Le llamaremos en cuanto alguien esté disponible. Hasta luego."
      callback_bad = "Disculpe, no pudimos programar su llamada. Por favor, llámenos de nuevo un poco más tarde. Hasta luego."
      problem      = "Disculpe, tuvimos un problema. Por favor, llámenos de nuevo en unos minutos."
      hold_hello   = "Gracias por esperar. Su llamada está en la fila y le atenderemos lo antes posible."
      hold_facts = [
        "Un dato curioso. Las papas fritas son delgadas para que truenen al morderlas. Lo crujiente es lo más importante.",
        "Si llama por el retiro, tenga la bolsa a la mano. El código del lote está junto a la fecha de caducidad.",
      ]
      hold_recall = [
        "Mientras espera, por favor no coma el producto retirado ni se lo dé a nadie más.",
        "Guarde la bolsa, aunque esté abierta. El código del lote está junto a la fecha de caducidad, y es posible que se lo pidamos.",
        "Si alguien tiene dificultad para respirar o se siente muy mal, cuelgue y llame al 9 1 1 ahora mismo.",
      ]
      hold_offer = "¿Prefiere que le llamemos? Conservará su lugar en la fila. Oprima 1 para recibir una llamada, o siga en la línea."
      hold_end   = "Gracias por su paciencia. Ya esperó bastante, así que mejor le llamamos nosotros."
      calling    = "Hola, le llamamos de Crunch Co. Esta llamada puede ser grabada. Un momento, le comunico."
    }
  }

  # The supervisor view needs this on every new call. Contact Lens
  # works out which of the two languages is being spoken.
  routing_recording = {
    VoiceBehavior = {
      VoiceRecordingBehavior = {
        RecordedParticipants = ["Agent", "Customer"]
        IVRRecordingBehavior = "Enabled"
      }
      VoiceAnalyticsBehavior = {
        Enabled                = "True"
        AnalyticsLanguages     = ["en-US", "es-US"]
        AnalyticsModes         = ["RealTime"]
        SentimentConfiguration = { Enabled = "True" }
      }
    }
  }

  # Which queue a caller lands in and how far forward. Lower numbers are
  # answered first, and Amazon Connect gives everyone else 5.
  routing_priorities = {
    recall_sick = { topic = "recall", priority = "1" }
    recall      = { topic = "recall", priority = "2" }
    platinum    = { topic = "vip", priority = "2" }
    gold        = { topic = "vip", priority = "3" }
    support     = { topic = "support", priority = "5" }
    orders      = { topic = "orders", priority = "5" }
  }

  routing_menu_choices = {
    "1" = "order_status"
    "2" = "new_order"
    "3" = "support"
    "4" = "recall"
  }
}

# ---------------------------------------------------------------------------
# Crunch Main Inbound
# ---------------------------------------------------------------------------

module "routing_main_json" {
  source = "./modules/flow-json"

  start = "log"
  rows = concat(
    [
      concat(
        [
          {
            id     = "log"
            type   = "UpdateFlowLoggingBehavior"
            params = { FlowLoggingBehavior = var.routing_flow_logs ? "Enabled" : "Disabled" }
            next   = "defaults"
          },
          {
            id   = "defaults"
            type = "UpdateContactAttributes"
            params = {
              TargetContact = "Current"
              Attributes = {
                callContactId    = "$.ContactId"
                customerName     = "Unknown caller"
                vipTier          = "none"
                language         = "en"
                intent           = "none"
                urgency          = "normal"
                illness          = "none"
                sentiment        = "neutral"
                caseId           = "none"
                orderId          = "none"
                batchId          = "none"
                assistantOutcome = "none"
                assistantSummary = "Used the keypad menu."
              }
            }
            next   = local.routing_links.customer_lookup_arn == null ? "welcome_voice" : "lookup"
            errors = { NoMatchingError = local.routing_links.customer_lookup_arn == null ? "welcome_voice" : "lookup" }
          },
        ],
        [
          {
            enabled = local.routing_links.customer_lookup_arn != null
            id      = "lookup"
            type    = "InvokeLambdaFunction"
            params = {
              LambdaFunctionARN          = local.routing_links.customer_lookup_arn
              InvocationTimeLimitSeconds = "8"
              InvocationType             = "SYNCHRONOUS"
              ResponseValidation         = { ResponseType = "STRING_MAP" }
            }
            next   = "found"
            errors = { NoMatchingError = "welcome_voice" }
          },
          {
            enabled = local.routing_links.customer_lookup_arn != null
            id      = "found"
            type    = "Compare"
            params  = { ComparisonValue = "$.External.found" }
            next    = "welcome_voice"
            when    = [{ is = "true", next = "save_customer" }]
            errors  = { NoMatchingCondition = "welcome_voice" }
          },
          {
            enabled = local.routing_links.customer_lookup_arn != null
            id      = "save_customer"
            type    = "UpdateContactAttributes"
            params = {
              TargetContact = "Current"
              Attributes = {
                for key in ["customerId", "customerName", "vipTier", "language"] : key => "$.External.${key}"
              }
            }
            next   = "known_language"
            errors = { NoMatchingError = "welcome_voice" }
          },
          {
            enabled = local.routing_links.customer_lookup_arn != null
            id      = "known_language"
            type    = "Compare"
            params  = { ComparisonValue = "$.External.language" }
            next    = "en_known_voice"
            when    = [{ is = "es", next = "es_known_voice" }]
            errors  = { NoMatchingCondition = "en_known_voice" }
          },
        ]
      ),
      # Callers we don't recognize are greeted in English, then hear the
      # recording notice and the language choice in Spanish. The English notice
      # follows, so they hear it in both languages before recording starts.
      [
        {
          id     = "welcome_voice"
          type   = "UpdateContactTextToSpeechVoice"
          params = { TextToSpeechVoice = "Joanna", TextToSpeechEngine = "neural" }
          next   = "welcome"
          errors = { NoMatchingError = "welcome" }
        },
        {
          id     = "welcome"
          type   = "MessageParticipant"
          params = { Text = "Thank you for calling Crunch Co., home of the loudest snacks in the aisle." }
          next   = "ask_language_voice"
          errors = { NoMatchingError = "ask_language_voice" }
        },
        {
          id     = "ask_language_voice"
          type   = "UpdateContactTextToSpeechVoice"
          params = { TextToSpeechVoice = "Lupe", TextToSpeechEngine = "neural" }
          next   = "ask_language"
          errors = { NoMatchingError = "ask_language" }
        },
        {
          id     = "ask_language"
          type   = "GetParticipantInput"
          params = { Text = "Esta llamada puede ser grabada. Para continuar en español, oprima 2.", InputTimeLimitSeconds = "3", StoreInput = "False" }
          next   = "en_voice"
          when   = [{ is = "2", next = "choose_spanish" }]
          errors = { InputTimeLimitExceeded = "en_voice", NoMatchingCondition = "en_voice", NoMatchingError = "en_voice" }
        },
        {
          id     = "choose_spanish"
          type   = "UpdateContactAttributes"
          params = { TargetContact = "Current", Attributes = { language = "es" } }
          next   = "es_voice"
          errors = { NoMatchingError = "es_voice" }
        },
      ],
      [
        {
          id     = "to_routing"
          type   = "TransferToFlow"
          params = { ContactFlowId = aws_connect_contact_flow.routing_route.arn }
          next   = "failed"
          errors = { NoMatchingError = "failed" }
        },
        {
          id     = "failed"
          type   = "MessageParticipant"
          params = { Text = local.routing_say.en.problem }
          next   = "hang_up"
          errors = { NoMatchingError = "hang_up" }
        },
        { id = "hang_up", type = "DisconnectParticipant" },
      ],
    ],
    flatten([
      for lang, about in local.routing_languages : [
        # Wrapped in objects so that flatten keeps the rows apart.
        {
          row = concat(
            [
              {
                enabled = local.routing_links.customer_lookup_arn != null
                id      = "${lang}_known_voice"
                type    = "UpdateContactTextToSpeechVoice"
                params  = { TextToSpeechVoice = about.voice, TextToSpeechEngine = "neural" }
                next    = "${lang}_known_greeting"
                errors  = { NoMatchingError = "${lang}_known_greeting" }
              },
              {
                enabled = local.routing_links.customer_lookup_arn != null
                id      = "${lang}_known_greeting"
                type    = "MessageParticipant"
                params  = { Text = "$.External.greeting" }
                next    = "${lang}_data"
                errors  = { NoMatchingError = "${lang}_data" }
              },
            ],
            [
              {
                id     = "${lang}_voice"
                type   = "UpdateContactTextToSpeechVoice"
                params = { TextToSpeechVoice = about.voice, TextToSpeechEngine = "neural" }
                next   = "${lang}_data"
                errors = { NoMatchingError = "${lang}_data" }
              },
              {
                id     = "${lang}_data"
                type   = "UpdateContactData"
                params = { LanguageCode = about.code, TargetContact = "Current" }
                next   = "${lang}_notice"
                errors = { NoMatchingError = "${lang}_notice" }
              },
              {
                id     = "${lang}_notice"
                type   = "MessageParticipant"
                params = { Text = local.routing_say[lang].notice }
                next   = "${lang}_record"
                errors = { NoMatchingError = "${lang}_record" }
              },
              {
                # After the notice, so nobody is recorded before being told, and
                # before the assistant, so that its part is analyzed too.
                id     = "${lang}_record"
                type   = "UpdateContactRecordingAndAnalyticsBehavior"
                params = local.routing_recording
                next   = local.routing_links.assistant_module_id == null ? "${lang}_menu" : "${lang}_assistant"
                errors = { NoMatchingError = local.routing_links.assistant_module_id == null ? "${lang}_menu" : "${lang}_assistant", ChannelMismatch = local.routing_links.assistant_module_id == null ? "${lang}_menu" : "${lang}_assistant" }
              },
            ],
            [
              {
                enabled = local.routing_links.assistant_module_id != null
                id      = "${lang}_assistant"
                type    = "InvokeFlowModule"
                params  = { FlowModuleId = local.routing_links.assistant_module_id }
                next    = "${lang}_outcome"
                errors  = { NoMatchingError = "${lang}_menu" }
              },
              {
                enabled = local.routing_links.assistant_module_id != null
                id      = "${lang}_outcome"
                type    = "Compare"
                params  = { ComparisonValue = "$.Attributes.assistantOutcome" }
                next    = "${lang}_understood"
                when    = [{ is = "resolved", next = "goodbye_language" }]
                errors  = { NoMatchingCondition = "${lang}_understood" }
              },
              {
                enabled = local.routing_links.assistant_module_id != null
                id      = "${lang}_understood"
                type    = "Compare"
                params  = { ComparisonValue = "$.Attributes.intent" }
                next    = "${lang}_menu"
                when    = [for intent in values(local.routing_menu_choices) : { is = intent, next = "to_routing" }]
                errors  = { NoMatchingCondition = "${lang}_menu" }
              },
            ]
          )
        },
        # Keypad menu, for when the assistant is missing, breaks, or gives up.
        {
          row = concat(
            [
              {
                id     = "${lang}_menu"
                type   = "GetParticipantInput"
                params = { Text = local.routing_say[lang].menu, InputTimeLimitSeconds = "6", StoreInput = "False" }
                next   = "${lang}_menu_tries"
                when   = [for digit, intent in local.routing_menu_choices : { is = digit, next = "${lang}_pick_${intent}" }]
                errors = {
                  InputTimeLimitExceeded = "${lang}_menu_tries"
                  NoMatchingCondition    = "${lang}_menu_tries"
                  NoMatchingError        = "${lang}_pick_support"
                }
              },
              {
                id     = "${lang}_menu_tries"
                type   = "Loop"
                params = { LoopCount = "2" }
                next   = "${lang}_pick_support"
                when = [
                  { is = "ContinueLooping", next = "${lang}_menu_again" },
                  { is = "DoneLooping", next = "${lang}_pick_support" },
                ]
              },
              {
                id     = "${lang}_menu_again"
                type   = "MessageParticipant"
                params = { Text = local.routing_say[lang].menu_again }
                next   = "${lang}_menu"
                errors = { NoMatchingError = "${lang}_menu" }
              },
            ],
            [
              for intent in values(local.routing_menu_choices) : {
                id     = "${lang}_pick_${intent}"
                type   = "UpdateContactAttributes"
                params = { TargetContact = "Current", Attributes = { intent = intent } }
                next   = intent == "recall" ? "${lang}_sick" : "to_routing"
                errors = { NoMatchingError = intent == "recall" ? "${lang}_sick" : "to_routing" }
              }
            ],
            [
              {
                id     = "${lang}_sick"
                type   = "GetParticipantInput"
                params = { Text = local.routing_say[lang].sick, InputTimeLimitSeconds = "6", StoreInput = "False" }
                next   = "${lang}_sick_unsure"
                when = [
                  { is = "1", next = "${lang}_sick_yes" },
                  { is = "2", next = "${lang}_sick_no" },
                ]
                # No clear answer to a health question counts as unsure.
                errors = { InputTimeLimitExceeded = "${lang}_sick_unsure", NoMatchingCondition = "${lang}_sick_unsure", NoMatchingError = "${lang}_sick_unsure" }
              },
            ],
            [
              for answer, urgency in { yes = "high", unsure = "high", no = "normal" } : {
                id                         = "${lang}_sick_${answer}"
                type                       = "UpdateContactAttributes"
                params                     = { TargetContact = "Current", Attributes = { illness = answer, urgency = urgency } }
                next                       = "to_routing"
                errors                     = { NoMatchingError = "to_routing" }
              }
            ]
          )
        },
      ]
    ])[*].row,
    # The assistant has thanked the caller, so only say goodbye. It can change the
    # language, so look at that again first.
    [concat(
      [
        {
          enabled = local.routing_links.assistant_module_id != null
          id      = "goodbye_language"
          type    = "Compare"
          params  = { ComparisonValue = "$.Attributes.language" }
          next    = "en_goodbye_voice"
          when    = [{ is = "es", next = "es_goodbye_voice" }]
          errors  = { NoMatchingCondition = "en_goodbye_voice" }
        },
      ],
      flatten([
        for lang, about in local.routing_languages : [
          {
            enabled = local.routing_links.assistant_module_id != null
            id      = "${lang}_goodbye_voice"
            type    = "UpdateContactTextToSpeechVoice"
            params  = { TextToSpeechVoice = about.voice, TextToSpeechEngine = "neural" }
            next    = "${lang}_goodbye"
            errors  = { NoMatchingError = "${lang}_goodbye" }
          },
          {
            enabled = local.routing_links.assistant_module_id != null
            id      = "${lang}_goodbye"
            type    = "MessageParticipant"
            params  = { Text = local.routing_say[lang].goodbye }
            next    = "hang_up"
            errors  = { NoMatchingError = "hang_up" }
          },
        ]
      ])
    )]
  )
}

resource "aws_connect_contact_flow" "routing_main" {
  instance_id = aws_connect_instance.this.id
  name        = "Crunch Main Inbound"
  description = "Answers every call. Recognizes the caller, picks a language, and finds out what they need."
  type        = "CONTACT_FLOW"
  content     = module.routing_main_json.json
}

# ---------------------------------------------------------------------------
# Crunch Route Call
# ---------------------------------------------------------------------------

module "routing_route_json" {
  source = "./modules/flow-json"

  start = "hook_queue"
  rows = concat(
    [
      concat(
        [
          {
            id     = "hook_queue"
            type   = "UpdateContactEventHooks"
            params = { EventHooks = { CustomerQueue = aws_connect_contact_flow.routing_in_queue.arn } }
            next   = "hook_whisper"
            errors = { NoMatchingError = "hook_whisper" }
          },
          {
            id     = "hook_whisper"
            type   = "UpdateContactEventHooks"
            params = { EventHooks = { AgentWhisper = aws_connect_contact_flow.routing_agent_whisper.arn } }
            next   = local.routing_links.agent_screen_arn == null ? "language" : "hook_screen"
            errors = { NoMatchingError = local.routing_links.agent_screen_arn == null ? "language" : "hook_screen" }
          },
        ],
        [{
          enabled = local.routing_links.agent_screen_arn != null
          id      = "hook_screen"
          type    = "UpdateContactEventHooks"
          params  = { EventHooks = { DefaultAgentUI = local.routing_links.agent_screen_arn } }
          next    = "language"
          errors  = { NoMatchingError = "language" }
        }],
        [
          {
            id     = "language"
            type   = "Compare"
            params = { ComparisonValue = "$.Attributes.language" }
            next   = "en_voice"
            when   = [{ is = "es", next = "es_voice" }]
            errors = { NoMatchingCondition = "en_voice" }
          },
          { id = "hang_up", type = "DisconnectParticipant" },
        ]
      ),
    ],
    flatten([
      for lang, about in local.routing_languages : [
        # What is the call about, and who is it from?
        {
          row = concat(
            [
              {
                id     = "${lang}_voice"
                type   = "UpdateContactTextToSpeechVoice"
                params = { TextToSpeechVoice = about.voice, TextToSpeechEngine = "neural" }
                next   = "${lang}_intent"
                errors = { NoMatchingError = "${lang}_intent" }
              },
              {
                id     = "${lang}_intent"
                type   = "Compare"
                params = { ComparisonValue = "$.Attributes.intent" }
                next   = "${lang}_vip"
                # The recall comes before VIP status: safety first.
                when   = [{ is = "recall", next = local.routing_links.create_case_arn == null ? "${lang}_illness" : "${lang}_has_case" }]
                errors = { NoMatchingCondition = "${lang}_vip" }
              },
            ],
            [
              {
                enabled = local.routing_links.create_case_arn != null
                id      = "${lang}_has_case"
                type    = "Compare"
                params  = { ComparisonValue = "$.Attributes.caseId" }
                next    = "${lang}_open_case"
                when    = [{ op = "TextStartsWith", is = "CASE-", next = "${lang}_illness" }]
                errors  = { NoMatchingCondition = "${lang}_open_case" }
              },
              {
                enabled = local.routing_links.create_case_arn != null
                id      = "${lang}_open_case"
                type    = "InvokeLambdaFunction"
                params = {
                  LambdaFunctionARN          = local.routing_links.create_case_arn
                  InvocationTimeLimitSeconds = "8"
                  InvocationType             = "SYNCHRONOUS"
                  ResponseValidation         = { ResponseType = "STRING_MAP" }
                  LambdaInvocationAttributes = {
                    intent   = "recall"
                    urgency  = "$.Attributes.urgency"
                    illness  = "$.Attributes.illness"
                    language = "$.Attributes.language"
                    summary  = "$.Attributes.assistantSummary"
                    # A high severity batch makes the case, and so the call, urgent.
                    orderId = "$.Attributes.orderId"
                    batchId = "$.Attributes.batchId"
                  }
                }
                next   = "${lang}_say_case"
                errors = { NoMatchingError = "${lang}_illness" }
              },
              {
                enabled = local.routing_links.create_case_arn != null
                id      = "${lang}_say_case"
                type    = "MessageParticipant"
                params  = { Text = "$.External.spokenSummary" }
                next    = "${lang}_save_case"
                errors  = { NoMatchingError = "${lang}_save_case" }
              },
              {
                enabled = local.routing_links.create_case_arn != null
                id      = "${lang}_save_case"
                type    = "UpdateContactAttributes"
                params = {
                  TargetContact = "Current"
                  Attributes    = { caseId = "$.External.caseId", urgency = "$.External.urgency" }
                }
                next   = "${lang}_illness"
                errors = { NoMatchingError = "${lang}_illness" }
              },
            ],
            [
              {
                id     = "${lang}_illness"
                type   = "Compare"
                params = { ComparisonValue = "$.Attributes.illness" }
                next   = "${lang}_priority_recall"
                # Being sick is what puts a caller first. Urgency is not enough,
                # because every case about a high severity batch is urgent.
                when = [
                  { is = "yes", next = "${lang}_priority_recall_sick" },
                  { is = "unsure", next = "${lang}_priority_recall_sick" },
                ]
                errors = { NoMatchingCondition = "${lang}_priority_recall" }
              },
              {
                id     = "${lang}_vip"
                type   = "Compare"
                params = { ComparisonValue = "$.Attributes.vipTier" }
                next   = "${lang}_topic"
                when = [
                  { is = "platinum", next = "${lang}_priority_platinum" },
                  { is = "gold", next = "${lang}_priority_gold" },
                ]
                errors = { NoMatchingCondition = "${lang}_topic" }
              },
              {
                id     = "${lang}_topic"
                type   = "Compare"
                params = { ComparisonValue = "$.Attributes.intent" }
                next   = "${lang}_priority_support"
                when = [
                  { is = "order_status", next = "${lang}_priority_orders" },
                  { is = "new_order", next = "${lang}_priority_orders" },
                ]
                errors = { NoMatchingCondition = "${lang}_priority_support" }
              },
            ]
          )
        },
        # Priority, then queue, for each kind of caller.
        {
          row = flatten([
            for kind, route in local.routing_priorities : [
              {
                id     = "${lang}_priority_${kind}"
                type   = "UpdateContactRoutingBehavior"
                params = { QueuePriority = route.priority }
                next   = "${lang}_queue_${kind}"
                errors = {}
              },
              {
                id     = "${lang}_queue_${kind}"
                type   = "UpdateContactTargetQueue"
                params = { QueueId = aws_connect_queue.routing["${route.topic}${about.queue}"].arn }
                next   = "${lang}_staffed"
                errors = { NoMatchingError = "${lang}_problem" }
              },
            ]
          ])
        },
        # Is anyone there, and how long is the line?
        {
          row = [
            {
              id     = "${lang}_staffed"
              type   = "CheckMetricData"
              params = { MetricType = "NumberOfAgentsStaffed" }
              next   = "${lang}_busy"
              when   = [{ op = "NumberGreaterThan", is = "0", next = "${lang}_line" }]
              errors = { NoMatchingError = "${lang}_line" }
            },
            {
              id     = "${lang}_line"
              type   = "CheckMetricData"
              params = { MetricType = "NumberOfContactsInQueue" }
              next   = "${lang}_transfer"
              when   = [{ op = "NumberGreaterOrEqualTo", is = "3", next = "${lang}_busy" }]
              errors = { NoMatchingCondition = "${lang}_transfer", NoMatchingError = "${lang}_transfer" }
            },
            {
              id     = "${lang}_busy"
              type   = "GetParticipantInput"
              params = { Text = local.routing_say[lang].busy, InputTimeLimitSeconds = "5", StoreInput = "False" }
              next   = "${lang}_transfer"
              when   = [{ is = "1", next = "${lang}_number" }, { is = "2", next = "${lang}_transfer" }]
              errors = { InputTimeLimitExceeded = "${lang}_transfer", NoMatchingCondition = "${lang}_transfer", NoMatchingError = "${lang}_transfer" }
            },
            {
              id   = "${lang}_transfer"
              type = "TransferContactToQueue"
              next = "${lang}_problem"
              # A full queue is a busy one, so go straight to the callback.
              errors = { QueueAtCapacity = "${lang}_number", NoMatchingError = "${lang}_problem" }
            },
            {
              id     = "${lang}_problem"
              type   = "MessageParticipant"
              params = { Text = local.routing_say[lang].problem }
              next   = "hang_up"
              errors = { NoMatchingError = "hang_up" }
            },
          ]
        },
        # Callback, to the caller's own number or another one.
        {
          row = [
            {
              id     = "${lang}_number"
              type   = "GetParticipantInput"
              params = { Text = local.routing_say[lang].number, InputTimeLimitSeconds = "5", StoreInput = "False" }
              next   = "${lang}_number_same"
              when   = [{ is = "1", next = "${lang}_number_same" }, { is = "2", next = "${lang}_number_enter" }]
              errors = { InputTimeLimitExceeded = "${lang}_number_same", NoMatchingCondition = "${lang}_number_same", NoMatchingError = "${lang}_number_same" }
            },
            {
              id     = "${lang}_number_same"
              type   = "UpdateContactCallbackNumber"
              params = { CallbackNumber = "$.CustomerEndpoint.Address" }
              next   = "${lang}_callback"
              errors = { InvalidCallbackNumber = "${lang}_number_enter", CallbackNumberNotDialable = "${lang}_number_enter" }
            },
            {
              id   = "${lang}_number_enter"
              type = "GetParticipantInput"
              params = {
                Text                  = local.routing_say[lang].number_enter
                InputTimeLimitSeconds = "8"
                StoreInput            = "True"
                InputValidation       = { PhoneNumberValidation = { NumberFormat = "Local", CountryCode = "US" } }
              }
              next   = "${lang}_number_set"
              errors = { InputTimeLimitExceeded = "${lang}_number_tries", InvalidPhoneNumber = "${lang}_number_tries", NoMatchingError = "${lang}_number_tries" }
            },
            {
              id     = "${lang}_number_set"
              type   = "UpdateContactCallbackNumber"
              params = { CallbackNumber = "$.StoredCustomerInput" }
              next   = "${lang}_callback"
              errors = { InvalidCallbackNumber = "${lang}_number_tries", CallbackNumberNotDialable = "${lang}_number_tries" }
            },
            {
              id     = "${lang}_number_tries"
              type   = "Loop"
              params = { LoopCount = "2" }
              next   = "${lang}_callback_bad"
              when   = [{ is = "ContinueLooping", next = "${lang}_number_again" }, { is = "DoneLooping", next = "${lang}_callback_bad" }]
            },
            {
              id     = "${lang}_number_again"
              type   = "MessageParticipant"
              params = { Text = local.routing_say[lang].number_again }
              next   = "${lang}_number_enter"
              errors = { NoMatchingError = "${lang}_number_enter" }
            },
            {
              id     = "${lang}_callback"
              type   = "CreateCallbackContact"
              params = { InitialCallDelaySeconds = "10", MaximumConnectionAttempts = "3", RetryDelaySeconds = "600" }
              next   = "${lang}_callback_mark"
              errors = { NoMatchingError = "${lang}_callback_bad" }
            },
            {
              # Tells the supervisor view that this caller did not give up.
              id     = "${lang}_callback_mark"
              type   = "UpdateContactAttributes"
              params = { TargetContact = "Current", Attributes = { callbackRequested = "true" } }
              next   = "${lang}_callback_ok"
              errors = { NoMatchingError = "${lang}_callback_ok" }
            },
            {
              id     = "${lang}_callback_ok"
              type   = "MessageParticipant"
              params = { Text = local.routing_say[lang].callback_ok }
              next   = "hang_up"
              errors = { NoMatchingError = "hang_up" }
            },
            {
              id     = "${lang}_callback_bad"
              type   = "MessageParticipant"
              params = { Text = local.routing_say[lang].callback_bad }
              next   = "hang_up"
              errors = { NoMatchingError = "hang_up" }
            },
          ]
        },
      ]
    ])[*].row
  )
}

resource "aws_connect_contact_flow" "routing_route" {
  instance_id = aws_connect_instance.this.id
  name        = "Crunch Route Call"
  description = "Chooses the queue and priority, and offers a callback when the queue is busy."
  type        = "CONTACT_FLOW"
  content     = module.routing_route_json.json
}

# ---------------------------------------------------------------------------
# Crunch In Queue
# ---------------------------------------------------------------------------

data "aws_connect_prompt" "routing_hold_music" {
  count = var.routing_hold_music == null ? 0 : 1

  instance_id = aws_connect_instance.this.id
  name        = var.routing_hold_music
}

module "routing_in_queue_json" {
  source = "./modules/flow-json"

  start = "language"
  rows = concat(
    [[
      {
        id     = "language"
        type   = "Compare"
        params = { ComparisonValue = "$.Attributes.language" }
        next   = "en_hello"
        when   = [{ is = "es", next = "es_hello" }]
        errors = { NoMatchingCondition = "en_hello" }
      },
      { id = "hang_up", type = "DisconnectParticipant" },
    ]],
    [
      for lang, about in local.routing_languages : concat(
        [
          {
            id     = "${lang}_hello"
            type   = "MessageParticipant"
            params = { Text = local.routing_say[lang].hold_hello }
            next   = "${lang}_topic"
            errors = { NoMatchingError = "${lang}_topic" }
          },
          {
            id     = "${lang}_topic"
            type   = "Compare"
            params = { ComparisonValue = "$.Attributes.intent" }
            next   = "${lang}_hold"
            when   = [{ is = "recall", next = "${lang}_recall_hold" }]
            errors = { NoMatchingCondition = "${lang}_hold" }
          },
          {
            id   = "${lang}_hold"
            type = "MessageParticipantIteratively"
            params = {
              Messages = flatten([
                for fact in local.routing_say[lang].hold_facts : concat(
                  [for prompt in data.aws_connect_prompt.routing_hold_music : { PromptId = prompt.arn }],
                  [{ Text = fact }]
                )
              ])
              InterruptFrequencySeconds = "45"
            }
            next   = "${lang}_offer"
            when   = [{ is = "MessagesInterrupted", next = "${lang}_offer" }]
            errors = { NoMatchingError = "${lang}_offer" }
          },
          {
            # Safety advice only: no music and no jokes for recall callers.
            id   = "${lang}_recall_hold"
            type = "MessageParticipantIteratively"
            params = {
              Messages                  = [for advice in local.routing_say[lang].hold_recall : { SSML = "<speak>${advice}<break time=\"6s\"/></speak>" }]
              InterruptFrequencySeconds = "45"
            }
            next   = "${lang}_offer"
            when   = [{ is = "MessagesInterrupted", next = "${lang}_offer" }]
            errors = { NoMatchingError = "${lang}_offer" }
          },
        ],
        [
          {
            id     = "${lang}_offer"
            type   = "GetParticipantInput"
            params = { Text = local.routing_say[lang].hold_offer, InputTimeLimitSeconds = "4", StoreInput = "False" }
            next   = "${lang}_waited"
            when   = [{ is = "1", next = "${lang}_callback" }]
            errors = { InputTimeLimitExceeded = "${lang}_waited", NoMatchingCondition = "${lang}_waited", NoMatchingError = "${lang}_waited" }
          },
          {
            # Each round is about a minute, so this ends the wait after about 15.
            # It caps what one call can cost.
            id     = "${lang}_waited"
            type   = "Loop"
            params = { LoopCount = "14" }
            next   = "${lang}_hold_end"
            when   = [{ is = "ContinueLooping", next = "${lang}_topic" }, { is = "DoneLooping", next = "${lang}_hold_end" }]
          },
          {
            id     = "${lang}_hold_end"
            type   = "MessageParticipant"
            params = { Text = local.routing_say[lang].hold_end }
            next   = "${lang}_callback_end"
            errors = { NoMatchingError = "${lang}_callback_end" }
          },
          {
            id     = "${lang}_callback_bad"
            type   = "MessageParticipant"
            params = { Text = local.routing_say[lang].callback_bad }
            next   = "hang_up"
            errors = { NoMatchingError = "hang_up" }
          },
        ],
        # Both call back the number the customer is calling from. If that fails,
        # someone who asked for it keeps waiting, but the end of the wait is final.
        [
          for id, failed in { callback = "waited", callback_end = "callback_bad" } : {
            id                         = "${lang}_${id}"
            type                       = "CreateCallbackContact"
            params                     = { InitialCallDelaySeconds = "10", MaximumConnectionAttempts = "3", RetryDelaySeconds = "600" }
            next                       = "${lang}_callback_mark"
            errors                     = { NoMatchingError = "${lang}_${failed}" }
          }
        ],
        [
          {
            # Tells the supervisor view that this caller did not give up.
            id     = "${lang}_callback_mark"
            type   = "UpdateContactAttributes"
            params = { TargetContact = "Current", Attributes = { callbackRequested = "true" } }
            next   = "${lang}_callback_ok"
            errors = { NoMatchingError = "${lang}_callback_ok" }
          },
          {
            id     = "${lang}_callback_ok"
            type   = "MessageParticipant"
            params = { Text = local.routing_say[lang].callback_ok }
            next   = "hang_up"
            errors = { NoMatchingError = "hang_up" }
          },
        ]
      )
    ]
  )
}

resource "aws_connect_contact_flow" "routing_in_queue" {
  instance_id = aws_connect_instance.this.id
  name        = "Crunch In Queue"
  description = "What customers hear while they wait, with a callback offer every 45 seconds and a longest wait."
  type        = "CUSTOMER_QUEUE"
  content     = module.routing_in_queue_json.json
}

# ---------------------------------------------------------------------------
# Whispers
# ---------------------------------------------------------------------------

module "routing_agent_whisper_json" {
  source = "./modules/flow-json"

  start = "is_recall"
  rows = [
    [
      {
        id     = "is_recall"
        type   = "Compare"
        params = { ComparisonValue = "$.Attributes.intent" }
        next   = "is_vip"
        when   = [{ is = "recall", next = "is_sick" }]
        errors = { NoMatchingCondition = "is_vip" }
      },
      {
        id     = "is_sick"
        type   = "Compare"
        params = { ComparisonValue = "$.Attributes.illness" }
        next   = "say_recall"
        when   = [{ is = "yes", next = "say_sick" }, { is = "unsure", next = "say_sick" }]
        errors = { NoMatchingCondition = "say_recall" }
      },
      {
        id     = "is_vip"
        type   = "Compare"
        params = { ComparisonValue = "$.Attributes.vipTier" }
        next   = "say_caller"
        when   = [{ is = "platinum", next = "say_vip" }, { is = "gold", next = "say_vip" }]
        errors = { NoMatchingCondition = "say_caller" }
      },
      { id = "done", type = "EndFlowExecution" },
    ],
    [
      for id, text in {
        say_sick   = "Possible illness. Recall call. $.Attributes.customerName."
        say_recall = "Recall call. $.Attributes.customerName."
        say_vip    = "V I P, $.Attributes.vipTier. $.Attributes.customerName."
        say_caller = "$.Queue.Name. $.Attributes.customerName."
        } : {
        id     = id
        type   = "MessageParticipant"
        params = { Text = text }
        next   = "done"
        errors = { NoMatchingError = "done" }
      }
    ],
  ]
}

resource "aws_connect_contact_flow" "routing_agent_whisper" {
  instance_id = aws_connect_instance.this.id
  name        = "Crunch Agent Whisper"
  description = "Tells the agent who is calling and why, before they are connected."
  type        = "AGENT_WHISPER"
  content     = module.routing_agent_whisper_json.json
}

module "routing_callback_whisper_json" {
  source = "./modules/flow-json"

  start = "language"
  rows = concat(
    [[
      {
        id     = "language"
        type   = "Compare"
        params = { ComparisonValue = "$.Attributes.language" }
        next   = "en_voice"
        when   = [{ is = "es", next = "es_voice" }]
        errors = { NoMatchingCondition = "en_voice" }
      },
      {
        # A callback is a new contact, so recording has to be turned on again,
        # once the customer has been told.
        id     = "record"
        type   = "UpdateContactRecordingAndAnalyticsBehavior"
        params = local.routing_recording
        next   = "done"
        errors = { NoMatchingError = "done", ChannelMismatch = "done" }
      },
      { id = "done", type = "EndFlowExecution" },
    ]],
    [
      for lang, about in local.routing_languages : [
        {
          id     = "${lang}_voice"
          type   = "UpdateContactTextToSpeechVoice"
          params = { TextToSpeechVoice = about.voice, TextToSpeechEngine = "neural" }
          next   = "${lang}_hello"
          errors = { NoMatchingError = "${lang}_hello" }
        },
        {
          id     = "${lang}_hello"
          type   = "MessageParticipant"
          params = { Text = local.routing_say[lang].calling }
          next   = "record"
          errors = { NoMatchingError = "record" }
        },
      ]
    ]
  )
}

resource "aws_connect_contact_flow" "routing_callback_whisper" {
  instance_id = aws_connect_instance.this.id
  name        = "Crunch Callback Whisper"
  description = "Greets the customer in their language when Crunch Co. calls them."
  type        = "OUTBOUND_WHISPER"
  content     = module.routing_callback_whisper_json.json
}

# Amazon Connect may already have made this log group. If so, Terraform takes it
# over instead of failing because the name is in use.
locals {
  routing_log_group = "/aws/connect/${var.instance_alias}"
}

data "aws_cloudwatch_log_groups" "routing" {
  log_group_name_prefix = local.routing_log_group
}

import {
  for_each = toset([for name in data.aws_cloudwatch_log_groups.routing.log_group_names : name if name == local.routing_log_group])
  to       = aws_cloudwatch_log_group.routing
  id       = each.value
}

resource "aws_cloudwatch_log_group" "routing" {
  name              = local.routing_log_group
  retention_in_days = 14
}
