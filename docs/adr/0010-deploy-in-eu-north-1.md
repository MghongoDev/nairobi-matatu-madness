# ADR-0010: Deploy in eu-north-1 instead of us-east-1

Status: Accepted
Date: 2027-01-01

## Context

The implementation guide uses us-east-1, but the organization service control policy denies EC2 and SSM calls in that region. The stack needs a region where the account can create the instance, attach the SSM role and run operational commands. The t3.small default and the m7i-flex.large resize target are both free-tier eligible in eu-north-1.

## Decision

Deploy every resource in eu-north-1. Keep `var.region` defaulted to eu-north-1 and override it only when the account policy changes.

## Alternatives Considered

- us-east-1: matches the guide, but the service control policy denies EC2 and SSM calls.
- Another free-tier region: possible, but it has no advantage over eu-north-1 for this account.

## Consequences

- Terraform, the SSM parameters and the instance stay in one region.
- The instance public DNS name ends in `eu-north-1.compute.amazonaws.com`.
- A region move needs a new instance, new parameters and a new CloudFront origin. Treat it as a redeploy, not a configuration edit.
