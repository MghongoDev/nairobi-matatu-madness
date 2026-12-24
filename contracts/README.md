# Contract compatibility

The JSON files in this directory describe the event payloads. The envelope schema
describes the wrapper, and each payload schema describes the data object for one
event type. The examples in contracts/examples/ show valid payloads.

The compatibility rule is:

- Adding an optional field is compatible. Consumers ignore fields they do not know.
- Removing a field, renaming a field, changing its type, or changing its meaning is a breaking change. Publish a new topic version, such as mobility.vehicle-location.v2.
- Producers must not remove or reinterpret a field in a minor release. Keep the old meaning until the new topic version is live.

A breaking change requires a new topic version. The producer publishes to the new
version, and consumers move to it when they are ready. The old version stays
available until the migration is complete.