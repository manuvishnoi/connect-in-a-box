# connect-in-a-box

Terraform for an Amazon Connect contact center, with a demo to show on it: Crunch Co., a made-up snack company in the middle of a flavor recall. Callers are recognized, talk to an AI voice assistant in English or Spanish, and reach the right agent, while a supervisor watches live.

## What it creates

- One Amazon Connect instance, with inbound and outbound calls, flow logs, and Contact Lens enabled by default.
- Three security profiles: `Team Admin`, `Team Supervisor`, and `Team Agent`.
- Any users you define. There are none by default.
- The [Crunch Co. demo](#the-crunch-co-demo): call flows, queues, a voice assistant, customer data, and a supervisor dashboard.

It does not claim a phone number unless you [ask it to](#set-up-the-demo).

## The Crunch Co. demo

```mermaid
flowchart TD
    caller([Caller]) --> main["Main flow<br>recognizes the caller, picks a language"]
    main <--> data["Customer data<br>customers, orders, recalls, cases"]
    main --> assistant["Voice assistant<br>finds out what they need"]
    assistant <--> data
    assistant -->|answered| done([Call ends])
    assistant -->|needs a person| route["Routing flow<br>picks queue and priority"]
    main -.->|assistant fails| keypad[Keypad menu] --> route
    route --> queues["Orders, Support, VIP, Recall<br>each in English and Spanish"]
    route -.->|nobody free| callback([Callback])
    queues --> agent["Agent<br>sees who is calling and why"]
    agent -.->|call events and Contact Lens| supervisor["Supervisor<br>live dashboard and alerts"]
```

| Piece | Guide | Code |
| --- | --- | --- |
| Call routing: flows, queues, callbacks, hold messages | [crunch-routing.md](docs/crunch-routing.md) | `routing*.tf`, `modules/flow-json/` |
| AI voice assistant | [assistant.md](docs/assistant.md) | `assistant*.tf`, `assistant/` |
| Customer data and the agent's screen | [crunch-customer-data.md](docs/crunch-customer-data.md) | `customer_*.tf`, `lambda/crunch-customer/` |
| Supervisor view: recordings, alerts, dashboard | [crunch-insights.md](docs/crunch-insights.md) | `insights*.tf`, `lambda/crunch_insights/` |
| Presenter's script | [crunch-demo-script.md](docs/crunch-demo-script.md) | `demo/recall-surge/` |

The pieces share information through contact attributes, which are listed in [crunch-routing.md](docs/crunch-routing.md#contact-attributes). `routing_links.tf` is where the flows connect to the other pieces.

### Set up the demo

1. Create the instance as described [below](#create-the-instance). The demo is created with it.
2. In `terraform.tfvars`, give the user who will take calls `routing_profile = "Crunch Demo Agent"`, which serves all eight queues. A new user otherwise gets `Basic Routing Profile`, which serves none of them.
3. To be recognized when you call, map your phone to a [demo customer](docs/crunch-customer-data.md#demo-callers):

   ```hcl
   crunch_demo_callers = { "+1XXXXXXXXXX" = "C1001" }
   ```

4. Claim a US phone number for the demo. AWS charges for it every day, and calls and callbacks need one.

   ```hcl
   routing_phone_number = true
   ```

5. Run `terraform plan`, then `terraform apply`. The number to call is in the output `routing_phone_number`.

If the plan cannot find the hold music, set `routing_hold_music` to the name of a prompt in your instance, or to `null`.

The first apply is also the first time Amazon Connect checks the flows, the agent's screen, and the Contact Lens rules. Afterwards, make one call in each language before you show the demo.

Between demos, set `routing_phone_number_linked = false` and apply, so that nobody can run up call charges. Don't set `routing_phone_number` back to `false` for this: that releases the number, and you may not get it back.

## Before you start

- Terraform 1.7 or later.
- An AWS account, with credentials that Terraform can find, such as an AWS profile or environment variables. They need permission to manage Amazon Connect and its service-linked role, and what the demo uses: Lambda, Lex, DynamoDB, CloudFormation, CloudWatch, EventBridge, IAM, KMS, and S3.

## Create the instance

1. Copy the example settings, then set `instance_alias` in `terraform.tfvars`. The alias must be unique across all of Amazon Connect.

   ```bash
   cp terraform.tfvars.example terraform.tfvars
   ```

2. Download the Terraform providers.

   ```bash
   terraform init
   ```

3. Review what will be created.

   ```bash
   terraform plan
   ```

4. Create the instance.

   ```bash
   terraform apply
   ```

When it finishes, Terraform prints the outputs listed below. To sign in, use a user you [created with Terraform](#users), or open the instance from the Amazon Connect page in the AWS console.

## Security profiles

A security profile decides what a user can see and do. Each default profile copies the permissions of one that Amazon Connect creates in every instance:

| Profile | Copies |
| --- | --- |
| `Team Admin` | `Admin` |
| `Team Supervisor` | `CallCenterManager`, without disabling users, releasing phone numbers, or deleting flows, flow modules, or call recordings |
| `Team Agent` | `Agent`, without making outbound calls |

The names differ from the built-in ones because Amazon Connect already uses `Admin` and `Agent`.

To change them, set `security_profiles` in `terraform.tfvars`. Your value replaces all three defaults, so include every profile you want to keep. Use `base_profile` to copy an existing profile, `permissions` to list permissions, or both to add to a copy. Use `excluded_permissions` to remove some from a copy:

```hcl
security_profiles = {
  "Team Agent" = {
    description          = "Handles contacts in the Contact Control Panel"
    base_profile         = "Agent"
    permissions          = ["CustomViews.Access", "CustomerProfiles.View"]
    # Keep this unless agents should be able to call out.
    excluded_permissions = ["OutboundCallAccess"]
  }
}
```

A copied profile follows its base: if the built-in profile's permissions change, the next `terraform plan` shows the same change here.

## Users

1. Define the users in `terraform.tfvars`. Each user needs at least one security profile, either from `security_profiles` or already in the instance.

   ```hcl
   users = {
     "jdoe" = {
       first_name        = "Jane"
       last_name         = "Doe"
       email             = "jdoe@example.com"
       security_profiles = ["Team Agent"]
     }
   }
   ```

2. Unless you use SAML, create `passwords.auto.tfvars` with an initial password for each new user. Passwords need 8 to 64 characters, including a lowercase letter, an uppercase letter, and a digit.

   ```hcl
   user_passwords = {
     "jdoe" = "<initial password>"
   }
   ```

3. Run `terraform plan`, then `terraform apply`.

Git ignores both files, but Terraform also saves the passwords as plain text in `terraform.tfstate`. Use temporary passwords, have each user change theirs after signing in, and keep the state file private. Terraform sets a password only when it creates the user, so changing it here later has no effect.

Optional user settings are `routing_profile` (default `Basic Routing Profile`), `desk_phone_number` (a softphone is used without it), `auto_accept`, and `after_contact_work_seconds`.

Removing a user or profile from these settings deletes it from the instance on the next apply.

## Settings

| Variable | Default | Description |
| --- | --- | --- |
| `instance_alias` | none, required | Instance name, used in its access URL |
| `aws_region` | `us-east-1` | Region to create the instance in |
| `identity_management_type` | `CONNECT_MANAGED` | `CONNECT_MANAGED` or `SAML`; cannot be changed after creation |
| `inbound_calls_enabled` | `true` | Accept incoming calls |
| `outbound_calls_enabled` | `true` | Make outgoing calls |
| `contact_flow_logs_enabled` | `true` | Allow flow logs in CloudWatch. The demo's flows write them only if `routing_flow_logs` is `true`. |
| `contact_lens_enabled` | `true` | Make Contact Lens available |
| `security_profiles` | the three profiles above | Security profiles to create |
| `users` | none | Users to create |
| `user_passwords` | none | Initial passwords; keep them in `passwords.auto.tfvars` |
| `crunch_demo_callers` | none | Real phone numbers that play a demo customer; keep them in `terraform.tfvars` |
| `routing_phone_number` | `false` | Claim a US phone number, which starts a daily charge |
| `routing_phone_number_linked` | `true` | Let calls to that number reach the demo |
| `routing_flow_logs` | `false` | Log each step of a call, including names and phone numbers, for troubleshooting |
| `routing_hold_music` | `Music_Pop_ThisAndThatIsLife_Inst.wav` | Prompt played on hold, or `null` for spoken messages only |
| `recording_retention_days` | `30` | Days before recordings and transcripts are deleted |
| `recording_bucket_force_destroy` | `true` | Lets `terraform destroy` delete the recordings |
| `recall_surge_calls` | `5` | Recall calls in 5 minutes that set off the surge alarm |
| `tags` | `Project`, `ManagedBy` | Tags applied to every resource |

## Outputs

| Output | Description |
| --- | --- |
| `instance_id` | Instance ID |
| `instance_arn` | Instance ARN |
| `instance_status` | Instance status |
| `service_role` | Service role used by the instance |
| `access_url` | Sign-in URL |
| `security_profile_ids` | IDs of the security profiles Terraform created |
| `user_ids` | IDs of the users Terraform created |
| `routing_phone_number` | Number to call for the demo, if one is claimed |
| `routing_queue_ids` | IDs of the demo's queues |
| `assistant_flow_module_id` | ID of the voice assistant's flow module |
| `assistant_bot_alias_arn` | ARN of the live alias of the Lex bot |
| `crunch_customer_function_arns` | ARNs of the customer data functions |
| `crunch_agent_screen_flow_arn` | ARN of the flow that shows agents who is calling |
| `supervisor_dashboard_url` | Address of the live dashboard |
| `recordings_bucket` | S3 bucket with recordings and transcripts |
| `demo_event_bus` | Where simulated calls are sent |

## Tests

These need no AWS sign-in and create nothing in AWS. Run `terraform init` first.

```bash
terraform test
```

```bash
uv run --python 3.14 --with pytest --with 'moto[dynamodb]' --with boto3 pytest tests assistant/tests
```

```bash
python3 tests/routing_flows_test.py
```

`tests/test_journeys.py` walks callers through the whole demo with the real function code. Only speech recognition is scripted. The tests cannot prove that Amazon Connect accepts the flows or that Lex understands callers.

## Delete the instance

This permanently deletes the instance and the data in it, including call recordings unless `recording_bucket_force_destroy` is `false`.

```bash
terraform destroy
```

AWS limits you to 100 instance creations and deletions combined in 30 days, so avoid creating and destroying it repeatedly.

## Commit checks

A Git pre-commit hook in `.githooks` checks the staged changes and stops the commit if it finds:

- Passwords, keys, or tokens, using [gitleaks](https://github.com/gitleaks/gitleaks).
- Files that should stay local, such as Terraform state, `.tfvars` files, saved plans, private keys, and `.env` files.
- High or critical insecure Terraform settings or vulnerable dependencies, using [Trivy](https://github.com/aquasecurity/trivy).
- Terraform files that need formatting.

Git does not turn hooks on when you clone, so run these once in each clone:

```bash
brew install gitleaks trivy
```

```bash
git config core.hooksPath .githooks
```

The hook can miss things, and `git commit --no-verify` skips it, so still review what you commit. If gitleaks flags something that is not a secret, add `gitleaks:allow` in a comment on that line.

## State

Terraform state is stored locally in `terraform.tfstate`, which Git ignores along with every `.tfvars` file. Keep the state file: without it, Terraform no longer knows about the instance. Use a remote backend, such as S3, if more than one person will manage it.
