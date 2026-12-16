# Project status
## First milestone
- Local video import, scene boundary detection, event-driven visual editing, selected clip export.
- Five-track interface: video and source audio populated; effects, captions and music explicitly reserved.
- No claims of AI-generated edits, waveform analysis, captions, music sync or frame-accurate seeking in this milestone.

## Next milestones
1. Frame thumbnails, audio waveforms and true multitrack editing.
2. Whisper word timing, captions and non-destructive edit history.
3. Beat detection and music-video presets; 10 short clip suggestions.
4. Validated structured AI edit plans and optional local Ollama.
5. Authenticated TAKATAK Studio integration, persistent projects, isolated queue/render workers, resource quotas.
6. Deployment readiness, security and load tests, then approved production rollout.

## Timeline enhancement
- Implemented actual scene midpoint thumbnails and per-segment source audio peak envelopes, source-time playhead and selection undo/redo.
- Not yet verified by CI for this increment. True independent multitrack editing, trim handles and persistent history remain planned.

## Scene editing
- Per-scene non-destructive trim and three fixed render presets implemented with server validation; effects track shows chosen presets. Source monitor remains unprocessed. No arbitrary filter injection, independent layers, animated effects or live rendered preview yet. CI pending.

## Captions
- Source-time SRT import and text editing, timeline lane and preview overlay; output-time remapping across selected trims, selectable MP4 subtitle track and SRT export.
- Optional CPU Faster Whisper adapter requires installed dependency and a separately provisioned local model. Actual model inference not yet verified. Word-level timing, animated burn-in and caption timing editing remain planned. Caption CI pending.

## Music and beat cuts
- Local source/imported audio transient analysis and approximate tempo; music lane waveform and onset markers, explicit beat-cut segmentation and source-aligned gain-controlled render mixing.
- Heuristic onset detection (not a learned musical beat tracker). Source monitor does not play mixed music; music edits and resegmentation are not undoable. Cinematic transitions, beat-aware clip ranking and animated captions remain planned. Tests pending.

## Cinematic effects
- Added fade through black, slow animated centered zoom and deterministic batch cinematic styling. Zoom sequences normalize to 30 fps; fade preserves duration. Source monitor still shows unprocessed video. Overlapping crossfades, animated captions, rendered preview and model-directed effects remain planned. CI pending.

## Burned-in captions
- Classic, bold and estimated karaoke export styles implemented via FFmpeg/libass; browser preview approximates the style, SRT sidecar remains available. Exact word timestamps from a speech model, animated per-word transforms, and rendered preview remain planned. New CI pending.

- Burn-in CI 45921934787: 14 tests passed, one frame-extraction error. Test command adjusted; rerun required.

## AI Director
- Implemented preset and opt-in local Ollama edit planning with validated JSON, timeline application after review, and undo. Supports one chronological edit sequence from existing scenes; no multi-clip batch generation yet. Ollama receives metadata only, not imagery; live inference and new CI pending.

## Auto Clipper
- Implemented up to ten heuristic source-window suggestions, 15/30/60-second target, three fixed styles, individual and sequential batch export using current caption and music settings without replacing main timeline.
- Candidate ranking uses source scene boundaries, caption coverage and audio onsets; fewer clips are returned when windows would overlap excessively. Temporary batch files replaced by new suggestions. Model-based visual ranking, output aspect presets, durable queues and batch persistence remain planned. CI pending.

## Social formats / private release candidate
- Implemented 9:16, 1:1, 16:9 at 720/1080 widths or heights, original dimensions, fit and center crop; not subject tracking. Docker private deployment package and health checks added. CI pending. Persistent media, real AI model verification, SaaS authentication, durable workers, billing and public deployment remain open.

## Saved projects
- Explicit save/open/delete and versioned validated edit manifests, source media and immutable saved soundtrack snapshots, timeline regeneration. Persistent directory/Compose volume opt-in; default remains temporary. Eight folder cap. No persistent undo history, autosave, batch restoration, storage quota or public access; new CI pending.

