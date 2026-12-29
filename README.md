# Codex LB

Private Docker Compose deployment with the locally patched application under `source/`.

The initial source snapshot is upstream https://github.com/Soju06/codex-lb at `f8ffbac2099a113fba54dfd8d77774f5bca80ffa`, plus the local changes through `53ae0fbbec20fe5e10d93f6f811d41342b6863c2`.

Local fixes preserve developer context and prewarm replay safety, recognize the Business Pro Lite plan identifier, parse multiline upstream WebSocket errors correctly, and normalize Responses-Lite parallel tool calls. The dashboard displays the internal `prolite` tier as `Pro 200` without changing its quotas or routing.

`Patch-Codex.ps1` also fixes delegated chat permission inheritance when the desktop UI has no cached source permissions. It reads the source chat's current permissions from its owning app server and verifies the host before inheriting them. Missing source state, cross-host creation, and failed reads keep Codex's existing restricted fallback. This applies to new chats created through the patched app; existing chats retain their selected permissions. Prepare the runtime with `./Patch-Codex.ps1 -PrepareOnly`, then reopen Codex through the launcher when active work has finished.

The upstream license and attribution files are retained in `source/`. The previous local clone remains under ignored `codex-lb/` for access to its original Git history. Edit `source/` for future changes.

For native model catalogue discovery, set `api_key_model_discovery = true` under `[features]` in the client's `config.toml` and set `model_catalog_url` under `[model_providers.codex-lb]` to the LB's `/backend-api/codex/models` endpoint. Restart Codex after enabling discovery. Context window values then come from the LB's Model catalogue settings; no Desktop catalogue patch or numeric client context override is needed.

On Windows, `Patch-Codex.ps1` prepares and launches a patched copy of the Codex Store app without changing the installed package. The latest verified Store version is `26.1218.14179.0`. After a Store update, run the script with `-CheckOnly` to check compatibility without preparing a copy or restarting Codex.

## Run locally

Copy `.env.example` to `.env`, set a strong PostgreSQL password, then run:

```powershell
docker compose up -d --build --force-recreate
```

For an existing deployment with PostgreSQL already running, rebuild and restart only the app:

```powershell
docker compose up -d --build --force-recreate --no-deps codex-lb
```

Existing `.data/` and `.data-postgres/` bind mounts are preserved. This repository contains no credentials, encryption keys, databases, backups, or runtime captures. Supply those locally. A fresh clone starts with fresh local data unless existing runtime data is supplied separately.
