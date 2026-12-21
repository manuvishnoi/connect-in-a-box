resource "aws_connect_instance" "this" {
  instance_alias           = var.instance_alias
  identity_management_type = var.identity_management_type

  inbound_calls_enabled     = var.inbound_calls_enabled
  outbound_calls_enabled    = var.outbound_calls_enabled
  contact_flow_logs_enabled = var.contact_flow_logs_enabled
  contact_lens_enabled      = var.contact_lens_enabled
}