- Previous social export/container CI passed. Saved project API lifecycle and orphan cleanup controls added; new checks pending.

## Advanced rendering
- Main export now uses bounded in-memory background queue with measured FFmpeg output-time progress and cancellation; global mutation gate protects source state. Optional QHD/4K portrait/landscape and three CRF profiles. New CI pending. Not durable, no full live preview, high-resolution performance unverified; batch clipper remains synchronous.

- Saved project CI passed. Rendering HTTP integration and cancellation cleanup tests added; no claim of successful latest CI yet.

## Private access security
- Optional owner-only authentication and origin/CSRF checks, security headers, protected media/session endpoints and Compose overlay. Tests added, CI pending. Studio identity, entitlement verification, workspace ownership, public TLS, media worker sandboxing and durable quotas remain to be implemented. Default loopback-only usage remains supported.

## Usage foundation
- Private single-owner SQLite render-attempt ledger and optional UTC monthly seconds cap; tracks outcomes and persists with owner data. No monetary charges, per-tenant billing or live Studio SSO. Proposed trust boundary documented. New CI pending.

## Private workspace isolation
- Optional private multi-workspace namespaces with admin-provisioned credentials, distinct project stores, usage ledgers, CSRF tokens and scoped queue controls. Cross-workspace HTTP tests added; new CI pending. Shared worker/process and volume remain; actual TAKATAK identity/entitlements, storage quotas and public deployment not implemented.

## TAKATAK Studio pack interoperability
- Workspace isolation CI passed and PR #6 merged. Offline import of verified V1 production_request_pack v1 now implemented with creative-field whitelist, attachment to existing project, editable Director prompt and persisted brief. Identity and permissions remain from the authenticated C4PCUT workspace. Live SSO, product entitlements and payments remain pending. New CI pending.

## Studio gateway receiver
- Optional signed service request verification and workspace mapping implemented, disabled by default. Receiver tests added; new CI pending. No actual V1 issuer or product entitlement lookup, no live SSO, no public deployment. Private secure transport and replay durability remain prerequisites.

- Gateway v2 receiver now binds body bytes and persists nonce claims in SQLite; restart/cross-instance replay and tampering tests added. CI pending. Trusted issuer, verified entitlement lookup, worker sandboxing and live integration still not implemented.

## Studio issuer reference
- Gateway V2 CI passed and PR #7 merged. Server-only Node signing adapter implemented; requires real V1 guard and dedicated C4PCUT entitlement callback, explicit rollout flag and private key. Cross-language receiver tests added, new CI pending. Live V1 issuer and relay remain unconnected; dedicated grant, payments, worker isolation and deployment remain outstanding.

- Canadian monthly pricing catalog specified: Free CAD 0, Standard CAD 13.49, Pro CAD 27.99. Billing disabled; annual rates and plan allowances not yet verified or approved. No live payment or entitlement changes.

## Plan grant policy
- Validated disabled Canadian monthly catalog separately from authorization; explicit dedicated current plan grant required for reference issuer, including Free. Grant expiry caps assertion lifetime. Tests added, latest CI pending. No real V1 product entitlement store, payments, annual prices or per-plan allowances.

## Private grant registry reference
- PR #9 passed CI and merged. Optional operator-managed local access registry with explicit grants, revocation and audit; Node lookup rereads state. Tests added; CI pending. No real customers provisioned. Not authoritative V1 billing, live SSO or production deployment.

## V1 billing adapter candidate
- Read-only adapter matches observed GrowthSubscription schema with proposed dedicated C4PCUT keys, active period and client checks. Tests added; CI pending. No live lookup, SKU registration or payment verification. Actual V1 wiring, verified subscription lifecycle, plan allowances and deployment remain pending.

