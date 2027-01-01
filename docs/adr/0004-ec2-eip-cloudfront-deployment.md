# ADR-0004: Deploy on EC2 with an Elastic IP and CloudFront

Status: Accepted
Date: 2026-12-24

## Context

The project needs a stable HTTPS endpoint for the API and a static site. It also needs a deployable stack that the repository can reproduce. Managed container platforms would add service quota and cost complexity for a single small workload.

## Decision

Run the compose stack on one Amazon Linux 2023 EC2 instance. Attach an Elastic IP. Put CloudFront in front with two origins: the API instance and an S3 bucket for the static site. Build the app image in CI and push it to GHCR. Use SSM for operational commands and read access to secrets.

## Alternatives Considered

- ECS on Fargate: more managed plumbing and a different deployment model for this compose-based stack.
- Elastic Beanstalk: less control over the container layout and the local compose parity.
- Lambda plus API Gateway: a poor fit for long-running consumers and the existing compose services.

## Consequences

- The instance is a single point of failure. There is no autoscaling.
- Application updates are a manual reset, pull and restart step documented in the how-to guide.
- CloudFront provides HTTPS and caching. The API is origin-verified for data routes.
- SSM access avoids opening SSH. The security group originally allowed port 8000; ADR-0011 moved the origin to port 80 and limited the security group to the CloudFront origin-facing prefix list. The origin check remains necessary.
- The repository contains no Terraform state file. The running deployment was changed with the AWS CLI; Terraform remains the specification for a fresh deployment.