# Domain Service

Internal service that owns demo business workflows and persistence that do not
belong in the API gateway.

## Owns

- user profile, password verification, avatar metadata/storage
- marketplace product/account/purchase flow
- support ticket, order history, and eSIM status workflows backed by tool-service
- knowledge-base document metadata, MinIO storage, and ingestion handoff
- internal admin-data CRUD for demo seed data

The API gateway keeps the public route shape stable and calls this service over
internal HTTP.
