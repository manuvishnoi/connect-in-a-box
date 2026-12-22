# Crunch Co. call flows

What happens on a call to the Crunch Co. demo, step by step, and what the other pieces can rely on. The queues are in `routing.tf`, and the flows and everything they say are in `routing_flows.tf`.

```mermaid
flowchart TD
    call([Call]) --> known{Known number?}
    known -- yes --> hello[Greet by name, in their language]
    known -- no --> choose[Welcome, press 2 for Spanish]
    hello --> notice[Recording notice, then recording starts]
    choose --> notice
    notice --> assistant[Voice assistant]
    assistant -- all done --> bye([Goodbye])
    assistant -- no answer or broken --> menu[Keypad menu]
    assistant -- needs a person --> topic
    menu --> topic{About the recall?}
    topic -- yes --> case[Open a case if there is none] --> recall[Recall queue]
    topic -- no --> vip{Gold or platinum?}
    vip -- yes --> vipq[VIP queue]
    vip -- no --> other[Orders or Support queue]
    recall --> busy{Nobody staffed, or 3 waiting?}
    vipq --> busy
    other --> busy
    busy -- no --> hold[On hold]
    busy -- yes --> offer{Press 1 for a callback?}
    offer -- no --> hold
    offer -- yes --> callback([Callback booked])
    hold -- agent is free --> agent([Agent hears who is calling, then answers])
    hold -- asks for a callback, or 15 minutes --> callback
```

## The flows

### Crunch Main Inbound

Answers every call and finds out what the caller needs.

1. Sets the starting value of each contact attribute.
2. Calls `crunch-customer-lookup`. A known customer is greeted by name in their own language. Anyone else hears an English welcome, then the recording notice in Spanish with "press 2 for Spanish".
3. Plays the recording notice in the caller's language, then turns on recording and live analysis. This is before the assistant, so its part of the call is analyzed too.
4. Runs the voice assistant. If it settles everything, the call ends with a goodbye.
5. Plays a keypad menu if the assistant is missing, breaks, or doesn't find out what the caller needs. Recall callers are asked if anyone felt sick. After three tries without a valid key, the caller goes to Support.

### Crunch Route Call

Chooses the queue and the caller's place in it.

1. Sets what customers hear on hold, what the agent hears, and the agent's screen.
2. For a recall call without a case, opens one with `crunch-create-case`.
3. Picks the queue. The first row that fits wins:

   | Caller | Queue | Priority |
   | --- | --- | --- |
   | Recall, and someone is or may be sick | Recall | 1 |
   | Any other recall call | Recall | 2 |
   | Platinum customer | VIP | 2 |
   | Gold customer | VIP | 3 |
   | Order status or new order | Orders | 5 |
   | Anything else | Support | 5 |

   Lower numbers are answered first. Being sick decides priority 1, not the urgency of the case, because every case about a high severity batch is urgent.
4. Offers a callback if nobody is staffed or 3 contacts are already waiting. The caller can use their own number or enter another.

### Crunch In Queue

What callers hear on hold.

- Recall callers hear only safety advice: don't eat the snack, keep the bag, and call 911 if someone is very ill. Everyone else hears music and snack facts.
- Every 45 seconds they can press 1 for a callback, which keeps their place in line.
- After about 15 minutes the call becomes a callback by itself. This caps what one call can cost.

### Crunch Agent Whisper

What the agent hears just before the call connects, such as "Possible illness. Recall call. Diego Marin".

### Crunch Callback Whisper

What customers hear first when Crunch Co. calls them: a greeting and the recording notice, in their language. Recording is turned on again here, because a callback is a new contact.

## Queues

Orders, Support, VIP, and Recall are for English, and the same names with ` ES` are for Spanish. Each language needs its own queues because the Terraform AWS provider cannot assign language proficiencies to agents. All queues are always open.

The routing profile "Crunch Demo Agent" takes all eight, recall first and then VIP. To give it to a user, set `routing_profile = "Crunch Demo Agent"` for them in `terraform.tfvars`.

## Contact attributes

| Attribute | Set by | Values |
| --- | --- | --- |
| `customerId`, `customerName`, `vipTier`, `language` | Main flow, from `crunch-customer-lookup` | For a caller we don't recognize, `customerId` is not set and `customerName` is `Unknown caller` |
| `callContactId` | Main flow | Contact ID of the call |
| `intent` | Assistant or keypad menu | `none` until known, then `order_status`, `new_order`, `support`, `recall` |
| `urgency` | Assistant, keypad menu, or `crunch-create-case` | `normal`, `high` |
| `illness` | Assistant or keypad menu | `none` if nobody asked, `yes`, `unsure` (also when the caller doesn't answer), `no` |
| `assistantOutcome` | Assistant | `none`, `resolved`, `transfer` |
| `assistantSummary` | Assistant | One line for the agent |
| `caseId` | Assistant or routing flow | `none` until a case is opened |
| `orderId`, `batchId` | Assistant | `none` until known |
| `sentiment` | Supervisor view | The main flow only sets the starting value, `neutral` |
| `callbackRequested` | Routing and hold flows | `true` once a callback is booked, otherwise not set |

## Settings

Set these in `terraform.tfvars`.

| Setting | Default | What it does |
| --- | --- | --- |
| `routing_phone_number` | `false` | `true` claims a US number, which starts a daily charge. Calls and callbacks need one. |
| `routing_phone_number_linked` | `true` | `false` stops calls to the number from reaching the flows |
| `routing_flow_logs` | `false` | `true` logs each step of a call for 14 days, for troubleshooting. The logs include names and phone numbers. |
| `routing_hold_music` | `Music_Pop_ThisAndThatIsLife_Inst.wav` | If the instance has no prompt with this name, `terraform plan` stops with an error. Use another prompt name, or `null` for no music. |

### Between demos

Set `routing_phone_number_linked = false` and apply, so that nobody can run up call charges. Set it back to `true` before the next demo. The daily charge for the number continues.

Don't set `routing_phone_number` to `false` for this. That releases the number, and you may not get it back.

## Checks

```bash
python3 tests/routing_flows_test.py
```

This builds the flows against a mocked AWS provider, checks them against the Amazon Connect flow language rules, and walks scripted callers through them. It needs no AWS account and changes nothing. It cannot prove that Amazon Connect accepts the flows: only an apply does that.
