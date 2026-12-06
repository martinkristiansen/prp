# Production Deployment Runbook (Proxmox + Caddy + Authentik + GitHub)

This runbook walks through preparing and operating **Personal Resource Planner (PRP)** in production across your **GitHub repository** and **Proxmox VE server** (with isolated LXC containers for **Caddy**, **Authentik**, and **PRP**).

---

## 1. Architecture Overview

- **Caddy Container (Existing LXC):** Terminates HTTPS (`https://prp.yourdomain.tld`), enforces authentication via Authentik's `forward_auth` outpost, injects `X-PRP-Proxy-Secret` + verified identity headers (`Remote-Subject` / `X-Authentik-Uid`), and proxies traffic to `<PRP_LXC_IP>:8000`.
- **Authentik Container (Existing LXC):** Provides SSO authentication via a **Proxy Provider** (`Forward auth - single application`) bound to the **Embedded Outpost**.
- **PRP Container (New Dedicated LXC):** Runs Docker Compose (`docker-compose.prod.yml`) with:
  - `prp-app`: Multi-stage container serving both the compiled React SPA (`frontend/dist`) and Flask REST API (`/api/*`, `/health`) via Gunicorn on port `8000`. Automatically runs `alembic upgrade head` and `scripts/bootstrap_prod.py` on startup, and mounts the persistent `prp_uploads_data` volume at `/data/uploads` (`PRP_UPLOADS_DIR=/data/uploads`) for space-isolated WebP media and thumbnails.
  - `prp-postgres`: Dedicated `postgres:16-alpine` container isolated on an internal Docker network (`prp_internal`) with persistent storage (`prp_postgres_data`).
  - `prp-backup`: Automated daily `pg_dump` service writing compressed `.sql.gz` backups into `/opt/prp/backups` with 14-day retention pruning.

---

## 2. Step-by-Step Preparation Guide

### Phase A: Push Code to Your GitHub Repository

