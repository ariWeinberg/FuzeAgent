# FuzeAgent services

FuzeAgent runs its application services through Docker Compose or Helm. Redis
and RabbitMQ are deployed with the app. PostgreSQL is provided by FuzeInfra;
FuzeAgent must not build or deploy its own PostgreSQL server.

## Local development

Set `DATABASE_URL` in `.env` to the per-service FuzeInfra connection URL and
ensure the Docker network named `FuzeInfra` exists and can reach that service.
Then start the app dependencies and services:

```bash
docker compose up -d rabbitmq redis orchestrator hierarchy-api
```

The credentials are delivered to Kubernetes as the `DATABASE_URL` key in the
`fuzeagent-db` Secret through FuzeInfra's credential handoff. Do not put the
connection URL in source control or logs.

## Database utilities

[`../database_service/README.md`](../database_service/README.md) documents the
one-shot migration, connection-check, and sample-data utilities. The directory
does not contain a database server. Use only an explicitly configured
`DATABASE_URL` from FuzeInfra.

CI's disposable PostgreSQL containers are test dependencies isolated from the
shared and production databases.