## Commercial catalog preflight
- PR #10 passed CI and merged. Draft disabled V1-compatible product/plan/price specification, read-only conflict preflight and tests implemented. Latest CI pending. No actual product registration or live billing; V1 integration and worker isolation remain open.

## Workspace capabilities
- Optional administrator-configured resource and feature restrictions enforced server-side; main/clipper render checks before accounting, original-resolution guard, session capability metadata. Tests added, CI pending. Commercial per-plan allocation and signed subscription-to-policy mapping not implemented. No real billing or deployment.

## Signed plan capability mapping
- PR #11 passed CI and merged. Gateway v3 signs plan, requires explicit capability profiles and applies intersection and effective monthly cap. New CI pending. No approved commercial quota values, actual V1 issuer or deployment.

## Editor account UI
- PR #12 CI passed and merged. Editor account and usage panel added with refresh and presentation-only gating. Server enforcement unchanged. Pure JS tests added; new CI pending, real browser smoke not yet verified. Live V1 and billing remain unconnected.

## Browser validation
- PR #13 passed original CI and merged. New real Chromium smoke workflow and editor quota/refresh fixes added. Exact browser CI result pending; no claim of browser pass or production deployment yet.

- Browser CI 45940304013: normal test job passed, browser dependency installation failed (nonexistent 1.51.1 pin). Updated to available 1.65.2 and explicit Ubuntu 24.04 runner. Browser workflow itself has not yet executed.

## Private admin reporting
- PR #14 passed both standard and real Chromium CI and merged. Private operator CLI read-only snapshot implemented; test suite pending. No live workspace report retrieved, no admin web UI or production billing connection.

## C4PCUT ADMIN V2
- PR #15 passed CI and merged. Private standalone HTML visual report added. Test suite pending. Read-only snapshot, not a live administrative web service; no V1 or production integration.

## Monitor effect preview
- PR #16 CI passed and merged. Standalone private admin visual report available. Optional browser source-time effect preview added; pure and Chromium tests pending. Not exact export preview or live deployment.

## Edited sequence monitor
- PR #17 passed CI and merged. Selected-trim playback, edited-time mapping, automatic gaps and stop/scrub controls implemented. New tests pending CI. Approximate source audio/visuals only, not exact FFmpeg playback, no live deployment.

## Audio monitor
- PR #18 passed CI and merged. Private normalized soundtrack playback, gain and source-time synchronization implemented; tests pending. Browser audio mix is approximate and dependent on browser autoplay/volume support. No new payment or production deployment.

- Audio CI 45944613873: standard tests pass, Chromium blocked by test-side unsafe-eval. Corrected locator assertions without relaxing CSP; hardened stale audio callbacks. Browser playback still pending exact-head validation.

## Timeline order and audio integration
- PR #19 merged after successful CI; independent Timeline PR #20 CI also green. Explicit scene ordering and project persistence integrated with source-time audio preview. Combined browser reorder test added. Latest combined CI required before main merge. Full overlapping multi-track editing, live TAKATAK integration, billing and worker isolation/deployment remain outstanding.

## Output title layer
- Combined timeline/audio PR #20 passed CI and merged. Independent output-time text titles implemented with bounded fixed-position styles and main MP4 burn-in, persisted projects and browser preview. CI pending; image/video overlays, live V1/billing, isolated deployment remain outstanding.

## Graphic title presets
- PR #21 passed CI and merged. Fixed banner styles and lower-third position implemented with saved-project compatibility and real render tests. New CI pending. Uploaded image and video overlays, live TAKATAK integration, billing and isolated production deployment remain outstanding.

- Graphic titles CI: Chromium passed; one FFmpeg frame-extraction test failed. Corrected seek timestamp; latest CI pending.

## PNG watermark
- Single bounded PNG logo, corner selection, normalized private asset, project persistence and MP4 composition implemented on stacked branch. New CI pending; parent graphic-title CI must pass first. General multi-layer image/video editing, production isolation and live integration remain open.

