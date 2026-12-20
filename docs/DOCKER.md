# CareerOS with Docker Compose

This deployment runs [account mode](ACCOUNTS.md) in Linux containers on the local machine. Use Docker Desktop or a Docker Engine with Compose v2 or newer. The existing desktop service, .env, browser profiles, Gmail credentials and local data stay separate. Allow outbound HTTPS for the initial build and any user-triggered vacancy search.

## First launch

From the repository root, keep the same Compose project name and working directory across commands. To choose another port, set `$env:CAREEROS_PORT = "18080"` in PowerShell before starting. The default is 8080.

```powershell
docker compose build careeros
docker compose run --rm maintenance accounts add alice
docker compose up -d --wait careeros
docker compose ps
```

Choose a password at the prompts. Open [CareerOS](http://127.0.0.1:8080) using the exact address and selected port. There is no default password. To add an independent editor or a viewer of an existing workspace, run the following commands.

```powershell
docker compose run --rm maintenance accounts add bob
docker compose run --rm maintenance accounts add reviewer --share alice --role viewer
```

Use the same command prefix for `accounts password`, `accounts revoke`, `accounts disable` and `accounts enable` followed by the account name. An invited viewer can read all candidate data in the shared workspace. Administrative access to Docker implies access to all data.

## Operations

- The image builds React with npm ci and includes Node for local Career-Ops scoring. The gateway runs as UID 10001, with a read-only root filesystem, a temporary /tmp, dropped capabilities, and bounded CPU, RAM, processes and logs. Each active workspace uses a worker. Monitor `docker stats` when sizing deployments.
- Only 127.0.0.1 on the host publishes the port. The container listens on its internal network interface to receive forwarded traffic. Keep untrusted containers off this project's Docker network. Do not publish directly to the LAN or internet. There is no TLS termination or proxy trust configuration in this release.
- `GET /healthz` checks HTTP and registry readability. Inspect `docker compose ps` and `docker compose logs --tail 100 careeros`. The restart policy handles process exits unless explicitly stopped. An unhealthy but running process needs investigation. The health check does not restart it.
- Rebuild with `docker compose up -d --build --wait careeros`. Account data persists in the data volume. Sessions end at restart. Verify outstanding operations before retrying them.
- Use `docker compose stop careeros` to stop. Never use `down -v` on a real deployment. It removes volumes.

## Cold backup

Make a backup before updating the image. Schedule downtime. A running gateway holds an exclusive lock, and the maintenance container has no network access. Only maintenance mounts the snapshots volume.

```powershell
docker compose stop careeros
docker compose run --rm maintenance backup
docker compose run --rm maintenance list
docker compose run --rm maintenance verify SNAPSHOT_ID
docker compose up -d --wait careeros
```

Replace SNAPSHOT_ID with the exact ID printed by backup. New snapshots contain one authenticated AES-256-GCM payload. It includes the registry with password digests, jobs databases, applicant and settings JSON, exported resume documents and PNG application proofs. Keep any other files separately. SQLite integrity and manifest checks run in addition to authentication. Legacy unencrypted snapshots remain readable. To migrate one, restore it into a fresh volume, stop the restored gateway and run backup with the same restore override. Verify the new copy before removing originals.

The separate `keys` volume holds `/keys/backup.key`. Preserve this key independently on protected offline storage. On another host restore it with owner 10001 and mode 0600 before verification. Losing the key can make all encrypted snapshots unusable. Anyone with both volumes can decrypt backups. Working files and temporary copies still require host disk protection. Monitor space on both volumes. Cold backups have no automatic pruning or scheduling.

## Restore to a new volume

Verify first. Restore refuses an existing accounts directory. The override selects a new data volume named after the project and snapshot. It keeps the original data volume intact.

```powershell
$env:RESTORE_ID = "SNAPSHOT_ID"
docker compose run --rm maintenance verify $env:RESTORE_ID
docker compose stop careeros
docker compose -f compose.yaml -f compose.restore.yaml run --rm maintenance restore $env:RESTORE_ID
docker compose -f compose.yaml -f compose.restore.yaml up -d --wait careeros
```

Log in and inspect the recovered workspaces. While using the restored volume keep RESTORE_ID and both compose files on all commands. To switch back, stop the recovered service with both files, then use `docker compose up -d --wait careeros` without the override. Changes on these two volumes do not synchronize.

## Testing

`python -m tests.container_smoke` builds an isolated, randomly named Compose project. It checks login, a profile write, restart, token invalidation, backup refusal while active, integrity verification and recovery to a second volume. It removes its own test containers and volumes. `python -m unittest tests.test_space_backup` covers corrupted files and refusal to overwrite existing data.
