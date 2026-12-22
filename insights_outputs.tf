output "supervisor_dashboard_url" {
  description = "The live supervisor dashboard, in the AWS console."
  value       = "https://${var.aws_region}.console.aws.amazon.com/cloudwatch/home?region=${var.aws_region}#dashboards/dashboard/${aws_cloudwatch_dashboard.supervisor.dashboard_name}"
}

output "recordings_bucket" {
  description = "S3 bucket that holds call recordings and Contact Lens transcripts."
  value       = aws_s3_bucket.recordings.id
}

output "supervisor_alert_topic_arn" {
  description = "SNS topic that receives supervisor alerts."
  value       = aws_sns_topic.supervisor_alerts.arn
}

output "demo_event_bus" {
  description = "EventBridge bus that demo/recall-surge/play.py sends simulated calls to."
  value       = aws_cloudwatch_event_bus.demo.name
}
