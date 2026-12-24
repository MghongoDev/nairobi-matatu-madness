output "app_url" {
  description = "CloudFront URL for the dashboard and /api/*."
  value       = "https://${aws_cloudfront_distribution.site.domain_name}"
}

output "origin_ip" {
  description = "EC2 public DNS name the API is reached through."
  value       = aws_instance.app.public_dns
}

output "site_bucket" {
  description = "Private bucket holding the built dashboard."
  value       = aws_s3_bucket.site.bucket
}