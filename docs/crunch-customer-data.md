# Crunch Co. customer data

Three Lambda functions give the Crunch Co. demo its customers, orders, recalled batches, and cases. This page is the contract that the main flow, the assistant, and the reports build on. Everyone in the data is made up, and every phone number is in the range reserved for fiction (555-0100 to 555-0199).

## Rules that apply to all three functions

- **Terraform addresses:** `aws_lambda_function.crunch_customer_lookup`, `aws_lambda_function.crunch_order_status`, and `aws_lambda_function.crunch_create_case`. Use `.arn` on these. Do not build the ARN by hand.
- **Every output is a string, and every listed key is always present.** Yes/no values are `"true"` or `"false"`. Unknown values are `""`. In a flow, use response type `STRING_MAP` and read `$.External.<key>`.
- **Not finding something is a normal answer**, not an error (`found` is `"false"`). The Error branch only means that something broke.
- **Input comes from the first place that has it:** the parameters, then the contact attribute of the same name (`customerId`, `language`, `intent`, `urgency`, `sentiment`, `illness` only), then the caller's phone number.
- **Two ways to call them:**
  - From a flow, with `InvokeLambdaFunction`. The caller's number and the contact ID arrive by themselves.
  - From another Lambda function, with a flat object such as `{"phone": "+12125550101"}`. The caller needs `lambda:InvokeFunction` on the function. They do not accept Lex events directly, so the assistant's own Lex function should call them this way.
- **Timeout:** each function stops after 6 seconds. Set `InvocationTimeLimitSeconds` to `8`, the most Connect allows.
- **`language`** is `en` or `es`. Text meant to be spoken comes back in that language.

## crunch-customer-lookup

Recognizes a caller. Call it first in the main flow.

| Input | Required | Notes |
| --- | --- | --- |
| `customerId` | no | Such as `C1001`. Wins over the phone number. |
| `phone` | no | E.164. Defaults to the caller's number. |

| Output | Values |
| --- | --- |
| `found` | `true`, `false` |
| `customerId` | `C1001`, or `""` |
| `customerName`, `firstName` | Full name and first name, or `""` |
| `vipTier` | `none`, `gold`, `platinum`. Always `none` if not found. Send `gold` and `platinum` to the VIP queue. |
| `language` | The customer's preferred language. If not found, the `language` passed in, or `en`. |
| `city`, `customerSince`, `lifetimeSpend` | For the agent's screen, such as `Austin, TX`, `2021`, `$1,284.50` |
| `openOrderCount` | Orders not yet delivered, such as `2` |
| `latestOrderId`, `latestOrderStatus`, `latestOrderSummary` | Newest order. Status values are listed under crunch-order-status. |
| `recallAffected` | `true` if any of the customer's orders contains a recalled batch |
| `recallOrderId`, `recallBatchId`, `recallProduct`, `recallReason`, `recallSeverity`, `recallAction` | The most severe match, or `""`. Severity is `high` or `moderate`. |
| `openCaseId`, `openCaseSummary` | Newest open case, or `""` |
| `greeting` | What to say first, in the customer's language. It warns about a recalled batch, and for a `high` severity one says not to eat it and why. |

Save `customerId`, `customerName`, `vipTier`, and `language` as contact attributes. Also save `$.ContactId` as `callContactId`, which the agent's screen needs.

The function also returns keys that start with `screen`. They are ready-made text for the agent's screen, and only that screen should use them.

## crunch-order-status

Looks up one order.

| Input | Required | Notes |
| --- | --- | --- |
| `orderId` | no | `CR-20418`, `20418`, or spoken digits such as `2 0 4 1 8`. Without it, the customer's newest order is used. |
| `customerId` | no | Defaults to the contact attribute, then to a match on `phone`. |
| `phone` | no | E.164. Defaults to the caller's number. |
| `postalCode` | no | Lets a caller we don't recognize ask about an order. Must match the order's customer. |
| `language` | no | Defaults to the customer's language. |

| Output | Values |
| --- | --- |
| `found` | `true`, `false` |
| `reason` | `ok`, `not_found`, `no_orders`, `verify_needed` |
| `orderId`, `customerId` | IDs, or `""` |
| `status` | `processing`, `shipped`, `out_for_delivery`, `delivered`, `delayed`, `recall_hold` |
| `statusText` | The status in words, in `language` |
| `items`, `total`, `orderDate`, `expectedDelivery`, `carrier` | Text for the agent's screen. Dates are `YYYY-MM-DD`. |
| `recallAffected`, `recallBatchId`, `recallProduct` | As above, for this order only |
| `spokenSummary` | What to say to the caller, in `language`. Set for every `reason`. |

