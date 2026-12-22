# Queues, the demo agent's routing profile, and the phone number for the Crunch
# Co. demo. The flows are in routing_flows.tf.

locals {
  # An agent takes contacts from the lowest priority number first.
  routing_topics = {
    recall  = { name = "Recall", description = "Customers with recalled snacks", priority = 1 }
    vip     = { name = "VIP", description = "Gold and platinum customers", priority = 2 }
    orders  = { name = "Orders", description = "Order status and new orders", priority = 3 }
    support = { name = "Support", description = "Everything else", priority = 3 }
  }

  # The AWS provider cannot give agents language proficiencies, so each language
  # has its own queues.
  routing_queues = merge([
    for key, topic in local.routing_topics : {
      (key)       = merge(topic, { description = "${topic.description}, in English" })
      "${key}_es" = merge(topic, { name = "${topic.name} ES", description = "${topic.description}, in Spanish" })
    }
  ]...)
}

resource "aws_connect_hours_of_operation" "routing" {
  instance_id = aws_connect_instance.this.id
  name        = "Crunch Always Open"
  description = "Every hour of every day"
  time_zone   = "America/New_York"

  dynamic "config" {
    for_each = toset(["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"])

    content {
      day = config.value

      # Midnight to midnight is how Amazon Connect writes a full day.
      start_time {
        hours   = 0
        minutes = 0
      }

      end_time {
        hours   = 0
        minutes = 0
      }
    }
  }
}

resource "aws_connect_queue" "routing" {
  for_each = local.routing_queues

  instance_id           = aws_connect_instance.this.id
  name                  = each.value.name
  description           = each.value.description
  hours_of_operation_id = aws_connect_hours_of_operation.routing.hours_of_operation_id

  outbound_caller_config {
    outbound_caller_id_name      = "Crunch Co"
    outbound_caller_id_number_id = one(aws_connect_phone_number.routing[*].id)
    outbound_flow_id             = aws_connect_contact_flow.routing_callback_whisper.contact_flow_id
  }
}

resource "aws_connect_routing_profile" "routing" {
  instance_id               = aws_connect_instance.this.id
  name                      = "Crunch Demo Agent"
  description               = "Takes every queue, so one person can show the whole demo."
  default_outbound_queue_id = aws_connect_queue.routing["support"].queue_id

  media_concurrencies {
    channel     = "VOICE"
    concurrency = 1
  }

  dynamic "queue_configs" {
    for_each = local.routing_queues

    content {
      channel  = "VOICE"
      priority = queue_configs.value.priority
      delay    = 0
      queue_id = aws_connect_queue.routing[queue_configs.key].queue_id
    }
  }
}

# Claiming a number starts a daily charge, so it is off by default. A released
# number may be gone for good, so keep it between demos and only unlink it.
resource "aws_connect_phone_number" "routing" {
  count = var.routing_phone_number ? 1 : 0

  target_arn   = aws_connect_instance.this.arn
  country_code = "US"
  type         = "DID"
  description  = "Crunch Co. demo line"
}

resource "aws_connect_phone_number_contact_flow_association" "routing" {
  count = var.routing_phone_number && var.routing_phone_number_linked ? 1 : 0

  instance_id     = aws_connect_instance.this.id
  phone_number_id = aws_connect_phone_number.routing[0].id
  contact_flow_id = aws_connect_contact_flow.routing_main.contact_flow_id
}

output "routing_phone_number" {
  description = "Number to call for the Crunch Co. demo, or null if none is claimed."
  value       = one(aws_connect_phone_number.routing[*].phone_number)
}

output "routing_queue_ids" {
  description = "IDs of the Crunch Co. queues, keyed by name."
  value       = { for queue in aws_connect_queue.routing : queue.name => queue.queue_id }
}