- Graphic titles merged after green CI; PNG watermark initial CI green. Retargeted PR #23 reconciled with main and enhanced timed watermark/size/opacity. Latest combined CI pending. General image/video tracks, actual commercial integration and production deployment remain outstanding.

## Picture-in-picture engine
- PR #23 passed CI and merged. Secondary-video normalization and composition engine added, tests pending. Not exposed in UI or HTTP; project persistence and workspace access still to implement. General multiple image/video layers, production integration and live deployment remain open.

## Picture-in-picture editor
- PR #24 engine CI passed and merged. Editor controls, authenticated asset upload/preview, saved project revision and main MP4 composition wired; tests pending. One silent secondary video per project, approximate preview. Multi-asset library and live TAKATAK integration/deployment remain outstanding.

## Sequence transitions
- PR #25 passed CI and merged. Independent duration-preserving dip transitions implemented, with persistent settings and approximate preview. Tests pending. General multi-asset timeline, true cross-dissolve, live V1 billing/integration and production isolation/deployment remain outstanding.

## Manual scene split
- PR #26 passed CI and merged. Manual source-playhead split implemented with preservation of selected duration and output order, project save and tests pending. Splits start a new undo history; transitions and per-scene effects may restart. Multi-asset timeline, live TAKATAK entitlement/billing and isolated production deployment remain outstanding.

## Scene topology undo/redo
- PR #27 passed CI and merged. Manual splits now retain session undo/redo history through authenticated server-side layout restoration; tests pending. History remains session-only. Multi-asset timeline, production integration and deployment still open.

## Adjacent scene joining
- PR #27 and #28 passed CI and merged. Topology undo/redo replaces previous split history reset. Adjacent join implemented with strict touching trims, matching effects and consecutive source/output order; new CI pending. Multi-asset timeline, live integration, billing and production deployment remain open.

- Join CI 46099140698: standard tests passed; browser join control remained disabled after scene selection. Explicit keyboard selection test and busy guard added; exact CI pending. No production change.

## Keyboard shortcuts
- PR #29 passed CI and merged. Keyboard shortcuts added with focus and authorization guards; new CI pending. Multi-asset editing and production integration remain open.

- Keyboard shortcut CI: core and Docker tests passed; Chromium keyboard undo failed. Test readiness/focus correction committed; exact-head CI pending.

## Project media management
- Added working asset inventory/removal with saved revision preservation, authorization and tests. CI pending. One optional asset per kind; multi-asset timeline remains open, as do live billing and deployment.

- Shortcut PR #30 merged after successful CI; independent media PR #31 CI passed. Reconciled with latest main and extended browser removal/recovery tests; combined CI pending.

## Project image library
- PR #31 passed combined CI and merged. Multiple archived PNG assets with explicit activation/deletion implemented; exact CI pending. One active image per project, no simultaneous multi-image track yet. Production integration/billing/deployment remain outstanding.

## Secondary-video library
- PR #32 passed CI and merged. Project-local archive of four normalized silent secondary videos, 48 MiB total, now implemented. One active secondary video, no simultaneous multi-video timeline. New CI pending; audio archive and production integration remain outstanding.

## Audio library
- PR #33 passed CI and merged. Added project audio archive (four WAVs, 160 MiB aggregate), activation with analysis and saved revision independence. CI pending. One active soundtrack; true simultaneous multitrack editing and production integration remain outstanding.

- Multitrack backend commit 822bae92: simultaneous output-time audio mixing, project state persistence and archive reference protection implemented. New FFmpeg and project tests added; CI pending.

- Multitrack editor UI now exposes up to four audio tracks with independent timing, source offsets, gain and mute, persistent project state and browser preview. Removal remains available after downgrade; adding/editing is music-entitled. CI pending.

- Server review correction: multitrack validation/resolution is attached to main export (not promotional clip render); removing tracks with no selected scenes is supported; missing private audio assets return 404. New CI required.

