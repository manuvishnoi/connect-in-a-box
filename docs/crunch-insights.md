# Crunch Co. supervisor view

Records calls, spots callers who need help while they are still on the phone, and shows it all on one live dashboard. The presenter's script is in [crunch-demo-script.md](crunch-demo-script.md).

## How it works

1. The main flow turns on recording and real-time Contact Lens for each call.
2. Contact Lens checks what the caller says against six rules and sends an event when one matches.
3. `crunch-live-insights` adds the caller's name, tier, language, queue, and agent, updates the live table, and counts the metric.
4. The `crunch-supervisor` dashboard in CloudWatch shows who is on the phone, sorted by who needs help first.

| Contact Lens rule | Fires when | How the dashboard marks it |
| --- | --- | --- |
| `crunch-safety-report` | The caller mentions an allergic reaction, trouble breathing, a hospital, and similar, in English or Spanish | Red, at the top |
| `crunch-upset-caller` | The caller's tone is negative over 60 seconds | Amber |
| `crunch-wants-manager` | The caller asks for a manager, a lawyer, or to cancel | Amber |
| `crunch-caller-calmer` | An upset caller's tone turns positive | Green |
| `crunch-turned-around` | The call started badly and ended well | Green |
| `crunch-still-upset` | The call ended badly | Amber, counted under "Call back today" |

Contact Lens only hears the conversation with an agent. So the function also raises a red alert, "Someone may be sick", when a caller joins a queue with `intent` set to `recall` and `urgency` to `high`, unless `assistantSummary` contains "No one is sick". Other urgent recall calls are tagged and sorted near the top, without an alert. A keypad caller who picks an urgent recall option has no summary, so they always raise the alert.

Alerts appear in the "Callers right now" panel. Nothing is emailed, so someone has to be watching.

An alert is a signal for a person to check, not a diagnosis. Contact Lens can mishear a caller, and the safety rule only knows the phrases listed in `insights_rules.tf`.

| File | Contents |
| --- | --- |
| `insights.tf` | Recordings bucket and encryption key |
| `insights_rules.tf` | Contact Lens rules |
| `insights_live.tf` | The two functions, live table, and event rules |
| `insights_dashboard.tf` | Dashboard and recall surge alarm |
| `insights_variables.tf`, `insights_outputs.tf` | Settings and outputs |
| `lambda/crunch_insights/` | Function code |
| `demo/recall-surge/` | The simulated story and the tool that plays it |

## What it needs from the rest of the demo

- The flow action `UpdateContactRecordingAndAnalyticsBehavior` first in the main flow, and again wherever a transfer or callback creates a new contact, with `RealTime` analytics in `en-US` and `es-US`. Without it there are no recordings and no Contact Lens alerts.
- Contact attributes set before the call is queued: `customerId`, `customerName`, `vipTier`, `language`, `intent`, `urgency`, `assistantSummary`. Missing ones show as unknown.
- `assistantOutcome` set to `resolved` when the assistant finished the call. Any other call that ends before a queue counts against the assistant's share, including one where the caller got an answer and hung up without saying goodbye.
- `callbackRequested` set to `true` when a caller takes a callback. Without it the call counts as abandoned.
- Queues named `Orders`, `Support`, `VIP`, and `Recall`, with Spanish versions ending in ` ES`. The dashboard finds them by name.
- No other `aws_connect_instance_storage_config` for `CALL_RECORDINGS`.

This part sets the contact attribute `sentiment` to `negative` when a caller is upset or reports an illness to an agent, and to `positive` once they calm down.

## Settings

| Variable | Default | Description |
| --- | --- | --- |
| `recording_retention_days` | `30` | Days before recordings and transcripts are deleted |
| `recording_bucket_force_destroy` | `true` | Lets `terraform destroy` delete recordings with the bucket |
| `recall_surge_calls` | `5` | Recall calls in 5 minutes that set off the surge alarm |

## What it costs

US East (N. Virginia) list prices, checked on 2026-12-22, before tax and free tier.

| Item | Cost |
| --- | --- |
| Encryption key | $1.00 a month, whether or not you use the demo |
| Recall surge alarm | $0.10 a month, or nothing within the free 10 |
| Dashboard | Nothing for an account's first 3 dashboards, then $3.00 a month |
| Custom metrics | About 1 cent for each simulated run |
| Functions, table, events, storage | Under 10 cents a month at demo volume |
| Real calls | $0.038 a minute with recording and Contact Lens included, plus phone charges |

So it is about **$1 to $2 a month** plus calls. An hour of real calls is about $2.28 plus phone charges. The $0.038 rate is Amazon Connect's full plan. An instance on the Customer Basic plan pays $0.018 a minute and is billed for Contact Lens separately, so check the plan in the Amazon Connect console first.

## Tests

```bash
python3 -m unittest tests/test_crunch_insights.py
```

```bash
terraform test
```

Both run on your computer and need no AWS sign-in. They cannot prove two things, so check these on the first real call:

- That Amazon Connect accepts the six rules. Their format comes from the AWS documentation. If one is rejected, the stack `crunch-contact-lens-rules` rolls back and says which.
- That a recording appears in the bucket and an angry call shows an alert on the dashboard.
