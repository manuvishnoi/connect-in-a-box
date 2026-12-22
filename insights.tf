# Supervisor view, part 1: call recordings, encryption, and the alert topic.

data "aws_caller_identity" "current" {}

locals {
  insights_name        = "crunch-insights"
  insights_account_id  = data.aws_caller_identity.current.account_id
  insights_connect_url = "https://${aws_connect_instance.this.instance_alias}.my.connect.aws"
}

# One key encrypts recordings, transcripts, live call data, and alerts.
resource "aws_kms_key" "insights" {
  description             = "Crunch Co. call recordings and supervisor alerts"
  enable_key_rotation     = true
  deletion_window_in_days = 7
  policy                  = data.aws_iam_policy_document.insights_key.json
}

resource "aws_kms_alias" "insights" {
  name          = "alias/${local.insights_name}"
  target_key_id = aws_kms_key.insights.key_id
}

data "aws_iam_policy_document" "insights_key" {
  # Lets IAM policies in this account grant access. Amazon Connect gets its
  # own grant on the key when the storage setting below is created.
  statement {
    sid       = "AccountAccess"
    actions   = ["kms:*"]
    resources = ["*"]

    principals {
      type        = "AWS"
      identifiers = ["arn:aws:iam::${local.insights_account_id}:root"]
    }
  }

  statement {
    sid       = "AlarmsPublishToEncryptedTopic"
    actions   = ["kms:Decrypt", "kms:GenerateDataKey*"]
    resources = ["*"]

    principals {
      type        = "Service"
      identifiers = ["cloudwatch.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [local.insights_account_id]
    }
  }
}

resource "aws_s3_bucket" "recordings" {
  bucket        = "${aws_connect_instance.this.instance_alias}-recordings-${local.insights_account_id}"
  force_destroy = var.recording_bucket_force_destroy
}

resource "aws_s3_bucket_public_access_block" "recordings" {
  bucket = aws_s3_bucket.recordings.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "recordings" {
  bucket = aws_s3_bucket.recordings.id

  rule {
    bucket_key_enabled = true

    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = aws_kms_key.insights.arn
    }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "recordings" {
  bucket = aws_s3_bucket.recordings.id

  rule {
    id     = "delete-old-recordings"
    status = "Enabled"

    filter {}

    expiration {
      days = var.recording_retention_days
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

resource "aws_s3_bucket_policy" "recordings" {
  bucket = aws_s3_bucket.recordings.id
  policy = data.aws_iam_policy_document.recordings_bucket.json

  depends_on = [aws_s3_bucket_public_access_block.recordings]
}

data "aws_iam_policy_document" "recordings_bucket" {
  statement {
    sid       = "HttpsOnly"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.recordings.arn, "${aws_s3_bucket.recordings.arn}/*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

# Contact Lens writes its transcripts and scores to the same bucket, under
# Analysis/.
resource "aws_connect_instance_storage_config" "recordings" {
  instance_id   = aws_connect_instance.this.id
  resource_type = "CALL_RECORDINGS"

  storage_config {
    storage_type = "S3"

    s3_config {
      bucket_name   = aws_s3_bucket.recordings.id
      bucket_prefix = "recordings"

      encryption_config {
        encryption_type = "KMS"
        key_id          = aws_kms_key.insights.arn
      }
    }
  }

  depends_on = [
    aws_s3_bucket_policy.recordings,
    aws_s3_bucket_server_side_encryption_configuration.recordings,
  ]
}

resource "aws_sns_topic" "supervisor_alerts" {
  name              = "crunch-supervisor-alerts"
  display_name      = "Crunch Co. alerts"
  kms_master_key_id = aws_kms_key.insights.id
}

resource "aws_sns_topic_subscription" "supervisor_email" {
  for_each = var.alert_emails

  topic_arn = aws_sns_topic.supervisor_alerts.arn
  protocol  = "email"
  endpoint  = each.value
}
