# Cloud Run Workload & Runtime Decision Card (Exam Section 4.2)

## 1. Cloud Run Resource Types (Verified 2026-11-26)

| Resource | Endpoint / Trigger | Scaling / Billing | Limit |
|---|---|---|---|
| Services (GA) | HTTPS/gRPC `*.run.app` | Auto 0..N; req/inst | 60m |
| Jobs (GA) | Manual/Sched/Workflows | <=10k tasks; inst | 168h* |
| Worker Pools | None (no HTTP or port) | Manual>=1 / CREMA | Cont. |
| Instances (Pr) | Singleton URL | 1 inst; shared CPU | 7d |

*Jobs GPU task timeout is 12 h (Preview). Non-GPU tasks live-migrate.

### Kestrel Workload Mapping
- Services     : Real-time Dispatch chat, A2A agent, Streamable HTTP MCP.
- Jobs         : Nightly 4-hour 50k parcel audit, batch evals, migrations.
- Worker Pools : Continuous Kafka / Pub/Sub pull / RabbitMQ queue workers.

## 2. Cloud Run vs Agent Runtime vs GKE (Deciding Constraint)

| Pick Runtime | When the Scenario Requires |
|---|---|
| Agent Runtime | Managed Sessions, Memory Bank, Agent ID; zero ops |
| Cloud Run | Custom container / MCP server, scale-to-zero, VPC/IAM |
| GKE | Full K8s control, custom GPU pools, StatefulSets, CNI |

## 3. Private Cloud Run Security & Session Checklist

1. Auth      : `--no-allow-unauthenticated` + IAM `roles/run.invoker`.
2. Ingress   : `--ingress=internal` or `internal-and-cloud-load-balancing`.
3. Identity  : Dedicated `--service-account` (`roles/aiplatform.user`,
               `roles/cloudsql.client`, `secretmanager.secretAccessor`).
4. VPC / SQL : Direct VPC egress (`--network`, `--subnet`, `--vpc-egress`)
               or Cloud SQL Auth Proxy (`--add-cloudsql-instances`).
5. Sessions  : Set `--session_service_uri` (`postgresql+asyncpg://...` or
               `agentengine://<id>`). Never default `memory://` in prod.

## 4. Four Named Exam Section 4.2 Cloud Run Traps

- Trap 1 (In-Memory Session Loss): Omitting `--session_service_uri` loses
  all state on scale-to-zero or restart. `--session-affinity` is ONLY
  best-effort and does NOT protect conversation state!
- Trap 2 (One-Hour Request Cap): Cloud Run Services abort HTTP requests at
  60 minutes (3600s). Move multi-hour runs to Jobs (168h) or Worker Pools.
- Trap 3 (Public Exposure): `--allow-unauthenticated` lets anyone burn
  model quota and invoke agent tools. Always require IAM OIDC invoker.
- Trap 4 (Cloud SQL Idle IPv4 Cost): Stopping `db-f1-micro` STILL charges
  $0.01/hr for an idle public IPv4. Always DELETE lab DBs for $0.00/hr.