`verify_needed` means the caller was not recognized: ask for the postal code and call again. An order that belongs to someone else returns `not_found`, so callers cannot learn that it exists.

## crunch-create-case

Opens a case. It is safe to call twice: the same `contactId` and `intent` return the same case.

| Input | Required | Notes |
| --- | --- | --- |
| `intent` | no | `order_status`, `new_order`, `support`, `recall`. Anything else becomes `support`. |
| `urgency` | no | `normal` or `high` |
| `summary` | no | What the caller said. Cut to 500 characters. |
| `illness` | no | `yes` (or `true`) if someone got sick, `unsure` if nobody could say. Both make the case `high`. Defaults to the contact attribute. |
| `customerId`, `phone`, `language` | no | As above |
| `orderId`, `batchId` | no | What the case is about. `batchId` can be `LOT-4417` or `4417`. A batch we are not recalling is ignored. |
| `contactId` | no | Defaults to the first contact ID of the call |

| Output | Values |
| --- | --- |
| `created` | `true` if new, `false` if this contact already had the case |
| `caseId` | Such as `CASE-482913` |
| `customerId`, `intent` | As stored |
| `urgency` | `normal` or `high`. A `recall` case about a batch with `high` severity is always `high`. Copy this back to the contact attribute. |
| `spokenSummary` | Confirmation to say to the caller, in `language` |

## Agent's screen

`aws_connect_contact_flow.crunch_agent_screen` shows the agent who is calling and lets them open a case. The main flow turns it on, before the contact is queued:

```json
{
  "Type": "UpdateContactEventHooks",
  "Parameters": {
    "EventHooks": { "DefaultAgentUI": "<aws_connect_contact_flow.crunch_agent_screen.arn>" }
  }
}
```

It reads the contact attributes `customerId`, `customerName`, `vipTier`, `language`, `intent`, `urgency`, `sentiment`, and `callContactId`.

Agents need the `CustomViews.Access` permission to see it. The default `Team Agent` and `Team Supervisor` profiles in `variables.tf` include it. If `terraform.tfvars` sets its own `security_profiles`, add it there.

## Demo callers

| Customer | Phone | Language | VIP | What makes them interesting |
| --- | --- | --- | --- | --- |
| Maya Okafor, `C1001` | +1 512-555-0101 | English | platinum | Two orders with recalled peanut batch `LOT-4417`, one still on hold |
| Diego Marín, `C1002` | +1 305-555-0102 | Spanish | none | Recalled snack already delivered, new order on its way |
| Priya Raman, `C1003` | +1 206-555-0103 | English | gold | Delayed order, and an old one with the date-label recall `LOT-4423` |
| Lucía Benítez, `C1004` | +1 210-555-0104 | Spanish | platinum | Large order arriving today, recalled batch `LOT-4418` delivered |
| Tom Whitlock, `C1005` | +1 312-555-0105 | English | none | Order placed today, no recall |
| Aiko Tanaka, `C1006` | +1 415-555-0106 | English | none | Order arriving tomorrow, no recall |
| Sam Delacroix, `C1007` | +1 504-555-0107 | English | gold | Date-label recall only |
| Nora Lindqvist, `C1008` | +1 612-555-0108 | English | none | New customer without orders |

Nobody can call from these numbers. To be recognized when you call from a real phone, map it to a customer in `terraform.tfvars`, which Git ignores:

```hcl
crunch_demo_callers = { "+1XXXXXXXXXX" = "C1001" }
```

Order dates are stored as days from today, so the demo does not go stale. The data is in `data/crunch-customer/`. Cases delete themselves after 30 days and keep only the last four digits of the caller's number.

## Tests

Neither command needs AWS credentials or creates anything in AWS.

```bash
uv run --python 3.14 --with pytest --with 'moto[dynamodb]' --with boto3 pytest tests
```

```bash
terraform test
```

They cannot check that Amazon Connect accepts and draws the agent's screen. Connect only checks a flow when it is created, so test that screen first after going live.
