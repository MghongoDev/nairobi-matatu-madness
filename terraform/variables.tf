variable "region" {
  description = "AWS region, pinned to the account's home region."
  type        = string
  default     = "eu-north-1"
}

variable "project" {
  description = "Name prefix for every resource."
  type        = string
  default     = "nairobi-matatu"
}

variable "instance_type" {
  description = "EC2 size. t3.small is the cheapest that comfortably runs the stack."
  type        = string
  default     = "t3.small"
}

variable "domain_name" {
  description = "Alternate domain name for CloudFront. Empty keeps the generated cloudfront.net name."
  type        = string
  default     = ""
}

variable "acm_certificate_arn" {
  description = "us-east-1 ACM certificate ARN covering domain_name. Required when domain_name is set."
  type        = string
  default     = ""
}

variable "alarm_email" {
  description = "Email address subscribed to the instance status-check alarm. Empty skips the subscription."
  type        = string
  default     = ""
}