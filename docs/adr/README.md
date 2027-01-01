# Architecture Decision Records

This index lists the decisions that are expensive to reverse. Each record explains the context, the decision and the consequences.

| Number | Title | Status | Date |
| --- | --- | --- | --- |
| 0001 | Use Kafka as the event transport | Accepted | 2026-12-24 |
| 0002 | Use PostgreSQL with PostGIS as the state store | Accepted | 2026-12-24 |
| 0003 | Verify the CloudFront origin with a shared header | Accepted | 2026-12-24 |
| 0004 | Deploy on EC2 with an Elastic IP and CloudFront | Accepted | 2026-12-24 |
| 0005 | Dead-letter rejected events | Accepted | 2026-12-24 |
| 0006 | Exempt the health endpoint from the origin check | Accepted | 2026-12-24 |
| 0007 | Run self-managed Kafka on EC2 instead of MSK | Accepted | 2027-01-01 |
| 0008 | Run PostgreSQL on the instance instead of RDS | Accepted | 2027-01-01 |
| 0009 | Poll the API instead of pushing updates | Accepted | 2027-01-01 |
| 0010 | Deploy in eu-north-1 instead of us-east-1 | Accepted | 2027-01-01 |
| 0011 | Serve the API origin on port 80 behind the CloudFront prefix list | Accepted | 2027-01-01 |
| 0012 | Serve the dashboard on matmadness.mwandairodavid.cv with an ACM certificate | Accepted | 2027-01-01 |
