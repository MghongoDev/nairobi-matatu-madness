# ADR-0003: Verify the CloudFront origin with a shared header

Status: Accepted
Date: 2026-12-24

## Context

At the time of this decision the security group allowed port 8000 from any address. Without a check, anyone who found the instance address could call the API directly and skip CloudFront. CloudFront can attach a secret header to origin requests.

## Decision

When `ORIGIN_VERIFY` is set, the API requires the `x-origin-verify` header on `/api/*` and `/ingest/*`. It compares the header with a constant-time check. It exempts `/api/health` and loopback callers. CloudFront forwards the stored secret to the origin.

## Alternatives Considered

- Restrict the security group to CloudFront address bands: the bands change and the rule becomes brittle.
- Require a CloudFront signed URL or cookie: more moving parts for a JSON API.

## Consequences

- Direct-to-instance data calls return 403 without the header.
- Terraform generates the secret and stores it in SSM. A leak requires rotation.
- The health endpoint stays available for probes and does not expose data.
- Loopback callers bypass the check, which is useful for container probes but means the API must not rely on the check for local trust.