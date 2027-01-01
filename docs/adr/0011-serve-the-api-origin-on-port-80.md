# ADR-0011: Serve the API origin on port 80 behind the CloudFront prefix list

Status: Accepted
Date: 2027-01-01

## Context

CloudFront reaches the API on the Elastic IP. The production compose file maps container port 8000 to host port 80. The security group accepts port 80 only from the CloudFront origin-facing managed prefix list, `com.amazonaws.global.cloudfront.origin-facing`. The origin still needs protection because the network allowlist does not prove a request came through the configured distribution.

## Decision

Keep the host port at 80 and the container port at 8000. Set the CloudFront custom origin to HTTP on port 80. Keep the security group rule limited to the CloudFront origin-facing prefix list. Keep the origin check that requires the shared header on `/api/*` and `/ingest/*` when `ORIGIN_VERIFY` is set, with `/api/health` exempt.

This supersedes the port 8000 consequence in ADR-0004.

## Alternatives Considered

- Keep port 8000 open to all addresses: simpler, but it exposes the origin to the internet and contradicts the network allowlist.
- Put an ALB in front of the instance: adds cost and another resource for one small origin.
- Serve HTTPS on the origin with a certificate: possible, but it adds certificate management without changing the trust model.

## Consequences

- Direct requests from arbitrary internet addresses cannot reach the API on the origin.
- The origin check remains the data-route control inside the allowed network path.
- Local compose keeps port 8000; only the production compose mapping uses port 80.
- Changing the host port means updating both the compose mapping and the CloudFront custom origin port.
