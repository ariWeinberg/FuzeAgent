# PostgreSQL ownership and migration notes

FuzeInfra owns PostgreSQL. FuzeAgent consumes a dedicated database and
least-privilege role through `DATABASE_URL`; it must not package or deploy a
PostgreSQL server. The current deployment contract uses the Kubernetes Secret
`fuzeagent-db` with key `DATABASE_URL`, supplied through FuzeInfra's
credential-handoff workflow.

The FuzeInfra allocation and handoff declaration must be merged and provisioned
before deploying a consumer revision that requires the new Secret. Until then,
the existing FuzeAgent database remains the active source of data.

The former FuzeAgent PostgreSQL Deployment used the `postgres-data-v2` PVC.
Consumer Helm values preserve that claim without a database pod and prevent
Argo CD pruning. Do not delete or repurpose it until `ai_context` has been
copied to the FuzeInfra database and application data/schema have been verified.
This repository change does not perform that migration or cutover.

CI may start disposable PostgreSQL containers for isolated tests. They must
never use production credentials or the shared FuzeInfra database.
