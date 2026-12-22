# Where the main flow plugs into the other pieces of the Crunch Co. demo. A
# null link is left out of the flows, so routing also works by itself: callers
# get a keypad menu, nobody is recognized, and no recall case is opened.
#
# When the branches are combined, replace each null with the value beside it.
locals {
  routing_links = {
    customer_lookup_arn = null # aws_lambda_function.crunch_customer_lookup.arn
    create_case_arn     = null # aws_lambda_function.crunch_create_case.arn
    agent_screen_arn    = null # aws_connect_contact_flow.crunch_agent_screen.arn
    assistant_module_id = null # aws_connect_contact_flow_module.assistant.contact_flow_module_id
  }
}
