# connect-in-a-box

AWS Connect exploration. This repository contains Terraform that creates an Amazon Connect instance, its security profiles, and its users.

## What it creates

- One Amazon Connect instance, with inbound and outbound calls, flow logs, and Contact Lens enabled by default.
- Three security profiles: `Team Admin`, `Team Supervisor`, and `Team Agent`.
- Any users you define. There are none by default.

- The Crunch Co. demo, a made-up snack company in the middle of a recall:
  - [Call routing](docs/crunch-routing.md): queues, flows, callbacks, and hold messages in English and Spanish.
  - [AI voice assistant](docs/assistant.md).
  - [Customer data](docs/crunch-customer-data.md): caller lookup, orders, cases, and the agent's screen.
  - [Supervisor view](docs/crunch-insights.md): call recording, alerts for upset callers, and a live dashboard.

It does not claim a phone number.

## Before you start

- Terraform 1.5 or later.
- An AWS account, with credentials that Terraform can find, such as an AWS profile or environment variables. They need permission to manage Amazon Connect instances and the resources Connect sets up with them, such as its service-linked role.

## Create the instance

1. Copy the example settings, then set `instance_alias` in `terraform.tfvars`. The alias must be unique across all of Amazon Connect.

   ```bash
   cp terraform.tfvars.example terraform.tfvars
   ```

2. Download the AWS provider.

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
| `Team Supervisor` | `CallCenterManager`, without releasing phone numbers or deleting flows, flow modules, or call recordings |
| `Team Agent` | `Agent` |

The names differ from the built-in ones because Amazon Connect already uses `Admin` and `Agent`.

To change them, set `security_profiles` in `terraform.tfvars`. Your value replaces all three defaults, so include every profile you want to keep. Use `base_profile` to copy an existing profile, `permissions` to list permissions, or both to add to a copy. Use `excluded_permissions` to remove some from a copy:

```hcl
security_profiles = {
  "Team Agent" = {
    description  = "Handles contacts in the Contact Control Panel"
    base_profile = "Agent"
    permissions  = ["CustomerProfiles.View"]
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
| `contact_flow_logs_enabled` | `true` | Enable flow logs in CloudWatch |
| `contact_lens_enabled` | `true` | Make Contact Lens available |
| `security_profiles` | the three profiles above | Security profiles to create |
| `users` | none | Users to create |
| `user_passwords` | none | Initial passwords; keep them in `passwords.auto.tfvars` |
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

## Delete the instance

This permanently deletes the instance and the data in it.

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
