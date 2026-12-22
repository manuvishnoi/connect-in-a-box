# CrunchAssistant, the AI voice assistant

CrunchAssistant answers Crunch Co. callers in English and Spanish. It gives order status itself, takes the details of a new order, handles recall questions, and passes the call to a person when one is needed.

| File | What it holds |
| --- | --- |
| `assistant/locales/*.yaml` | What callers can say, and the questions the bot asks, one file per language |
| `assistant/lambda/messages.py` | Everything else the bot says |
| `assistant/lambda/handler.py` | What happens next on each turn |
| `assistant_bot.tf` | The Lex bot |
| `assistant.tf` | The Lambda function and the flow module |

## A call, step by step

The flow module only runs the bot and saves the result. All decisions are in the Lambda function, which Lex calls on every turn.

```mermaid
flowchart TD
    main[Main flow greets the caller] --> language{language is es?}
    language -- yes --> es[Spanish voice and locale]
    language -- no --> en[English voice and locale]
    es --> ask[Ask how we can help, run the bot]
    en --> ask
    ask -- finished --> save[Save the results as contact attributes]
    ask -- "nothing heard, or an error" --> retry[Ask once more]
    retry -- finished --> save
    retry -- failed again --> back
    save --> back[Return to the main flow]
```

On each turn, the function checks these in order and stops at the first match:

```mermaid
flowchart TD
    turn[Caller says something] --> sick{Words for illness?}
    sick -- yes --> urgent[Give 911 advice, open a case, get a person]
    sick -- no --> open{Did they skip our question about illness?}
    open -- yes --> urgent
    open -- no --> what{What do they want?}
    what -- order status --> status[Give the status]
    status --> home{Peanut batch in any of their orders?}
    home -- yes --> question
    home -- no --> more[Anything else?]
    what -- recall --> question[Has anyone felt sick?]
    question -- yes or unsure --> urgent
    question -- no --> batch[Say what to do, open a refund case]
    batch -- high severity --> offer{Want a person?}
    batch -- moderate or unknown --> more
    offer -- yes --> person
    offer -- no --> more
    what -- "new order, support, or a person" --> person[Get a person]
    what -- goodbye --> home2{Peanut batch, not asked yet?}
    home2 -- yes --> question
    home2 -- no --> done[Goodbye]
```

## What each caller gets

| Caller | What happens | Ends with |
| --- | --- | --- |
| Mentions an illness at any point, whatever else they want | The bot says when to call 911 and opens a case. | A person, `illness` `yes` |
| Does not answer the illness question, or is not sure | The same. | A person, `illness` `unsure` |
| Has a high severity batch in any order, and asks about something the bot can answer | The bot answers, then warns them and asks about illness before the call can end. | See the other rows |
| Recall, high severity batch, nobody sick | The bot says not to eat it, opens a refund case, and offers a person. | The caller's choice, `illness` `no` |
| Recall, moderate batch or unreadable number, nobody sick | The bot gives advice and opens a case. | Answered by the bot |
| Recall, batch not recalled | The bot reads the number back, in case it misheard. | Answered by the bot |
| Order status | Recognized callers hear their newest order without giving a number. Others give the order number and postal code. | Answered by the bot |
| New order | The bot takes flavor and quantity, and refuses the recalled flavor. | A person, with the details |
| Support, or a person | | A person |

- **The batch:** the function gets it from `crunch-customer-lookup`, so only callers with no recalled order are asked to read the number off the bag. If a caller reads out one batch and has a worse one at home, the worse one counts.
- **Words for illness:** the list is `ILLNESS` in `handler.py`. It matches too much on purpose, because a wrong match only gets the caller a person sooner.
- **Giving up:** a person takes over after three turns in a row that the bot did not understand, after three upset turns, or if looking up an order fails.

## Using the flow module

Call `aws_connect_contact_flow_module.assistant.contact_flow_module_id` with `InvokeFlowModule`. It asks its first question right away, so greet the caller first.

It reads the contact attributes `customerId` and `language` (`es` for Spanish, anything else is English). It sets these, and does not transfer or hang up:

| Attribute | Values |
| --- | --- |
| `intent` | `order_status`, `new_order`, `support`, `recall` |
| `illness` | `yes`, `unsure`, `no`, or `none` if nobody asked |
| `urgency` | `normal`, `high`. Every high severity batch is `high`, so use `illness` to put sick callers first. |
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