- Final review correction ensures only main exports consume multitrack audio, clipper exports retain legacy behavior, preview players are project-scoped and pause during seeks. CI pending.

- Browser smoke now covers two overlapping archived audio tracks through edit, export and saved-project reopen; workspace route isolation checks added. CI pending.

## Simultaneous video overlays
- PR #35 audio multitrack CI passed and merged. Video overlay backend now supports up to four silent archived videos on the output timeline, independently positioned and sized; project state and archive reference protection implemented. UI/CI pending. Production deployment remains open.

## Simultaneous video overlay tracks
- Audio multitrack V1 is merged and CI-verified. Video overlay V1 now supports up to four archived silent clips on the output timeline with independent start/source in/duration/corner/size/visibility, live preview and FFmpeg export. Project state and asset deletion protection are implemented. New CI pending.

- Video overlay CI first run found two test/metadata assumptions; corrected inventory output to the stable duration field and corrected the FFmpeg probe assertion. Re-run required.

## Video overlay tracks (PR #36)
- Correction du test d'inventaire de la bibliothèque vidéo (patch ffprobe hors périmètre) et ajout d'un test de composition réelle combinant toutes les couches visuelles. Testé localement ; CI exacte en attente. Non déployé ; pas de production, facturation ni intégration V1 en direct. — Taktak

## Cross-dissolve
- Fourth transition mode implemented with source handles; duration and audio timing preserved. Verified locally with real FFmpeg pixel/frame-count tests, queued HTTP render and Chrome UI check. Global setting only, 30 fps normalization, no audio crossfade, monitor preview shows cuts. Exact CI pending. Per-cut transitions, rendered preview, worker isolation, live V1 billing and deployment remain outstanding. — Taktak

## Vérifications du 10 décembre 2026

La CI 48319582103 a validé le commit 97031e89 de la PR nº 38, y compris Docker et Chromium. Sur ce commit, les 94 tests Python et les 21 tests Node ont réussi localement. Le serveur privé a récupéré le montage, la source et le MP4 après un redémarrage du processus. Les quatre formats QHD et 4K ont produit 60 images et une piste AAC sur une séquence de deux secondes. La cible VPS/Coolify reste à identifier et à vérifier avec Matt.

La branche d’aperçu permet de lire le dernier MP4 rendu depuis l’éditeur. La lecture utilise l’export existant et reste disponible après épuisement du quota de rendu. Le moniteur de montage avant export conserve son aperçu approximatif.

## Per-cut transitions
- Each cut can override the default transition (keyed by the outgoing scene id); cut, dips and cross-dissolve mix in one export. Verified locally with real FFmpeg pixel/frame-count tests, queued HTTP render and a Chrome UI/persistence check. Join/split reset custom cuts. Exact CI pending. No audio crossfade; live monitor still shows hard cuts for dissolves. Worker isolation, live V1 billing and deployment remain outstanding. — Taktak

## Audio crossfade, monitor dissolve preview, media process confinement
- Optional audio crossfade on cross-dissolved cuts (export only). Approximate monitor dissolve layer during sequence playback. `sandbox.py` confines every FFmpeg/ffprobe child (minimal env, rlimits, protocol and demuxer whitelists, empty network namespace when available) and closes an import-time SSRF through DASH manifests. Verified locally with real FFmpeg level measurements, a control-then-blocked outbound request test including `/api/import`, and the Chrome flow. Exact CI pending. Not done: separate render workers, container egress rules, disk quotas, exact live preview, live V1 billing, deployment. — Taktak

## Reprise des rendus privés — 11 décembre 2026

La PR nº 41 a passé la CI 48901782693 sur f0d2b17e. Cette branche reprend les exports en attente sur le stockage persistant. Les tentatives déjà lancées restent comptabilisées en cas d’interruption. Le sélecteur de projets donne accès au dernier MP4 disponible après redémarrage. Une sauvegarde échouée conserve les pistes de travail et une erreur de réouverture déclenche la restauration des fichiers précédents.

