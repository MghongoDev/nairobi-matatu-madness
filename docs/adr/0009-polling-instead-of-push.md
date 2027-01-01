# ADR-0009: Polling instead of push

Status: Accepted
Date: 2027-01-01

## Context

The dashboard polls the read API for vehicle positions. A push stream would remove the polling delay and reduce requests, but it needs a persistent connection, a server-side fan-out and a reconnect story. The read API is already cacheable for three seconds, and the map updates every five seconds.

## Decision

Keep polling GET /api/vehicles/latest every five seconds. Use CloudFront caching so repeated viewers hit the edge. Add server-sent events only if the polling delay becomes a product requirement.

## Alternatives Considered

- Server-sent events: a persistent stream from the API to the browser. It removes the polling delay but adds connection and reconnect handling.
- WebSocket: bidirectional and more state than this dashboard needs.
- Long polling: more requests per update, not fewer.

## Consequences

- The map updates on a five-second cycle. Positions older than that are not shown.
- CloudFront serves most viewer requests from the edge, so the instance handles fewer requests.
- The API stays stateless per request, which keeps the compose deploy and the resize simple.