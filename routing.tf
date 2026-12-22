# Hours, queues, and routing profiles for the Crunch Co. demo. The flows are in
# routing_flows.tf.

locals {
  # The closed message in routing_flows.tf says these hours out loud, in Eastern
  # time. Change both together.
  routing_hours = {
    # Orders and Support close in the evening. Recall and VIP never close.
    "Crunch Store Hours" = {
      description = "Weekdays 8 AM to 8 PM, Saturday 10 AM to 6 PM"
      days = merge(
        { for day in ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY"] : day => [8, 20] },
        { SATURDAY = [10, 18] }
      )
    }
    "Crunch Always Open" = {
      description = "Every hour of every day"
      # Midnight to midnight is how Amazon Connect writes a full day.
      days = { for day in ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"] : day => [0, 0] }
    }
  }

  # The AWS provider cannot give agents language proficiencies, so each language
  # has its own queues and the routing profile is what says who speaks Spanish.
  routing_topics = {
    orders  = { name = "Orders", description = "Order status and new orders", hours = "Crunch Store Hours" }
    support = { name = "Support", description = "Everything that is not an order or the recall", hours = "Crunch Store Hours" }
    vip     = { name = "VIP", description = "Gold and platinum customers", hours = "Crunch Always Open" }
    recall  = { name = "Recall", description = "Customers with recalled snacks", hours = "Crunch Always Open" }
  }

  routing_queues = merge([
    for key, topic in local.routing_topics : {
      (key)       = merge(topic, { description = "${topic.description}, in English" })
      "${key}_es" = merge(topic, { name = "${topic.name} ES", description = "${topic.description}, in Spanish" })
    }
  ]...)

  # [priority, delay in seconds]. An agent gets the lowest priority number
  # first. The delay is how long a contact waits before this team may help out.
  routing_profiles = {
    "Crunch Orders" = {
      description = "Order takers. Help with support, then with a recall surge."
      default     = "orders"
      queues      = { orders = [1, 0], support = [2, 30], recall = [3, 60] }
    }
    "Crunch Support" = {
      description = "Support agents. Join a recall surge before they help with orders."
      default     = "support"
      queues      = { support = [1, 0], recall = [2, 30], orders = [3, 60] }
    }
    "Crunch Bilingual" = {
      description = "English and Spanish speakers. Spanish first, English when it is quiet."
      default     = "support_es"
      queues = {
        recall_es  = [1, 0]
        vip_es     = [1, 0]
        support_es = [2, 0]
        orders_es  = [2, 0]
        recall     = [3, 30]
        support    = [4, 45]
        orders     = [4, 45]
      }
    }
    "Crunch VIP Desk" = {
      description = "Looks after gold and platinum customers. Backs up the recall team."
      default     = "vip"
      queues      = { vip = [1, 0], recall = [2, 20] }
    }
    "Crunch Recall Response" = {
      description = "The recall team. Takes VIP overflow when no recall calls wait."
      default     = "recall"
      queues      = { recall = [1, 0], vip = [2, 45] }
    }
    "Crunch Demo Agent" = {
      description = "Takes every queue, so one person can show the whole demo."
      default     = "support"
      queues = {
        recall     = [1, 0]
        recall_es  = [1, 0]
        vip        = [2, 0]
        vip_es     = [2, 0]
        support    = [3, 0]
        support_es = [3, 0]
        orders     = [3, 0]
        orders_es  = [3, 0]
      }
    }
  }
}

resource "aws_connect_hours_of_operation" "routing" {
  for_each = local.routing_hours

  instance_id = aws_connect_instance.this.id
  name        = each.key
  description = each.value.description
  time_zone   = "America/New_York"

  dynamic "config" {
    for_each = each.value.days

    content {
      day = config.key

      start_time {
        hours   = config.value[0]
        minutes = 0
      }

      end_time {
        hours   = config.value[1]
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
  hours_of_operation_id = aws_connect_hours_of_operation.routing[each.value.hours].hours_of_operation_id

  outbound_caller_config {
    outbound_caller_id_name      = "Crunch Co"
    outbound_caller_id_number_id = var.routing_caller_id_number_id
    outbound_flow_id             = aws_connect_contact_flow.routing_callback_whisper.contact_flow_id
  }
}

resource "aws_connect_routing_profile" "routing" {
  for_each = local.routing_profiles

  instance_id               = aws_connect_instance.this.id
  name                      = each.key
  description               = each.value.description
  default_outbound_queue_id = aws_connect_queue.routing[each.value.default].queue_id

  media_concurrencies {
    channel     = "VOICE"
    concurrency = 1
  }

  dynamic "queue_configs" {
    for_each = each.value.queues

    content {
      channel  = "VOICE"
      priority = queue_configs.value[0]
      delay    = queue_configs.value[1]
      queue_id = aws_connect_queue.routing[queue_configs.key].queue_id
    }
  }
}

output "routing_main_flow_id" {
  description = "ID of the Crunch Co. main inbound flow. Point a phone number at it to take calls."
  value       = aws_connect_contact_flow.routing_main.contact_flow_id
}

output "routing_queue_ids" {
  description = "IDs of the Crunch Co. queues, keyed by name."
  value       = { for queue in aws_connect_queue.routing : queue.name => queue.queue_id }
}
