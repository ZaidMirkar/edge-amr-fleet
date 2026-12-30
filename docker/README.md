# Docker

> **Not built or tested**: Docker was not available during development.

```bash
# in the project's main folder
docker compose -f docker/compose.yaml up      # http://127.0.0.1:8000
```

`Dockerfile` builds the dashboard and installs the backend, for amd64 and arm64. `compose.yaml` starts the simulated warehouse and the
dashboard. For one container per real robot see [hardware deployment](../documentation/hardware-deployment.md).