Les essais locaux couvrent les exports original et vertical, le décodage avec audio et sous-titres, la récupération des tâches en attente, les annulations et les échecs de publication. La fusion, la validation sur le VPS, les modèles IA et les décisions commerciales restent ouverts. Voir la discussion de la PR pour le résultat de la CI du dernier commit.

## 12 décembre 2026 — encodage privé et vérifications de capacité

La nº 42 a passé la CI 48933205376. La branche suivante ajoute un conteneur facultatif pour le rendu de la séquence principale. L’API conserve les décisions d’accès, le registre et la publication finale. Le traitement des imports, les analyses et Auto Clipper restent du côté de l’API.

Un rendu avec plusieurs pistes entre deux processus a été décodé et les contrôles de la passerelle V3 ont réussi avec des identités temporaires. Le test de concurrence vérifie le plafond de trois tâches sur huit demandes, sans facturer de quota aux cinq demandes refusées. Ces essais courts ne mesurent pas la capacité du VPS. Les tests du socket nommé et de la configuration Compose requièrent un hôte compatible. La revue d’isolation, les limites du stockage, les modèles, V1 réel et la mise en service restent à confirmer. Voir la PR pour les résultats CI.

La première CI de la nº 43 (48934101005) a validé le montage du socket en lecture seule et un export sous-titré entre conteneurs. L’encodage Auto Clipper utilise maintenant le même service quand il est configuré. Les propositions de clips et l’analyse restent dans l’API. Le lot de clips reste synchrone. L’export de la séquence principale et son statut sont conservés. Le test HTTP du serveur privé vérifie aussi le téléchargement du clip et le décompte après redémarrage.

## 12 décembre 2026 — procédure privée et vérification de restauration

Les PR nº 38 à 44 sont fusionnées. La [CI de main à c2ee9bcb0037](https://github.com/takatakca/C4PCUT/actions/runs/49054956563) a réussi. Sur la branche de correction, les tests locaux confirment qu’un manifeste illisible ne masque plus les autres projets dans les cas vérifiés. L’import SRT accepte les séparateurs composés de plusieurs lignes vides et continue de refuser les blocs mal formés.

Le dossier de la nº 44 distingue les images de CI des images à construire sur l’hôte privé. La cible VPS ou l’application Coolify et la voie d’accès autorisée restent à identifier. Aucune preuve LIVE à ce stade.

## 15 décembre 2026 — sauvegarde et minutage

La branche de la PR nº 45 refuse avant écriture les sous-titres vides et les titres trop courts après limitation à la fin de la vidéo. Le découpage conserve les sous-titres de 1 ms aux bornes testées. La PR nº 46 couvre séparément le redémarrage de l’API en CI. La certification [nº 47](https://github.com/takatakca/C4PCUT/issues/47) reste ouverte. Il manque la référence de l’instance privée et la voie d’accès autorisée pour vérifier le service en fonctionnement.

## 16 décembre 2026 — quotas disque et sortie réseau de l'éditeur

Branche `feat/api-egress-and-disk-quotas` basée sur main 90a17277. Quota disque par racine de stockage (`storage_quota.py`) : refus HTTP 507 des imports, téléversements, archivages et rendus qui ne tiennent pas, suppressions toujours possibles, plafond de taille sur le fichier rendu. Sortie réseau de l'éditeur : `compose.egress.yaml` et `edge_proxy.py` (réseau Docker interne, relais sur le port local). Vérifié localement : 144 tests Python, 23 tests Node, parcours Chromium. Le comportement Docker de l'overlay n'est vérifié que par la CI, pas sur le VPS ni sous Coolify. Les valeurs de quota pour le vrai volume restent une décision du propriétaire. Aucune fusion ni mise en service. — Taktak
