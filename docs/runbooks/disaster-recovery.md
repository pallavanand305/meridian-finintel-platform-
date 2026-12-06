# Runbook: disaster recovery

## Targets
- **RPO** <= 15 minutes, **RTO** <= 2 hours for the query path.
- Priority: restore auth (control plane) -> query (vectors/cache) -> ingestion/graph.

## Backups
| Store | Mechanism | Retention |
| --- | --- | --- |
| Postgres (RDS) | automated backups + PITR, Multi-AZ | 35 days (prod) |
| S3 raw/parsed | versioning + cross-region replication, SSE-KMS | lifecycle policy |
| Qdrant | scheduled snapshots to S3 | 30 days |
| Neo4j | scheduled dumps to S3 | 30 days |
| Redis | ephemeral; AOF where queue durability is required | 7 days |
| Terraform state | versioned, encrypted S3 + locking | indefinite |

## Restore sequence
1. Declare incident; freeze deploys and ingestion.
2. Provision/verify network, EKS and secrets (Terraform plan/apply from last good state).
3. Restore Postgres to a point in time; validate tenants/auth.
4. Restore Qdrant snapshot and Neo4j dump; point services at restored endpoints.
5. Warm caches; replay any unprocessed queue/DLQ events (idempotent).
6. Run smoke + golden query tests; verify citations and tenancy isolation.
7. Re-enable ingestion and deploys; monitor SLOs for 24h.

## Failover
Prefer Multi-AZ within a region. For region loss, recreate from Terraform in the
secondary region using replicated S3 and backups; DNS/Route53 failover to the new ALB.
Document actual measured RTO/RPO after each drill.

## Drills
Quarterly restore drill in a non-prod account; record time-to-restore and gaps.
