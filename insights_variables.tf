variable "recording_retention_days" {
  description = "Days to keep call recordings and their Contact Lens transcripts before S3 deletes them."
  type        = number
  default     = 30

  validation {
    condition     = var.recording_retention_days >= 1
    error_message = "Keep recordings for at least 1 day."
  }
}

variable "recording_bucket_force_destroy" {
  description = "Whether terraform destroy may delete the recordings bucket while it still holds recordings. True suits a demo."
  type        = bool
  default     = true
}

variable "alert_emails" {
  description = "Email addresses that receive supervisor alerts. AWS sends each one a confirmation link first. Empty sends no email; alerts still show on the dashboard."
  type        = set(string)
  default     = []
}

variable "recall_surge_calls" {
  description = "Calls joining the Recall queues within 5 minutes that count as a recall surge."
  type        = number
  default     = 5
}
