# Crunch Co. call routing

How a call moves through the Crunch Co. demo, and what the other pieces can rely on.

## What a caller experiences

1. **Recognized.** A known customer is greeted by name in their own language. Anyone else hears an English welcome and can press 2 for Spanish.
2. **Understood.** The voice assistant finds out what they need. If it is missing, breaks, or gives up, a keypad menu in the same language takes over.
3. **Sorted.** The recall comes first, then VIP status, then the topic:

   | Caller | Queue | Priority |
   | --- | --- | --- |
   | Recall, someone is or may be sick | Recall | 1 |
   | Any other recall call | Recall | 2 |
   | Platinum customer | VIP | 2 |
   | Gold customer | VIP | 3 |
   | Order status or new order | Orders | 5 |
   | Anything else | Support | 5 |

   Recall callers get a case before they reach the queue. Being sick is what puts a caller first, not the urgency of the case, because every case about a high severity batch is urgent. The assistant or the keypad menu asks, and no clear answer counts as unsure.
4. **Never stuck.** Orders and Support offer a callback when they are closed, when nobody is staffed, or when 3 contacts are already waiting. Recall and VIP offer one at once when nobody is staffed, but not because the line is long. Everyone on hold gets the offer again every 45 seconds. Recall callers hear only safety advice on hold, without music. A callback keeps the caller's place in line.
5. **Announced.** The agent hears who is calling, such as "Possible illness. Recall call. Diego Marin", before they are connected.

Orders and Support are open weekdays 8 AM to 8 PM and Saturdays 10 AM to 6 PM Eastern. VIP and Recall never close.

## Queues and teams

There are eight queues: Orders, Support, VIP, and Recall for English, and the same names with ` ES` for Spanish. Languages have their own queues because the Terraform AWS provider cannot assign language proficiencies to agents.

| Routing profile | Answers first | Helps out with (after waiting) |
| --- | --- | --- |
| Crunch Orders | Orders | Support (30 s), Recall (60 s) |
| Crunch Support | Support | Recall (30 s), Orders (60 s) |
| Crunch Bilingual | Recall ES and VIP ES, then Support ES and Orders ES | Recall (30 s), Support and Orders (45 s) |
| Crunch VIP Desk | VIP | Recall (20 s) |
| Crunch Recall Response | Recall | VIP (45 s) |
| Crunch Demo Agent | All eight queues, recall first | |

To put a user on a team, set `routing_profile = "Crunch Demo Agent"` (or another name above) for that user in `terraform.tfvars`.

## Contact attributes

| Attribute | Set by | Values |
| --- | --- | --- |
| `customerId`, `customerName`, `vipTier`, `language` | Main flow, from `crunch-customer-lookup` | `customerId` is not set for a caller we don't recognize, and `customerName` is `Unknown caller` |
| `callContactId` | Main flow | Contact ID of the call |
| `intent` | Assistant or keypad menu | `none` until known, then `order_status`, `new_order`, `support`, `recall` |
| `urgency` | Assistant, keypad menu, or `crunch-create-case` | `normal`, `high` |
| `illness` | Assistant or keypad menu | `none` if nobody asked, `yes`, `unsure`, `no` |
| `assistantOutcome` | Assistant | `none`, `resolved`, `transfer` |
| `assistantSummary` | Assistant | One line for the agent |
| `caseId` | Assistant or routing flow | `none` until a case is opened |
| `orderId`, `batchId` | Assistant | `none` until known. Passed on when the routing flow opens the case |
| `sentiment` | Supervisor view | The main flow only sets the starting value, `neutral` |
| `callbackRequested` | Routing and hold flows | `true` once a callback is booked, otherwise not set |

## Combining it with the other pieces

1. In `routing_links.tf`, replace each `null` with the address in the comment beside it. The assistant's is `aws_connect_contact_flow_module.assistant.contact_flow_module_id`.
2. Run the checks below.
3. Point a phone number at `aws_connect_contact_flow.routing_main`, and set `routing_caller_id_number_id` to its ID. Callbacks cannot be dialed without a claimed number.

Hold music uses the prompt `Music_Pop_ThisAndThatIsLife_Inst.wav`. If the instance has no prompt with that name, `terraform plan` stops with an error: set `routing_hold_music` to another prompt name, or to `null`.

## Checks

```bash
python3 tests/routing_flows_test.py
```

This builds the flows against a mocked AWS provider, checks them against the Amazon Connect flow language rules, and walks scripted callers through them. It needs no AWS account and changes nothing. It cannot prove that Amazon Connect accepts the flows: only an apply does that.
