# Where the main flow plugs into the other pieces of the Crunch Co. demo. A
# link can be set to null to leave that piece out of the flows.
locals {
  routing_links = {
    customer_lookup_arn = aws_lambda_function.crunch_customer_lookup.arn
    create_case_arn     = aws_lambda_function.crunch_create_case.arn
    agent_screen_arn    = aws_connect_contact_flow.crunch_agent_screen.arn
    assistant_module_id = aws_connect_contact_flow_module.assistant.contact_flow_module_id
  }
}
