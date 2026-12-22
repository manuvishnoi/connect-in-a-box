# Builds the configuration against a mocked AWS provider, so it needs no AWS
# account and changes nothing. Run: terraform test -filter=tests/routing.tftest.hcl

mock_provider "aws" {}

variables {
  instance_alias = "crunch-test"
}

run "routing" {
  command = apply

  assert {
    condition     = length(aws_connect_queue.routing) == 8
    error_message = "Expected four queues in each of two languages."
  }

  assert {
    condition = alltrue([
      for profile in local.routing_profiles : contains(keys(profile.queues), profile.default) && length(profile.queues) <= 10
    ])
    error_message = "Each routing profile must serve its default outbound queue, and at most 10 queues."
  }

  assert {
    condition = alltrue([
      for key in keys(local.routing_queues) : anytrue([
        for name, profile in local.routing_profiles : contains(keys(profile.queues), key) if name != "Crunch Demo Agent"
      ])
    ])
    error_message = "Every queue needs a team that serves it."
  }

  assert {
    condition     = local.routing_queues["recall"].hours == "Crunch Always Open" && local.routing_queues["vip_es"].hours == "Crunch Always Open"
    error_message = "Recall and VIP must never close."
  }
}
