# ADR-0005: Dead-letter rejected events

Status: Accepted
Date: 2026-12-24

## Context

Bad schemas, malformed JSON and handler failures will happen. Dropping them hides defects. Blocking a partition stops the pipeline. Retrying forever can loop on the same poison message.

## Decision

Ingest rejections are written to the dead-letter topic and the `dead_letter_events` table. Consumer handler failures are published to the dead-letter topic with the original value and the source topic, partition and offset. Consumers commit only after a successful database transaction, so a failed batch is redelivered.

## Consequences

- Poison messages are isolated and visible in the dead-letter topic and table.
- Replay is possible because the original value and origin are preserved.
- The dead-letter volume needs monitoring. The repository does not ship an automatic replay command.
- A handler that fails repeatedly will keep its batch uncommitted and create lag.