1. **Create or Fork a Repository on GitHub:**
   - Go to [https://github.com/new](https://github.com/new)
   - Repository name: `personal-resource-planner` (or your preferred name)
   - Visibility: **Public** or **Private** (configure a deploy key below if private)
   - Leave "Add a README file" unchecked (since the repo already exists locally).

2. **Push `main` and Tags from Your Local Machine:**
   ```powershell
   git remote add origin git@github.com:martinkristiansen/prp.git
   git push -u origin main --tags
   ```

---

### Phase B: Configure Authentik (First-Time App Setup)

Log in to your Authentik Admin UI (`https://auth.yourdomain.tld/if/admin/`):

1. **Create the Proxy Provider:**
   - Go to **Applications -> Providers -> Create** -> Choose **Proxy Provider**.
   - **Name:** `PRP Proxy Provider`
   - **Authorization flow:** `default-provider-authorization-implicit-consent` (or explicit consent).
   - **Mode:** Select **Forward auth (single application)**.
   - **External Host:** `https://prp.yourdomain.tld` (must match the exact public URL in Caddy).
   - Click **Finish**.

2. **Create the PRP Application:**
   - Go to **Applications -> Applications -> Create**.
   - **Name:** `Personal Resource Planner`
   - **Slug:** `prp`
   - **Provider:** Select `PRP Proxy Provider`.
   - Click **Create**.

3. **Bind the Application to the Embedded Outpost:**
   - Go to **Applications -> Outposts**.
   - Click **Edit** on `authentik Embedded Outpost`.
   - Under **Applications**, select `Personal Resource Planner` so it is included in the active outpost.
   - Click **Update**.

4. **Note Your Authentik User UID (`INITIAL_ADMIN_SUBJECT`):**
   - Go to **Directory -> Users** and click on your admin user.
   - Copy the **UID** field (a 64-character hex string or UUID issued by Authentik).
   - You will set `INITIAL_ADMIN_SUBJECT=<this-uid>` in `/opt/prp/.env` so PRP binds `OWNER` permissions to your Authentik account.

---

### Phase C: Provision the PRP LXC Container on Proxmox

1. **Create the LXC in Proxmox VE Web UI:**
   - **Template:** Debian 12 (Bookworm) or Ubuntu 24.04 LTS.
   - **Unprivileged container:** Checked (`Yes`).
   - **Nesting:** Under **Options -> Features**, ensure **Nesting** (`nesting=1`) is enabled.
   - **Resources:** 2 vCPUs, 2048 MB RAM, 20 GB Disk.
   - **Network:** Static IP on the same bridge/VLAN as Caddy, Authentik, and Home Assistant (e.g., `192.168.1.50/24`).
   - **Backups:** Add the new LXC ID to your scheduled Proxmox **Datacenter -> Backup** job (or Proxmox Backup Server).

2. **Install Docker & Git inside the PRP LXC:**
   ```bash
   apt update && apt upgrade -y
   apt install -y ca-certificates curl git gnupg openssl
   curl -fsSL https://get.docker.com | sh
   systemctl enable --now docker
   ```

3. **Create an SSH Deploy Key for GitHub** *(optional for public repositories; required if cloning a private fork)*:
   ```bash
   ssh-keygen -t ed25519 -C "prp-proxmox-prod" -f /root/.ssh/id_ed25519 -N ""
   cat /root/.ssh/id_ed25519.pub
   ```
   - Copy the output of `cat /root/.ssh/id_ed25519.pub`.
   - In your GitHub repository -> **Settings -> Deploy keys -> Add deploy key**:
     - Title: `Proxmox PRP Production LXC`
     - Key: Paste the public key
     - Leave **Allow write access** unchecked -> Click **Add key**.

4. **Clone the Repository & Configure `.env`:**
   ```bash
   git clone git@github.com:martinkristiansen/prp.git /opt/prp
   cd /opt/prp
   cp .env.production.example .env
   chmod 600 .env
   ```
   - Generate secrets and edit `/opt/prp/.env`:
     ```bash
     echo "PRP_PROXY_SECRET:  $(openssl rand -hex 32)"
     echo "POSTGRES_PASSWORD: $(openssl rand -hex 24)"
     nano /opt/prp/.env
     ```
   - Fill in:
     - `PRP_PROXY_SECRET` (save this value for Caddy in Phase D)
     - `POSTGRES_PASSWORD`
     - `PRP_ALLOWED_ORIGINS=https://prp.yourdomain.tld`
     - `INITIAL_ADMIN_SUBJECT=<your Authentik User UID from Phase B>`
     - `INITIAL_ADMIN_EMAIL=<your email>`
     - `PRP_ALLOW_PRIVATE_HA=1`
     - `PRP_HA_TRUSTED_ENDPOINTS=<your Home Assistant IP or hostname>`

5. **Build and Launch the Production Stack:**
   ```bash
   cd /opt/prp
   docker compose -f docker-compose.prod.yml up -d --build
   ```
   - Check logs and health:
     ```bash
     docker compose -f docker-compose.prod.yml logs -f prp-app
     curl -fsS http://127.0.0.1:8000/health
     ```

---

### Phase D: Configure Caddy Reverse Proxy

1. In your **Caddy LXC container**, open `/etc/caddy/Caddyfile` and add the site block from `deploy/Caddyfile.example`:
   ```caddyfile
   prp.yourdomain.tld {
       reverse_proxy /outpost.goauthentik.io/* http://<AUTHENTIK_LXC_IP>:9000

       route {
           forward_auth http://<AUTHENTIK_LXC_IP>:9000 {
               uri /outpost.goauthentik.io/auth/caddy
               copy_headers {
                   X-Authentik-Uid>Remote-Subject
                   X-Authentik-Username>Remote-User
                   X-Authentik-Email>Remote-Email
                   X-Authentik-Uid
                   X-Authentik-Username
                   X-Authentik-Email
               }
               trusted_proxies private_ranges
           }

           reverse_proxy http://<PRP_LXC_IP>:8000 {
               header_up X-PRP-Proxy-Secret "<YOUR_PRP_PROXY_SECRET>"
           }
       }
   }
   ```

2. Validate and reload Caddy:
   ```bash
   caddy validate --config /etc/caddy/Caddyfile
   systemctl reload caddy
   ```

3. Open `https://prp.yourdomain.tld` in your browser:
   - Caddy will redirect you to Authentik to sign in.
   - Upon login, Authentik redirects back to `https://prp.yourdomain.tld`, and PRP resolves your `OWNER` session automatically.

---

## 3. Day-2 Operations: Updating & Restoring

### Deploying Code Updates from GitHub
Whenever you push new commits to `main` on GitHub, update production on the PRP LXC with:
```bash
cd /opt/prp
git pull origin main
docker compose -f docker-compose.prod.yml up -d --build
```
The container entrypoint automatically runs any new Alembic migrations (`alembic upgrade head`) and verifies the database bootstrap before starting Gunicorn.

### Verifying & Restoring Backups (Database & Uploaded Media)
- **Backup Format & Health Monitoring:**
  - `prp-backup` creates validated PostgreSQL custom-format dumps (`prp_<db>_<timestamp>.dump` via `pg_dump -Fc -Z 9`) paired with uploaded media archives (`prp_uploads_<timestamp>.tar.gz` from `prp_uploads_data:/data/uploads:ro`).
  - Every archive is written to a temporary file, validated (`pg_restore --list` and `tar -tzf`), and published atomically. Failed backup cycles **never** prune older valid backups.
  - Monitor container health (`docker inspect --format='{{.State.Health.Status}}' prp-backup`) and `/opt/prp/backups/.last_status.json` / `.last_success_epoch`.
  - **Consistency note:** Because PostgreSQL dumps and media tarballs are taken sequentially while the app is live, an image uploaded mid-cycle may appear in the media tarball without a DB row (harmless orphan). For zero-skew snapshots prior to major schema migrations, stop `prp-app` briefly before triggering a manual backup.
- **Inspect Daily Backups & Status:**
  ```bash
  ls -lh /opt/prp/backups/
  cat /opt/prp/backups/.last_status.json
  ```
- **Trigger an Immediate One-Shot Manual Backup (DB + Media):**
  ```bash
  docker compose -f docker-compose.prod.yml exec prp-backup /tmp/backup_db.sh --once
  ```
- **Restore from a Validated Custom-Format Backup Archive (`.dump` + Paired Media):**
  > Stop `prp-app` before restoring production data to avoid concurrent writes during restore.
  ```bash
  docker compose -f docker-compose.prod.yml stop prp-app
  docker compose -f docker-compose.prod.yml exec -T postgres \
    sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner --no-acl' \
    < /opt/prp/backups/<backup_file>.dump
  ```
  Restore the matching uploaded media archive (`prp_uploads_<timestamp>.tar.gz`) and restore ownership to the unprivileged container user (`10001:10001`):
  ```bash
  docker run --rm -v prp_prp_uploads_data:/data -v /opt/prp/backups:/backups alpine \
    sh -c 'rm -rf /data/* && tar xzf /backups/<uploads_archive>.tar.gz -C /data && chown -R 10001:10001 /data'
  docker compose -f docker-compose.prod.yml start prp-app
  ```
- **Maintenance-Window Migration Procedure (`OD-13` / `RISK-003`):**
  For major schema upgrades (e.g., pre-`011` -> `head` or any migration touching identity/ledger tables):
  1. Stop `prp-app` (`docker compose -f docker-compose.prod.yml stop prp-app`).
  2. Trigger a zero-skew backup (`docker compose -f docker-compose.prod.yml exec prp-backup /tmp/backup_db.sh --once`).
  3. Run pre-flight identity audit (`python scripts/migrate_user_identities.py --audit-preflight --strict`).
  4. Apply migrations (`alembic upgrade head && alembic check`).
  5. Note: Destructive downgrades on `013_passive_rewards` and `015_drop_legacy_users` fail closed when passive or lifecycle data exists; restore from the pre-upgrade `.dump` backup instead of downgrading in place.
  6. Start `prp-app` (`docker compose -f docker-compose.prod.yml start prp-app`).
- **Legacy Pre-Hardening `.sql.gz` Restore (for older dumps created before custom-format migration):**
  ```bash
  gunzip -c /opt/prp/backups/<legacy_backup>.sql.gz | \
    docker compose -f docker-compose.prod.yml exec -T postgres \
    sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1'
  ```
- **Repeatable Disposable Restore Verification:**
  Use `scripts/verify_restore.sh <backup_file>` against a **disposable** PostgreSQL database (target DB name must include `test`, `verify`, or `restore`; the script refuses production DB names) to validate restore integrity, `alembic_version`, core tables, and both `events` and `reward_ledger` append-only triggers (update/delete + truncate + negative DML assertions).
