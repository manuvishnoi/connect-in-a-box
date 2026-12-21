# connect-in-a-box

AWS Connect exploration. This repository contains Terraform that creates an Amazon Connect instance.

## What it creates

One Amazon Connect instance, with inbound and outbound calls, flow logs, and Contact Lens enabled by default. It does not claim a phone number or create users, queues, or flows.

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

When it finishes, Terraform prints the outputs listed below. To set up the instance's first admin user, open the instance from the Amazon Connect page in the AWS console.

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
| `tags` | `Project`, `ManagedBy` | Tags applied to every resource |

## Outputs

| Output | Description |
| --- | --- |
| `instance_id` | Instance ID |
| `instance_arn` | Instance ARN |
| `instance_status` | Instance status |
| `service_role` | Service role used by the instance |
| `access_url` | Sign-in URL |

## Delete the instance

This permanently deletes the instance and the data in it.

```bash
terraform destroy
```

AWS limits you to 100 instance creations and deletions combined in 30 days, so avoid creating and destroying it repeatedly.

## State

Terraform state is stored locally in `terraform.tfstate`, which Git ignores along with `terraform.tfvars`. Keep the state file: without it, Terraform no longer knows about the instance. Use a remote backend, such as S3, if more than one person will manage it.
