output "instance_id" {
  description = "ID of the Amazon Connect instance."
  value       = aws_connect_instance.this.id
}

output "instance_arn" {
  description = "ARN of the Amazon Connect instance."
  value       = aws_connect_instance.this.arn
}

output "instance_status" {
  description = "Status of the Amazon Connect instance."
  value       = aws_connect_instance.this.status
}

output "service_role" {
  description = "Service role used by the instance."
  value       = aws_connect_instance.this.service_role
}

output "access_url" {
  description = "Sign-in URL of the instance."
  value       = "https://${aws_connect_instance.this.instance_alias}.my.connect.aws"
}
