# D16 and C24 · Workspace accounts

Use account mode to give people separate local workspaces, or deliberately share one workspace with a colleague. The normal desktop launcher still opens the original trusted workspace. A profile inside a workspace represents a candidate. It never grants access to a different workspace.

## Operator setup

From the repository root with the Python environment activated, create the first editor and start the gateway.

```powershell
python -m job_studio.accounts add alice
.\start_job_studio.bat --accounts
```

Choose a unique password of 12 to 256 characters at the hidden prompts. Open the printed loopback address in a browser. The gateway does not open a privileged tab. On other platforms use `python -m job_studio.accounts serve`. To pick a specific port run `python -m job_studio.accounts serve --port 53211`.

Use a second terminal for account administration. The following examples create an independent workspace for Bob, then give a reviewer read access to Alice's workspace.

```powershell
python -m job_studio.accounts add bob
python -m job_studio.accounts add reviewer --share alice --role viewer
python -m job_studio.accounts revoke reviewer
python -m job_studio.accounts password bob
python -m job_studio.accounts disable reviewer
python -m job_studio.accounts enable reviewer
```

An explicit `--share alice` without `--role viewer` grants editing rights. Only share with someone allowed to read **all** data in that workspace, including candidate details, notes and CV content. Revoke invalidates existing sessions. Disable also prevents login. Neither deletes workspace files. Password changes invalidate prior sessions. Administrative operations run under the trusted OS account.

The default root is `~/.careeros-accounts`. Use the same `--root PATH` before each subcommand to override it. Restrict the root to the service OS account. Keep it outside the repository. Each space has an opaque directory under `spaces/` with its own jobs database, profiles, CRM, settings and CV edits. The registry stores salts, scrypt digests, membership and account versions in `accounts.sqlite3`. Back up the entire root with the service stopped and protect backups like live data. Existing desktop files are neither imported nor exposed. Do not copy a desktop database containing host paths or mailbox credentials into the service.

## Access and boundaries

| Capability | Viewer | Editor |
|---|---|---|
| Read workspace profiles, vacancies, preferences, CV, CRM and recommendations | Yes | Yes |
| Collect public jobs from built-in sources and stop a collection | No | Yes |
| Edit profiles, drafts, local CV text and CRM stages | No | Yes |
| Use desktop secrets, arbitrary host CV paths, mail delivery, live applications, custom feeds, AI keys, browser automation, MCP or desktop recovery | No | No |

The server enforces the route policy even when a shared React component still displays an unavailable control. Viewer requests can trigger internal cache updates or history reconciliation. Account workers run in separate spawned processes with scoped data directories and a private pipe. They do not expose a Studio port. One worker stays alive for each accessed space until shutdown. A worker failure does not retry the operation. Check state before deciding to repeat a write.

Sessions live in server memory for at most eight hours. A browser keeps the bearer token in session storage. Logout invalidates the current token. Restart invalidates all tokens. The gateway checks current account status on each request. Failed logins are limited to five per name and forty overall per minute. At most two password derivations run concurrently. Allow about 128 MiB of memory per derivation.

## Deployment limits

The native launcher binds only to 127.0.0.1. [Docker Compose](DOCKER.md) publishes the container port on host loopback only. The gateway requires the matching Host and POST Origin, and sends no cross-origin permissions. Do not expose it directly on a network. Process separation protects application routing but does not sandbox arbitrary code or prevent access by someone controlling the host OS account. Use separate browser profiles on a shared device and log out when done. Do not give untrusted users access to the operator shell.

Before remote deployment, design TLS, proxy and origin validation, isolation of host resources, per-user external credentials, backup/restore and resource limits. The desktop MCP endpoint remains attached to the original local service.

## Verification

Run `python -m unittest tests.test_accounts` and `python -m tests.browser.accounts`. Both use temporary accounts, including names with the same candidate ID in different workspaces. The browser test checks login, reload, logout and remote revocation.

### Local boundary and remote deployment gate

| Mode | Allowed access | Blocked operations |
| --- | --- | --- |
| Desktop | Trusted local user, local MCP | External network clients |
| Account viewer | Read-only workspace routes and queries | Edits, sending, operator credentials |
| Account editor | Viewer routes plus allowlisted workspace edits | Desktop integrations, operator routes, unrelated workspaces |
| Operator | Local account CLI and offline maintenance | No operator API on the gateway |

The account gateway rejects foreign origins and forwarding headers. Keep Docker port publishing on 127.0.0.1. A container listener on a shared Docker network is reachable by its peers, so keep untrusted containers off that network. Do not tunnel or proxy this gateway to the internet.

Remote service is outside this configuration. Before enabling it, use a separate deployment with a TLS terminator, automatic certificate renewal and expiry alerts. Restrict its private upstream to that proxy, strip client forwarding headers, configure exact trusted origins and reject direct upstream traffic. Isolate tenant processes, storage, backup keys and OAuth credentials. Require a deployment review covering certificate failure, cross-workspace access, rate limits, revocation, redacted logs and an isolated restore drill.
