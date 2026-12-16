# Private VPS release candidate
This is a single-user prototype, not a public SaaS. Do not attach a public Coolify domain or reverse proxy. No staging required; deploy only as a private owner-access container, isolated from existing TAKATAK apps. This package has no cloud billing integration.

## Sur le VPS privé confirmé

Cette procédure s’applique à un hôte déjà identifié et autorisé pour C4PCUT. Le dépôt ne désigne aucun hôte VPS ni application Coolify. Ne pas choisir une cible par approximation, ajouter un domaine public ou reprendre les volumes d’une autre application.

1. Utiliser une copie de travail dédiée et propre au commit de mise en service approuvé. Relever le SHA complet avec `git rev-parse HEAD` et la CI correspondante.
2. Vérifier la disponibilité du port 8765, le budget mémoire et disque du serveur, le volume de données dédié et les sauvegardes. Le volume de données Compose n’a pas de quota de stockage intégré.
3. Utiliser la configuration propriétaire déjà provisionnée. Si elle est indisponible, arrêter avant le lancement. Éviter d’imprimer les valeurs résolues de Compose, les secrets ou les variables d’environnement dans les preuves.
4. Garder le même nom de projet et les quatre fichiers Compose pour les opérations. Le fichier Compose de base seul sert à l’essai local. Il ne configure ni authentification propriétaire, ni persistance de projets, ni worker isolé.

Valider la configuration avant le lancement. Exécuter la commande de lancement uniquement sur la cible privée autorisée.

```sh
export COMPOSE_PROJECT_NAME=c4pcut-private
export COMPOSE_FILE=compose.yaml:compose.persist.yaml:compose.owner.yaml:compose.worker.yaml
docker compose config --quiet
docker compose up -d --build
docker compose ps
docker compose port c4pcut 8765
curl --fail --silent --show-error --max-time 5 http://127.0.0.1:8765/healthz
```

Pour une installation C4PCUT déjà identifiée, utiliser son nom de projet confirmé à la place de l’exemple. L’adresse publiée doit être `127.0.0.1:8765` et la sonde doit retourner HTTP 200 avec `{"status":"ok","mode":"private-local"}`. La sonde `/healthz` ne contient pas de SHA. Relever le commit de la copie utilisée pour la construction et les identifiants des deux images effectivement lancées.

```sh
git rev-parse HEAD
docker inspect --format '{{.Name}} {{.Image}}' "$(docker compose ps -q c4pcut)" "$(docker compose ps -q render-worker)"
```

### Vérifier via le tunnel

Utiliser un accès SSH existant et autorisé vers l’hôte confirmé. Conserver le port local 8765 pour les vérifications d’origine de l’éditeur.

```sh
ssh -N -L 8765:127.0.0.1:8765 USER@YOUR_VPS
```

Vérifier que le service est inaccessible hors du tunnel. Par le tunnel, vérifier l’authentification propriétaire et le refus des accès anonymes à la session et aux médias. Sur des médias de test, importer, analyser, sauvegarder, rouvrir, exporter et relire un MP4 original et un MP4 vertical. Contrôler le son, les sous-titres et la durée. Vérifier que le worker n’a ni réseau ni montage des projets, et que l’API monte le répertoire du socket en lecture seule. Vérifier la persistance et la restauration sur un volume de test. Voir la [liste de contrôle VPS](https://github.com/takatakca/C4PCUT/pull/43#issuecomment-7655790824). L’image standard n’installe ni Whisper ni Ollama.

## Retour arrière

Préserver les volumes de données et de socket. Arrêter le service privé en utilisant le même nom de projet Compose et les mêmes fichiers. Avant de réutiliser une image antérieure approuvée, vérifier sa compatibilité avec la sauvegarde, ses protections réseau et média, puis valider la restauration sur un volume séparé. Le retour arrière ne nécessite pas de supprimer les volumes.

## Before public SaaS
Require authentication and workspace ownership enforcement for every resource; media sandboxing and network egress controls, disk quotas, persistent storage, durable worker queue, cancellation and job limits, security/load review, TLS, account/billing integration and real model validation. Public deployment is not approved by this package.

## Persistent project storage for the private VPS
The private VPS procedure includes the persistence overlay, which creates a named volume at /data. Explicit Save stores the edit manifest and soundtrack snapshot; sources and exports remain on disk until deletion. This volume is NOT size-limited by Compose; monitor available space, back it up and use a dedicated quota-limited filesystem before larger workloads. Do not run `down -v` unless deliberately deleting project data. Default Compose without the overlay remains ephemeral. No public access is supported.

## Render resource limits
The private main export queue runs one FFmpeg process at a time. With persistent storage, waiting exports resume on startup using their accepted edits and existing quota reservations. Stop or finish active encodes before planned maintenance. QHD/4K presets are CPU intensive and limited to 120/60 seconds respectively. The default 2 CPU / 3 GiB container limit is deliberately conservative and may fail on demanding sources; verify available capacity before changing limits. The private worker and render-attempt ledger do not provide public multi-tenant isolation or storage quotas.

## Owner access protection
Use the owner overlay for an authenticated private instance, through an SSH tunnel only. Use the approved VPS process to provision a unique random password of at least 24 characters and make C4PCUT_OWNER_PASSWORD available to Compose without committing it or writing it to shared logs. When it has been provisioned, use the four Compose files in the private VPS procedure above. Browser credentials: user `owner`, your provisioned password. The secret is available to the Docker administrator; use a trusted host and protect backups. Health checks remain anonymous but expose no project data. Local-only default configuration is unchanged. Basic authentication is not SSO, tenant isolation, a public TLS configuration, or billing; do not expose the port publicly. CSP prohibits framing the editor; future Studio integration must use a separate authorized navigation or a reviewed integration contract.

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

## Storage quota
Each storage root (the owner's data, or each private workspace) has a disk quota: `C4PCUT_STORAGE_QUOTA_MB` (default 8192, 64–1048576) and a filesystem free-space floor `C4PCUT_STORAGE_MIN_FREE_MB` (default 512). Imports, secondary video, logo and music uploads, library archive/activate, Studio pack import and both render endpoints answer HTTP 507 when the request would not fit; reads, edits, saves and every delete stay available so space can be freed. A render also receives the room left when it starts as a hard output-file limit (local encoder: file-size rlimit; isolated encoder: maximum accepted result). Invalid values stop startup. This is an application quota, not a filesystem quota: it does not bound logs, the SQLite ledger growth or another tenant of the same disk. Set the values for the real volume size before any service; they are an owner decision.

## Optional egress isolation for the editor
`compose.egress.yaml` puts the editor container on an internal Docker network with no route out, so imports, probes, thumbnails and analyses that still run FFmpeg in the API cannot reach any network. A second container from the same image runs `edge_proxy.py`, a byte forwarder attached to that network and to the loopback-published port; it mounts no volume and never parses media. Combine with the other overlays, for example `docker compose -f compose.yaml -f compose.owner.yaml -f compose.persist.yaml -f compose.worker.yaml -f compose.egress.yaml up -d --build`. CI starts this overlay and checks that the editor cannot open an outbound connection or resolve an external name while the edge can. Not verified on the VPS or under Coolify, and Coolify's own proxy network settings must not re-attach the editor to a routable network. Local Whisper/Ollama use is unaffected only if those run inside the same internal network; an Ollama endpoint on the host is unreachable with this overlay.
