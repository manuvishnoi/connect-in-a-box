# CrunchAssistant, the AI voice assistant

CrunchAssistant answers Crunch Co. callers in English and Spanish. It gives order status itself, takes the details of a new order, handles recall questions, and passes the call to a person when one is needed.

| File | What it holds |
| --- | --- |
| `assistant/locales/*.yaml` | What callers can say, and the questions the bot asks, one file per language |
| `assistant/lambda/messages.py` | Everything else the bot says |
| `assistant/lambda/handler.py` | What happens next on each turn |
| `assistant_bot.tf` | The Lex bot |
| `assistant.tf` | The Lambda function and the flow module |

## What it does

| Caller wants | What happens | Ends with |
| --- | --- | --- |
| Order status | Recognized callers hear their newest order without giving a number. Others give the order number and postal code. | Answered by the bot |
| An order that holds a recalled batch | The bot gives the status, then switches to the recall questions. | See the next rows |
| Recall, and someone is sick or might be | The bot says when to call 911 and opens a case. | A person, `urgency` `high` |
| Recall, high severity batch | The bot gives the reason, says not to eat it, and opens a case. | A person, `urgency` `high` |
| Recall, moderate batch or unreadable number | The bot gives advice and opens a case. | Answered by the bot |
| Recall, batch not recalled | The bot reads the number back, in case it misheard. | Answered by the bot |
| New order | The bot takes flavor and quantity, and refuses the recalled flavor. | A person, with the details |
| Support, or a person | | A person |

A person also takes over after three turns in a row that the bot did not understand, or three upset turns. If a customer data function fails, the caller goes to a person.

## Using the flow module

Call `aws_connect_contact_flow_module.assistant.contact_flow_module_id` with `InvokeFlowModule`. It asks its first question right away, so greet the caller first.

It reads the contact attributes `customerId` and `language` (`es` for Spanish, anything else is English). It sets these, and does not transfer or hang up:

| Attribute | Values |
| --- | --- |
| `intent` | `order_status`, `new_order`, `support`, `recall` |
| `urgency` | `normal`, `high` |
| `assistantOutcome` | `resolved` if the caller needs nothing more, `transfer` if they need a person |
| `assistantSummary` | One line for the agent, or `none` |
| `orderId`, `batchId`, `caseId` | IDs, or `none` |

If Lex fails twice, the module changes none of them.

## Tests

None of these need AWS credentials or create anything.

```bash
python3 -m unittest discover assistant/tests
```

```bash
uv run --python 3.14 --with pytest --with 'moto[dynamodb]' --with boto3 pytest tests
```

```bash
terraform test
```

`terraform test` uses a mocked AWS. Every test file builds the whole configuration, so new resources that need a stand-in go in `tests/mocks/aws.tfmock.hcl`.
