# Private VPS release candidate
This is a single-user prototype, not a public SaaS. Do not attach a public Coolify domain or reverse proxy. No staging required; deploy only as a private owner-access container, isolated from existing TAKATAK apps. This package has no cloud billing integration.

## On the authorized VPS
Check available memory, disk and whether port 8765 is already occupied. Clone the repository (or use an existing clean checkout), checkout the verified release commit from main, and run:

    docker compose config
    docker compose up -d --build
    docker compose ps
    curl --fail http://127.0.0.1:8765/healthz

Connect from your workstation using an existing authorized SSH login:

    ssh -N -L 8765:127.0.0.1:8765 USER@YOUR_VPS

Open http://127.0.0.1:8765 locally. Import a short owned video, analyze it, export an original and a vertical clip, play both and verify dimensions/audio/captions. No passwords or keys in GitHub. The container is non-root, has a read-only root filesystem, a bounded temporary filesystem, and CPU/memory limits. Media and jobs are ephemeral and lost on restart; the 2 GiB temporary filesystem may fill on large batches. The standard image does not install Whisper or Ollama. Do not upload untrusted third-party media to this prototype.

## Rollback
Download required exports first. Run docker compose down to remove the service; no other application is changed.

## Before public SaaS
Require authentication and workspace ownership enforcement for every resource; media sandboxing and network egress controls, disk quotas, persistent storage, durable worker queue, cancellation and job limits, security/load review, TLS, account/billing integration and real model validation. Public deployment is not approved by this package.

## Optional persistent project storage
For a private owner-only deployment, use `docker compose -f compose.yaml -f compose.persist.yaml up -d --build`. This creates a named volume at /data. Explicit Save stores the edit manifest and soundtrack snapshot; sources and exports remain on disk until deletion. This volume is NOT size-limited by Compose; monitor available space, back it up and use a dedicated quota-limited filesystem before larger workloads. Do not run `down -v` unless deliberately deleting project data. Default Compose without the overlay remains ephemeral. No public access is supported.

## Render resource limits
The private main export queue runs one FFmpeg process at a time. With persistent storage, waiting exports resume on startup using their accepted edits and existing quota reservations. Stop or finish active encodes before planned maintenance. QHD/4K presets are CPU intensive and limited to 120/60 seconds respectively. The default 2 CPU / 3 GiB container limit is deliberately conservative and may fail on demanding sources; verify available capacity before changing limits. No public worker isolation or quota accounting yet.

## Owner access protection
Use the owner overlay for an authenticated private instance, through an SSH tunnel only. From the authorized VPS shell, provision a unique random password of at least 24 characters without committing or pasting it into shared logs, export C4PCUT_OWNER_PASSWORD, then use `docker compose -f compose.yaml -f compose.persist.yaml -f compose.owner.yaml up -d --build`. Browser credentials: user `owner`, your provisioned password. The secret is available to the Docker administrator; use a trusted host and protect backups. Health checks remain anonymous but expose no project data. Local-only default configuration is unchanged. Basic authentication is not SSO, tenant isolation, a public TLS configuration, or billing; do not expose the port publicly. CSP prohibits framing the editor; future Studio integration must use a separate authorized navigation or a reviewed integration contract.

## Optional render-attempt quota
Set C4PCUT_MONTHLY_RENDER_SECONDS to an explicitly chosen nonnegative integer and add compose.quota.yaml to the private Compose command. The default is unlimited attempt seconds, not unlimited server capacity. The SQLite ledger follows /data when persistence is enabled. Run only one instance per storage root; interrupted attempts remain counted. No external billing or customer quotas are connected.

## Private workspace mode (optional)
Use a dedicated private persistent storage root and a trusted admin-provisioned JSON file (maximum eight workspace slugs). Each record contains password_sha256 (64 lowercase hex digits, SHA-256 of a unique random high-entropy password of at least 24 characters) and optional monthly_render_seconds (integer or null). Generate digests locally without putting passwords in Git or command history, e.g. python -c 'import getpass,hashlib; print(hashlib.sha256(getpass.getpass().encode()).hexdigest())'. Protect the config and ensure container UID 10001 can read it. Use separate browser profiles for different workspaces because HTTP Basic credentials are cached per origin. Export C4PCUT_WORKSPACES_FILE as the absolute config path, then use docker compose -f compose.yaml -f compose.workspaces.yaml up -d --build. Do not combine with owner or global quota overlays. Existing owner projects remain separate and are not migrated. Use a quota-limited filesystem for total storage and keep the service private via SSH tunnel. This is app-level namespace isolation, not separate OS sandboxes, public TLS or enterprise SSO. A compromised worker could still access the shared data volume. Restart to apply configuration changes.

## Gateway mode (disabled by default)
Receiver-side only. Do not configure a public domain or expose this mode until trusted gateway issuance, authentication, entitlement validation and secure transport are verified. Private workspace mode plus both mapping/key files are required; no Basic fallback. See docs/STUDIO_INTEGRATION.md for exact contract. Never commit key material or map private client IDs in public GitHub.

