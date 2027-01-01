# ADR-0012: Serve the dashboard on matmadness.mwandairodavid.cv with an ACM certificate

Status: Accepted
Date: 2027-01-01

## Context

CloudFront assigns the generated name `d3cpzyf95joz0v.cloudfront.net`. The owner wants a readable name, `matmadness.mwandairodavid.cv`, and controls the DNS records at ola.cv. CloudFront accepts an alternate domain name only with an ACM certificate in us-east-1. The stack must keep the generated name as a fallback while DNS and the certificate are pending.

## Decision

Attach `matmadness.mwandairodavid.cv` to the existing CloudFront distribution as an alternate domain name. Use a DNS-validated ACM certificate in us-east-1 for that name. Keep the `domain_name` and `acm_certificate_arn` Terraform variables empty by default so the generated CloudFront name stays the default. Set both variables when a deployment uses the custom name. Leave the generated name reachable.

The owner adds the alias CNAME and the ACM validation CNAME at ola.cv. Update the distribution alias and viewer certificate only after the certificate reaches ISSUED.

## Alternatives Considered

- Use only the generated CloudFront name: no DNS work, but the demo URL stays hard to read and share.
- Put a Route 53 hosted zone in the account: the owner already manages DNS at ola.cv, so a second zone adds split control.
- Terminate HTTPS on the instance with a self-managed certificate: adds certificate handling and key management without removing the CloudFront certificate need.

## Consequences

- The custom name works only after the owner adds both DNS records and ACM issues the certificate.
- Certificate renewal depends on the validation CNAME remaining in DNS.
- Terraform with the default empty variables behaves as before and keeps the generated name.
- The viewer certificate uses SNI with TLS 1.2 minimum when the custom name is enabled.
- The generated `cloudfront.net` name remains available during propagation and as a fallback.
