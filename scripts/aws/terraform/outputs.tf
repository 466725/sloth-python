output "website_url" {
  description = "Public HTTPS URL for the UI and API."
  value       = "https://${aws_cloudfront_distribution.app.domain_name}"
}

output "instance_id" {
  description = "EC2 instance ID for AWS Systems Manager Session Manager."
  value       = aws_instance.app.id
}

output "artifact_bucket" {
  description = "Private bucket containing deployed Docker image archives."
  value       = aws_s3_bucket.artifacts.id
}