Gateway protocol v2 requires signed body digest and durable nonce database. Keep the data root persistent and private. Body staging adds temporary disk use (up to one 250 MB video) and a bounded upload slot; keep adequate headroom. Do not enable public ingress.

Private workspace config may include capabilities: {max_output_edge:1280|max 4096 (one of 1280,1920,2560,3840,4096),max_render_seconds:integer 1–600,max_projects:integer 1–8,qualities:[compact,standard,high] (nonempty subset),features:[transcribe,ollama,clipper,music,animated_captions,studio_pack] (subset)}. Example values are resource limits, not approved plan allowances. Omit capabilities to preserve existing private behavior. Restart after config changes. Limits restrict new operations, not old exports or project deletion. The session API reports the configured policy. No signed plan mapping or public deployment yet.

Gateway v3 requires C4PCUT_PLAN_PROFILES_FILE as a private JSON file with exactly free, standard, pro keys. Each contains capabilities as documented above and explicit monthly_render_seconds (0–999999999). Values must be chosen and approved before use. No default profiles are supplied. Existing local workspace mode remains unchanged. Gateway refuses missing profiles and old v2 assertions. Configure only a reviewed private instance; no public deployment.

## Media process confinement
FFmpeg/ffprobe children are confined by `sandbox.py` (see README). The server prints `C4PCUT media sandbox: {...}` at startup; `network_namespace: false` is expected under Docker's default seccomp profile. `C4PCUT_RENDER_NETNS=required` makes startup fail unless the empty network namespace is available. Invalid `C4PCUT_RENDER_*` values stop startup. Separate render workers, container egress rules and disk quotas are still required before public service.


## Private release verification and recovery
Run `python tests/test_private_release.py -v` on a development or CI host with FFmpeg, ffprobe and port 8765 free. The test starts its own loopback server with a temporary owner password and fresh storage. It verifies import, analysis, saving, original and vertical playback by decoding the streams, captions, authentication and retrieval after a process restart. An occupied port fails the test before any HTTP request. Run the separate VPS checks above on the approved host after release.

A single process holds the persistent data directory lock. Waiting main exports are recorded in the existing private usage database alongside the attempt reservation. Keep the database and all media together during backups. On restart the server validates each waiting request against its workspace, media, configured plan and duration. Rejected recovery attempts appear as failed. Already claimed renders count as interrupted, retain their original attempt and require an explicit new render to try again. The status endpoint returns failed with reason interrupted for those IDs. Selecting a project exposes its last available MP4, including exports from unsaved imports. The link can refer to the preceding successful render if the latest attempt failed.

A clean shutdown cancels the active encode and retains waiting jobs on persistent storage. Temporary storage still expires with the process. The queue serves one host. Separate worker hosts, container egress policy and volume capacity still require their own verification.

## Optional isolated encoder

For a private installation, append `-f compose.worker.yaml` to the Compose file list after the owner and persistence overlays. Keep the SSH tunnel and loopback binding. Validate with `docker compose -f compose.yaml -f compose.persist.yaml -f compose.owner.yaml -f compose.worker.yaml config --quiet` so resolved credentials stay out of logs. Never share a socket volume across separate installations.

The API stays responsible for authentication, validation, the queue, usage and publication. When `C4PCUT_WORKER_SOCKET` is configured, timeline and Auto Clipper encodes must use that private Unix socket. Connection failure ends the attempt, keeps the preceding export and consumes the existing reservation. Removing the overlay restores local encoding for future attempts. It does not automatically retry failed work.

The worker has a separate 2 CPU / 3 GiB budget, no external network, no published port, no owner credentials and no project volume. Only its socket directory is mounted on the API side, read-only. Both processes run as UID 10001. The image prepares the directory with mode 0700 for first use. A mismatched directory mode stops worker startup. Check that the socket has mode 0600 and that the API can connect. A socket health check alone does not prove an encode succeeds.

Only the edit state, source and referenced assets cross the socket. The worker revalidates its own copies. Files are streamed in bounded chunks to a per-request temporary directory. The worker overlay caps output at 1024 MiB within its 2 GiB tmpfs. Memory pressure or low disk space on the API side can still end an attempt. Closing the client connection stops an active encode. The API checks the result before publishing the MP4 and subtitle. Keep enough host capacity for both services.

Run the following on an isolated development host with Docker Compose and a fresh test project name. It exercises a disposable API process with local encoding disabled and verifies a trimmed movie and embedded captions. This test uses no stored credentials, production data or published port.

    export COMPOSE_PROJECT_NAME=c4pcut-worker-ci
    export COMPOSE_FILE=compose.yaml:compose.worker.yaml
    docker compose build
    docker compose run --rm -T c4pcut python - < integration/worker_smoke.py
    docker compose down

The private worker processes one encode at a time. Auto Clipper exports still run synchronously, charge their own attempt and keep the main MP4 unchanged. Import, analysis, thumbnail generation, probes and clip selection still run in the API container under the existing media controls. Verify their isolation, storage quotas, egress, real hardware capacity and account integration separately before any public release.
