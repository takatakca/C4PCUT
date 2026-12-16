# Worklog
## 2026-11-26 — Foundation
- Initial local studio: reference-inspired dark layout, script panel, real progress log, preview and selectable video timeline.
- Python HTTP API and FFmpeg scene detection / selected-clip export.
- Unit and synthetic-media integration test definitions added.
- No production deployment or external AI enabled. CI/test execution not yet verified at authoring time.

## Timeline milestone
- Foundation CI run 45920730879 completed successfully before these changes.
- Added FFmpeg scene thumbnails, decoded audio peak envelopes, synchronized source-time playhead, ruler seeking and selection undo/redo.
- Added synthetic tone/thumbnail integration test. New commit verification pending.

## Scene editing milestone
- Added validated in/out edits, monochrome/warm/contrast render presets, effects lane and scene reset. Undo/redo now covers selection and scene edits.
- Source monitor does not yet preview rendered effects; output uses real FFmpeg filters. Added validation and rendered-pixel tests; CI pending.

## Caption milestone
- Scene editing CI 45921202768 and timeline CI 45921157245 passed.
- Added SRT validation, import, caption lane, source overlay, text editing, history, trim-aware subtitle remapping, MP4 selectable subtitles and SRT export.
- Added optional local Faster Whisper adapter; no automatic downloads or hosted AI. Model inference not tested by standard CI. New caption tests pending.

## Music milestone
- Caption CI 45921488435 was in progress at start of this increment.
- Added local bounded audio import, normalized WAV, source/music transient analysis, approximate tempo, waveform and markers, beat-derived replacement cuts, independent gains and FFmpeg mix with short-track padding.
- Added synthetic onset and mix tests. New CI pending. No claims of trained beat tracking or mixed live preview.

## Cinematic milestone
- Music CI 45921640888 and caption CI 45921488435 passed.
- Added duration-preserving fade through black, centered animated push-in, and deterministic batch cinematic styling with undo. Added real FFmpeg render test for duration, geometry and fade pixels.
- New CI pending; no overlap transitions or model-based style decisions yet.

## Burned-in captions milestone
- Cinematic CI 45921757518 passed.
- Added fixed classic/bold/karaoke ASS styles, validated mode selection, source preview styling and post-concat burn-in with output-time cues; SRT export preserved.
- Karaoke timing is estimated uniformly from cue duration, not speech alignment. Added ASS injection and rendered-pixel tests; current CI pending.

## Burn-in CI correction
- CI 45921934787 failed only at the raw grayscale frame extraction command in the burn-in test (render completed). Changed seek to canonical 0.7 and limited output encoder threads; now reports FFmpeg stderr on failure. Reverification pending.

## AI Director milestone
- Added bounded local preset planner and optional loopback-only Ollama JSON planner, scene/caption/onset summaries, strict selection/trim/effect/duration validation, review/apply interface and undo.
- Added deterministic and mocked Ollama contract tests; live model inference not verified. Presets do not interpret natural language. No semantic visual analysis yet.

## Auto Clipper milestone
- AI Director CI 45922109564 completed successfully (mocked local AI contract; real Ollama inference still unverified).
- Added deterministic 15/30/60-second candidate ranking, overlap rejection, up to ten suggestions, source preview, individual and sequential batch MP4 exports, current caption/music settings and separate batch storage.
- Added ranking, validation and real render tests. New CI pending. No semantic video analysis, virality prediction or automatic publishing.

## Social exports and private Docker release candidate
- Clipper CI 45922285900 passed; PR #2 merged to main at 30252662ab7228f2e4dafbb0e4db9ebaef816e2f.
- Added allowlisted 720p/1080p aspect presets, fit and center crop, original mode, main and batch export integration, geometry tests.
- Added non-root private Docker image, loopback Compose binding, resource limits, health endpoint, container CI smoke test and VPS instructions. No live server deployment performed. CI pending.

## Saved projects milestone
- Social format/container CI 45922432058 was in progress when this increment began.
- Added validated versioned JSON project saves, source reopen, soundtrack snapshot isolation, explicit deletion, saved-project picker and optional persistent Docker volume. Default remains ephemeral. Added round-trip and validation tests; new CI pending.
- No durable render queue, multi-user ownership, storage-volume quota or autosave. Unsaved orphan folders need owner cleanup; browser preview uses a source blob, not ranged streaming.

- Social export and private Docker CI 45922432058 passed. Added saved-project HTTP round-trip test, explicit delete-only orphan entries, named deletion confirmation, and source MIME preservation independent of project name. Latest CI pending.

## Advanced rendering milestone
- Saved-project CI was in progress at start; previous social/container CI passed.
- Added single-worker bounded in-memory export queue, actual FFmpeg timestamp progress, cancellation and temporary-file cleanup, main UI polling, quality presets, QHD/4K geometry and duration limits, persisted quality selection.
- Added queue ordering/cancel, render execution and preset validation tests. New CI pending. Clipper still renders synchronously, queue not durable, no rendered preview or 4K benchmark yet.

- Saved-project CI 45922606787 passed. Added real HTTP submission/poll/download integration coverage, controlled cancellation test protecting previous export, and portable progress-file reading. Latest CI pending.

## Owner access milestone
- PR #3 merged to main at b888e7440fae543825c25a2576bb767746af29d4; CI 45922817169 succeeded.
- Added optional private owner authentication, protected static editor/session/media and mutation endpoints, same-origin mutation checks, constant-time credential comparisons, restrictive browser headers, owner Compose overlay and HTTP security tests. Health endpoint remains minimal and anonymous. Latest CI pending.
- This is not Studio SSO or multi-tenant isolation; no deployment, new hosting or modifications to takatak-v1.

## Local usage and entitlement foundation
- Owner security CI 45926153893 passed; PR #4 merged at 147d4752a8178df6f843b7d97f1207cc91e6657a.
- Added transactional SQLite render-attempt ledger, optional monthly cap, completed/cancelled/failed/interrupted accounting, main and clipper integration, owner usage display and tests. No external billing; accepted failed/cancelled attempts count toward resource cap only. Proposed Studio integration contract documented; no changes to takatak-v1. New CI pending.

- Added HTTP regression coverage for usage authorization, completed/cancelled accounting and 429 quota rejection before render. Clipper cleanup now executes before accounting finalization. CI pending.

## Private workspace isolation
- Usage CI 45930401547 passed; PR #5 merged at eefbb5f108b9fbbc0f34b822a805b0cf2019c22f.
- Added optional explicit workspace configuration, server-selected project/media namespace, per-workspace CSRF and SQLite usage, scoped render status/cancel and private Compose overlay. Added HTTP regression tests for cross-workspace access and configuration traversal. New CI pending.
- Default owner mode unchanged; no changes to takatak-v1, real Studio SSO, billing or public deployment. Shared process/volume remains a limitation.

## Studio creative pack interoperability
- Workspace CI 45933244482 passed; PR #6 merged at 5a4939941baae22824ddeb37a62d3f901adb2538.
- Read V1 main 09c6f21f42d0ee39385ec5e11c389fba6a191205 workspace permission gate and actual Studio production_request_pack v1 contract. Added local creative-only pack parsing, authenticated import endpoint, explicit attachment, saved manifest field and regression tests. No V1 writes or SSO claims. Latest CI pending.

- Added pack HTTP import/save/open regression to workspace isolation test, restored canonical Director prompt on reopen, and matched upstream empty character-profile semantics. Latest CI pending.

## Studio gateway verification precursor
- PR #7 pack CI 45933475479 still running at start. Kept work on same branch; no unverified merge.
- Added opt-in receiver verifier with signed client/profile/permission/entitlement claims, one-to-one trusted workspace map, exact request method/target, 30-second TTL, bounded replay cache, no Basic fallback in gateway mode and HTTP isolation tests. No live issuer, body signature, restart-durable replay or public exposure. Latest CI pending.

## Gateway protocol v2 hardening
- Prior gateway CI 45933600623 in progress at start. No unverified merge.
- Added mandatory signed body SHA-256, exact authenticated body staging before mutation, strict length/transfer checks, bounded staging slot, persistent transactional replay store and cross-instance/restart replay tests. Updated protocol audience to v2, no compatibility fallback. New CI pending; issuer and secure transport still absent.

## Studio issuer reference
- Gateway V2 CI 45933769011 passed; PR #7 merged at 19aea1fb590fd1d0f0cc04ffa57e89644685df3d.
- Inspected current V1 permission guard, tenant access and Studio flag; no dedicated C4PCUT entitlement found. Added server-only Node reference issuer with injected authoritative access/entitlement checks, explicit route allowlist, exact body snapshots and short-lived signatures. Added Node unit tests and Node-to-Python interoperability tests. Latest CI pending. No V1 writes, live issuer, relay, billing or deployment.

- Owner pricing direction: match CapCut. Recorded verified Canadian App Store monthly reference prices (CAD 0/13.49/27.99) in disabled catalog and pricing policy. Annual pricing and feature allowances remain unresolved. No billing activated. Issuer CI 45934058126 in progress before catalog commit.

## Dedicated plan grant policy
- PR #8 already merged at 4fb4212dd58fe81b067f4e69cdeddf75c3c43bf6. Issuer CI 45934058126 passed; catalog-head CI 45934101746 was still running when checked.
- Added disabled catalog validator, explicit active bounded Free/Standard/Pro grant checks, issuer expiry capped by grant, and policy/interop tests. No real V1 grant lookup, checkout, billing or deployment. Unknown/expired grants denied; no grace-period or plan allowances assumed. Latest CI pending.

## Private grant registry
- PR #9 CI 45934228486 passed and PR #9 merged at 9e0c622394b12fa2a83bac8c0f9a61cef6b75e7c (concurrent merge observed).
- Added private Linux operator CLI for explicit bounded grants/revocation with locked atomic writes, before/after audit and read-only Node lookup. Added cross-language lifecycle tests and deployment notes. No real grants provisioned, no V1 edits, payments or authoritative billing connection. New CI pending.

## V1 billing read adapter candidate
- PR #10 CI 45934518417 still running at start; kept changes on branch, no unverified merge.
- Inspected actual V1 GrowthSubscription schema and existing AI organizer subscription check. Added read-only adapter with dedicated proposed plan keys, exact tenant filtering, active subscription period check and ambiguity rejection. Node tests connect adapter to reference issuer and exercise cancellation. No live database query, V1 writes, product registration, Stripe calls or billing activation. Latest CI pending.

## Commercial catalog preflight
- PR #10 CI 45934647078 passed; merged at 697d3a89d2ece60fd831594cec3ced2c7e252385.
- Reviewed actual V1 product schema and Growth billing policy, release rules and concurrent work. Added draft catalog builder, read-only gated preflight, conflict detection and mock tests. No V1 source or live database writes, SKU registration, Stripe price or checkout. Latest CI pending.

## Configurable workspace capability policy
- PR #11 preflight CI 45936131781 still running at start; no unverified merge.
- Added opt-in workspace capabilities for resolution (including original), render duration, quality, project count, and selected features; server applies to both render paths before quota reservation. Session exposes policy; existing download/delete preserved. Added HTTP and validation tests. No automatic Free/Standard/Pro mapping, billing, V1 changes or public deployment. CI pending.

## Signed plan capability mapping
- PR #11 CI 45936276046 passed; merged at cc5ff3a388000bcd0a72ba8e1d8e9ff5d8f76557.
- Gateway v3 mandatory signed plan claim, explicit three-plan config, restrictive workspace intersection and per-request quota cap on existing ledger. Tests cover legacy rejection, plan changes, intersection and Node/Python signatures. New CI pending. No approved allowance defaults, live V1 changes or payment activation.

## Editor account and usage panel
- PR #12 CI 45936556210 passed; merged at 31d8bc5dca953893af9fc90167d3b6f50cd6d09d.
- Added authenticated plan/capability display, usage meter, manual and idle refresh, visible capability gates and workspace-change reload. Pure UI policy tests added to CI. No commercial allowances, checkout, actual V1 integration or public deployment. Latest CI pending; browser interaction not independently exercised yet.

## Real browser smoke and UI quota guard
- PR #13 CI 45939512796 passed; merged at 42fb2675dec89d9e3a197199546e69c10040fc39.
- Added separate Chromium CI job using Playwright, actual local Python server, restricted private workspace and FFmpeg fixture; exercises import/analyze/render/download, blocked features, exhausted quota and project lifecycle. Added UI remaining-quota guard and mutation/refresh serialization, refresh project count. Browser execution pending CI; local GitHub clone blocked by DNS. No live V1/payment/deployment.

- Browser CI 45940304013: test job succeeded; browser job stopped before Chromium installation because playwright==1.51.1 was unavailable. Pinned 1.65.2 from the versions explicitly listed by pip in the failed job, and Ubuntu 24.04 for stable runner compatibility. Exact browser result still pending.

## Private administration report
- PR #14 exact CI 45940859489 succeeded including browser_smoke.py and main test job; merged at 4188e410aa9b8815d12b5262cc75139aec054a13.
- Added offline read-only workspace/grant/plan/usage snapshot with redacted identifiers and no ledger initialization; tests verify active/expired grant, accepted render preserved, missing ledger not created. CI pending. No live files or payment/production changes; browser admin UI remains outstanding.

## Admin visual snapshot
- PR #15 CI 45942888905 passed; merged at 7c731883b2021ed437e767c936b4e068b14f75be.
- Added standalone private HTML dashboard from existing read-only snapshot: summary, expandable status groups, usage meters, effective capabilities. Escaped HTML, restrictive CSP, no external assets or scripts, exclusive 0600 file creation. Tests added; CI pending. No production files accessed or billing enabled; no live admin HTTP route.

## Monitor effect preview
- Existing PR #16 CI 45943093156 passed; merged at 539ad95e7a8dca71e1b42c36224d84891753c2d4. Preserved existing admin dashboard work rather than duplicating.
- Added optional approximate source-time visual preview for committed mono/warm/contrast/fade/zoom edits, respecting selected and trimmed scenes. Toggle, seek, undo/redo and timeline changes refresh preview. Pure JS and Chromium scenarios added. Latest CI pending. No frame-accurate composite, new commercial fees or public deployment.

## Edited sequence playback
- PR #17 CI 45943695433 passed; merged at f8769da88a5afe4e6c44d471a2178c8924233602.
- Added source-time playback of selected trimmed ranges with edited position and duration, stop, scrubber, and cut skipping. Editing or manual source seeking cancels active playback. Unit gap/trim tests and browser trimmed playback smoke added. Exact CI pending. Source audio only; not frame-accurate or a mixed soundtrack preview. No deployment/payment changes.

## Sequence audio monitor
- PR #18 CI 45944325297 passed; merged at 0e6fc7ceae39208c9937cc5a3ee90c2e07b6dc89.
- Added authenticated scoped soundtrack GET (music feature required), issuer allowlist, normalized WAV monitor load/cleanup, source-time music sync and drift correction, live gain controls, pause on cut/stop/stall, saved project reload. Gateway isolation and actual Chromium music scenarios added. Exact CI pending. Approximate browser mix, no FFmpeg limiter equivalence or public deployment. No billing changes.

- CI 45944613873: standard tests passed; browser failed because string-based Playwright wait evaluation violates the existing CSP. HTTP logs confirm music upload and normalized soundtrack delivery (200). Replaced string waits with locator property assertions; retained CSP unchanged. Added generation guard for stale soundtrack requests and recoverable interrupted audio play. New CI pending.

## Timeline ordered scenes and integrated audio
- PR #19 CI 45948907914 passed and merged at 5b7e986b52f192fad1386dd94f1f739a1272638d. PR #20 independent CI 45949093779 passed. Reconciled both branches using a two-parent merge preserving audio monitor, reordered playback, project manifests and backend order validation. Added combined Chromium reorder/undo/redo/play/save/reopen/reset scenario. Existing real reversed-color export, caption remap and legacy project tests preserved. Exact merged-head CI pending. No fees, billing or deployment.

## Output title track
- PR #20 combined CI 45949380876 succeeded; merged at 339edcdad602b7b95830a44611e8bca32e44846a.
- Added bounded independent output-time title layer, fixed ASS styles, main render compositing with optional soft or burned captions, project persistence, undo/redo, title controls and approximate sequence preview. Added real pixel/soft-caption coexistence and project tests. New CI pending. No video/image overlay or production deployment; no new fees.

## Graphic titles and lower thirds
- PR #21 CI 45949703852 succeeded; merged at 52639081af7e18f0e6c6ed1356081d53104206e7.
- Added fixed classic/purple/dark title presets and lower-left third position, persisted style with backward-compatible default, preview and real ASS box rendering. Added pixel-level color test and actual Chromium title creation/playback/reopen scenario. CI pending. No uploaded graphic/video overlay or production launch; no fees.

- CI 45953983587: Chromium passed, 61 of 62 Python tests passed; lower-third render completed but frame extraction failed using FFmpeg seek string `.5`. Corrected to `0.5`; rerun required for colored-pixel assertion.

## PNG watermark
- Stacked on title PR #22 corrected head ee859716b75413d09abe63b0324022feb6eea017 while its CI runs. Added single bounded PNG normalization/upload, scoped retrieval, fixed-corner FFmpeg watermark, saved revision and settings, preview and issuer route allowlist. Added actual pixel, duration, normalization and project restore tests. CI pending. No arbitrary image/video tracks or live production access; no paid service.

- PR #22 CI 45955136212 succeeded and merged at 65201c3bc9f2189c275a52dfd4edaa8fc023846b; main tree exactly matches corrected parent. PR #23 stacked CI 45955247176 succeeded. Reconciled retargeted PR using both parents. Added watermark size/opacity/output-time interval with compatibility defaults, exact-path blob preview, real timed pixel tests, issuer and Chromium settings persistence tests. New exact-head CI pending; no public launch or fees.

## Picture-in-picture engine
- PR #23 CI 45955629025 succeeded and merged at 724599091cf57b3f5e4d758ce179c479ff7e7043. Timed watermark settings verified.
- Added bounded secondary MP4 normalization, silent output, validated size/corner/source trim/output offset and FFmpeg overlay compositing. Added real timed pixel/duration and malformed-input tests. CI pending. Deliberately engine-only: upload endpoints, saved revision, UI and scoped integration remain outstanding. No fees or live deployment.

## Picture-in-picture editor integration
- PR #24 CI 45956014705 succeeded and merged at dab39cde067020bc7e7d9891670d1f8635354392.
- Added scoped upload/download, issuer allowlist, project revision persistence, main render wiring and silent approximate sequence preview. Added actual Chromium import/settings/reopen, private retrieval and saved asset tests. Exact CI pending. One secondary video only; no public deployment or billing.

## Duration-preserving sequence transitions
- PR #25 CI 45962546513 succeeded and merged at 73b49fb5fbb3099ebab96530ba5df590b6d58ee3.
- Added validated black/white dip transitions at output scene boundaries, short-scene clamping, render integration, project state, preview, undo/redo, real FFmpeg pixel/duration/audio tests and browser saved-settings checks. CI pending. No overlap/cross-dissolve, no production launch or fees.

## Manual scene split
- PR #26 CI 46017355965 succeeded; merged at 8509a6a0755c10dded3667e44bc6badcec47ba1d.
- Added validated manual split at source playhead, renumbering scene IDs and remapping retained output order/trim/effect, scoped API and issuer route, thumbnail refresh, explicit undo history reset, project persistence and test coverage. New CI pending. No changes to billing, production or external services.

## Scene topology undo/redo
- PR #27 CI 46097505446 succeeded and merged at 026a224dab1a3d11b86e7cc9973a22c06ff3c753.
- Added session history topology snapshots, scoped compare-and-swap restore endpoint with exact source partition validation, retained order/edits/captions/titles/transitions, refreshed visuals and cross-workspace/CSRF tests. Browser split/undo/redo/save/reopen scenario updated. Exact CI pending. History is not durable across sessions; no fees or production deployment.

## Adjacent scene joining
- PR #27 CI 46097505446 passed; PR #28 CI 46098134392 passed and merged at 4efa4b096ba6cf0541ab3c300d66ea7245740e69. Manual split undo/redo now server-backed.
- Added validated adjacent join, remapping IDs and retained order, private API/issuer route, UI, history and thumbnail refresh. Unit split/join roundtrip and rejection tests plus Chromium join/undo/redo scenario added. Exact CI pending. No production deployment or fees.

- CI 46099140698: standard tests passed, Chromium timed out waiting for Join after reopen; no join request reached server. Replaced ambiguous center click on narrow scene cell with explicit keyboard focus/Enter after editor ready, and assertions for inspected scene and unchanged selection. Guard scene preview against busy/account refresh. Root cause hypothesized nested checkbox interaction; rerun required.

## Keyboard shortcuts
- PR #29 exact CI 46106852450 succeeded; merged at 203e2c7325ade4979e9b65afceee21c1297b7c53.
- Added guarded keyboard shortcuts for undo/redo and split/join, visible hints and browser history/text-field isolation test. CI pending. No billing or deployment changes.

- CI 46110350786: Python, Node and private Docker smoke succeeded; Chromium timed out on keyboard undo after redo. No restore request reached the backend. Test now waits for the undo control to re-enable after thumbnail refresh and explicitly focuses a timeline cell before each shortcut. Root cause is a suspected asynchronous UI/focus race; rerun required.

## Project media management
- PR #29 green and merged at 203e2c7325ade4979e9b65afceee21c1297b7c53. Independent increment while shortcut PR #30 is corrected.
- Added scoped media inventory and removal for fixed optional working assets, UI confirmation, saved revision preservation, issuer allowlist, unit and cross-workspace tests. Exact CI pending. No billing/deployment changes.

- PR #30 CI 46112861972 succeeded and merged at 8d4604bd253ea3456c4ec067d8054cd8f7f93d3f. Independent PR #31 CI 46112905343 succeeded; reconciled both parents, preserved keyboard changes, removed redundant transient inventory label update and extended Chromium smoke to verify removal, reopen recovery and save persistence. Combined CI pending.

## Project image library
- PR #31 combined CI 46132897972 passed and merged at 650af5b8e9c7a74cbc7ce3f9a97309c2ac6f425f.
- Added project-local normalized PNG archive, content deduplication, bounded inventory, activation and deletion, scoped API/issuer routes and editor controls. Unit tests cover saved revision isolation and storage caps; workspace and Chromium tests added. CI pending. One active logo; no production or billing change.

## Project secondary-video library
- PR #32 CI 46133336494 succeeded and merged at f9f9f23630187d36fb393dd3cd7ae2f9f2247bdd.
- Added bounded secondary-video archive, deduplication and validated activation, scoped API and issuer allowlist, controls, real FFmpeg tests and Chromium archive/recovery workflow. CI pending. No production or billing changes.

## Project audio library
- PR #33 CI 46357808013 succeeded and merged at 8e6591c2138c9b1bf82c7e9fbab18575adff9b95.
- Added bounded PCM WAV archive, content deduplication, validation and atomic activation with fresh onset analysis; music capability gates, scoped API/issuer, UI and unit/Chromium tests. Exact CI pending; no billing or production deployment.

- Multitrack backend implementation committed as 822bae92f9162c2c65db87234da3f1b74a1170f2. Added real FFmpeg overlapping-frequency mix test, audio-track bounds/identity tests, project persistence and archive-reference guard tests. Exact CI pending.

- Added editor UI for four independent audio lanes, timeline positioning, source in-point, duration, gain/mute, project save/open, and synchronized browser playback. Feature gate permits removing tracks after downgrade while blocking new/edited tracks. Exact CI pending.

- Review found audio-track validation had landed in the promotional clip render handler instead of the main export handler. Moved validation and FFmpeg track resolution to `/api/render`; restored clipper behavior. Empty selection now allows removing all tracks, and missing archive GETs return 404 safely. CI rerun required.

- Follow-up review moved track validation out of the clipper path into the main export path (targeted by handler boundary); fixed preview player identity across project switches and pause/resync on timeline seeks. CI pending.

- Added Chromium end-to-end coverage for two archived soundtracks, overlapping timeline placement, independent start/gain/length, simultaneous preview, export and project reopen persistence. Added cross-workspace checks for the track-update route. CI pending.

## Simultaneous video overlay tracks
- PR #35 CI 47579505164 passed both test and Chromium browser jobs; merged at 4eafd34f493411eba647977e08d1fd380acc8715. Multitrack audio V1 is now in main.
- Added validated backend/project state for up to four independent silent video overlays, with output start/source in/duration/position/size/hidden controls, archive reference protection and FFmpeg overlay composition. UI timeline and preview implementation in progress; exact CI pending.

## Simultaneous video overlay tracks
- PR #35 multitrack audio CI 47579505164 passed both test and Chromium jobs; merged at 4eafd34f493411eba647977e08d1fd380acc8715.
- Video overlay backend, output-time FFmpeg compositor, project persistence, archive deletion guard, workspace-scoped update/stream routes and editor preview controls added. Added pixel-level FFmpeg composition, project round-trip and workspace tests. CI pending.

- CI run 47580285167: compileall, Node syntax and browser suite were clean; Python unit suite exposed two test/metadata assumptions (probe uses width/height fields, a mocked metadata result only provides duration). Inventory now publishes only required duration; FFmpeg pixel test checks probed width. Re-run pending.

- 2026-12-05 — PR #36 CI 47580405765 : tests Chromium OK, tests Python en échec sur `test_video_library.test_limits_and_paths`. Cause : `video_library.inventory()` sonde maintenant chaque MP4 avec ffprobe (durée exposée aux pistes overlay), mais la dernière assertion du test s'exécutait hors du `patch` de `metadata`, sur un faux fichier de 4 octets. Correction limitée au test (périmètre du patch). Ajout d'un test FFmpeg réel empilant titres incrustés + logo + PiP + piste audio multitrack + deux overlays vidéo (vérification pixel par couche, géométrie et présence audio). Suite locale : 91 tests Python OK, 7 tests Node OK. CI exacte requise avant fusion. Aucun déploiement, aucun service payant, aucun envoi externe. — Taktak

## Finalisation (2026-12-06)
- PR #36 fusionnée par le propriétaire à cc362f3d ; CI main 47653832996 verte. Le blocage venait du garde-fou de session de l'agent, pas de GitHub (aucune protection de branche). Vérifié en réel sur cc362f3d : 91 tests Python, 21 tests Node, smoke Chromium complet (Chrome 158). Aucune instance LIVE : accès VPS/Coolify et approbation de production requis du propriétaire. Détails : docs/FINALISATION.md. — Taktak

## Cross-dissolve (2026-12-09)
- État revérifié : main cc362f3d, CI verte, PR #37 non fusionnée (incluse ici). Ajout du mode `dissolve` (transitions.py, engine.py via xfade et marges de source, UI, aperçu sans voile). Tests ajoutés : unité des marges, rendu FFmpeg réel (pixels, 60 images, chaîne mixte, carré + titre), rendu HTTP en file, UI Chrome. Local : 94 tests Python, 21 Node, smoke Chrome PASS. Vérifié aussi hors tests sur sources 25, 23,976, 30 et 60 i/s avec coupes irrégulières : durée identique à une image près. Analyse CapCut : docs/COMPETITOR_CAPCUT.md. CI exacte requise avant fusion. Aucun déploiement, achat ni envoi externe. — Taktak
- 2026-12-09 — PR #38 ouverte ; CI exacte 48318546171 verte sur 34ba97f6. Fusion manuelle requise (garde-fou de session). Note Drive créée (aucune note C4PCUT n'existait dans Drive) : https://docs.google.com/document/d/1W4oN0XI9PUWzvF4cbM8pu0MvQekQswl0Cqlu9tZL5dY — dossier « 00 — Opérations TAKATAK ». Courriel « TERMINÉ — C4PCUT » à takatak@muse.ai NON ENVOYÉ : la consigne exige SMTP (pas Gmail) et la session n'a ni identifiants SMTP ni sortie réseau SMTP. — Taktak

## 10 décembre 2026 — vérification de la version privée et aperçu du MP4

- PR nº 38, commit 97031e89. GitHub Actions 48319582103 a terminé les deux jobs avec succès, dont la construction de l’image, la sonde HTTP du conteneur et le parcours Chromium. Suites relancées localement, 94 tests Python et 21 tests Node réussis.
- Serveur local en mode propriétaire avec stockage persistant. Un projet synthétique a été importé, analysé, sauvegardé et rendu. Après arrêt et redémarrage complet du processus, le montage a été rouvert et les octets de la source et de l’export ont été retrouvés à l’identique. La session et l’export ont renvoyé HTTP 401 sans authentification.
- FFmpeg a encodé deux secondes de mire animée avec audio aux formats 2560×1440, 1440×2560, 3840×2160 et 2160×3840. ffprobe a confirmé 60 images H.264 et une piste AAC à chaque taille. Ces échantillons courts ne mesurent pas la capacité du VPS en charge.
- Aperçu du fichier rendu ajouté sur une branche issue de la PR nº 38. Le lecteur réutilise le MP4 privé déjà exporté. Le test Chromium couvre la lecture avec un quota épuisé, la fermeture du lecteur et le téléchargement.
- Pour la certification LIVE, Matt doit confirmer la fusion et l’accès à la cible privée. Les modèles locaux, les paramètres commerciaux, les prérequis du service public et l’intégration V1 restent ouverts.
- Suivi de la PR nº 39. L’exécution 48662346363 a confirmé la lecture du MP4 jusqu’à la fin dans Chromium avec le quota épuisé. Le test des espaces privés a reçu un HTTP 409 inattendu sur deux opérations successives. Le serveur prépare désormais la réponse JSON sous verrou, termine les écritures et libère le verrou avant d’envoyer les octets au client. Le test vérifie cet ordre. Les demandes réellement concurrentes conservent leur réponse 409.

## 11 décembre 2026 — transitions par coupe
- Reprise : main cc362f3d ; PR nº 37/38/39 ouvertes, non fusionnées. PR nº 39 revérifiée localement sur e982bb1d (94 Python, 21 Node, Chrome PASS) et refonte du verrou média relue : aucun chemin de retour oublié.
- Ajout : `transition.cuts` (optionnel, clé = id de la scène sortante). `transitions.py` résout le réglage par coupe ; `engine.py` mélange xfade, voiles et concat dans une même chaîne ; un voile de sortie placé après une marge de fondu est décalé de cette marge. Interface : sélecteur « Cut », bouton « Reset custom cuts », libellé de synthèse, aperçu du voile à la bonne couleur par coupe. Jonction/scission : les coupes personnalisées reviennent au défaut (les scènes sont renumérotées).
- Tests ajoutés : validation et résolution par coupe, rendu réel fondu + voile blanc + coupe franche (pixels, 99 images), réordonnancement, refus HTTP d'une clé invalide, rendu HTTP avec override, module d'aperçu, parcours Chrome. Local : 96 tests Python, 22 Node, Chrome PASS. CI exacte requise avant fusion.
- Aucun déploiement, achat, envoi externe ni courriel. — Taktak
- 2026-12-11 (soir) — État revérifié en direct : main cc362f3d ; PR nº 37, 38, 39 et 40 ouvertes, toutes fusionnables, aucune fusionnée ; aucun nouveau commentaire. PR nº 40 (transitions par coupe) : CI exacte 48727906526 verte sur fd742349 (tests Python et Node, image Docker, sonde, Chromium). Précision sur la PR nº 39 : elle n'est pas « documentation seulement » ; elle modifie server.py (+64/−53, verrou média libéré avant l'envoi de la réponse), web/app.js, web/index.html, web/style.css et deux tests, en plus des notes. Revérifiée ici sur e982bb1d (94 Python, 21 Node, Chrome PASS) ; CI 48663358853 verte. Aucune fusion vers main, aucun déploiement, aucun courriel, aucun achat ni envoi externe. Note Drive mise à jour. — Taktak

## 11 décembre 2026 (soir) — fondu audio, fondu dans le moniteur, isolation des rendus
- Reprise 18 h : main cc362f3d ; PR nº 37 à 40 ouvertes, non fusionnées. Branche `feat/known-limits` basée sur la nº 40.
- Fondu audio : `transition.audio_crossfade` (booléen optionnel). `engine.py` étend l'audio sur les marges du fondu et chaîne `acrossfade`/`concat` par coupe. Tests : validation, niveaux RMS réels autour de la coupe, durée audio = durée vidéo, sans effet hors fondu ; vérifié aussi avec trame sonore.
- Moniteur : `SequencePreview.dissolveAt` (même règle de marges que le serveur) et couche vidéo `#dissolve-overlay`. Tests Node de la fonction ; Chrome vérifie que la couche apparaît, partiellement transparente et alignée, puis disparaît.
- Isolation : `sandbox.py`, branché dans `engine.run`, `engine.run_render`, les extractions PCM d'`engine.py` et de `music.py`. Démarrage du serveur : valeurs `C4PCUT_RENDER_*` invalides refusées, état affiché.
- Faille trouvée en écrivant le test : manifeste DASH importé comme vidéo → requête HTTP sortante de FFmpeg à l'import, non arrêtée par `-protocol_whitelist file,pipe`. Corrigée par `-format_whitelist`. HLS et concat étaient déjà refusés par FFmpeg 6.1 lui-même.
- Local : 105 tests Python, 23 Node, Chrome PASS (isolation active, espace réseau vide disponible dans cet environnement). CI exacte requise. Aucune fusion, aucun déploiement, aucun courriel, achat ni envoi externe. — Taktak

## 11 décembre 2026 — reprise de la file privée et fiabilité des projets

- Relu la note Drive, les PR nº 39 à 41 et la section 6 de FINALISATION. La CI 48901782693 a réussi sur f0d2b17e. Les PR nº 37 à 41 sont ouvertes et main est à cc362f3d.
- La réservation de quota et la mise en file de l’export partagent une transaction. Reprise des tâches en attente avec leur identifiant, leurs coupes et leurs pistes, même si le montage diffère de la dernière sauvegarde. Les tâches annulées et les encodages interrompus restent comptabilisés et ne repartent pas. Protection du stockage contre le démarrage d’une deuxième instance.
- Le sélecteur de projets affiche le dernier MP4 disponible. Le téléchargement lit la taille et le contenu à partir du même fichier ouvert. La publication des sous-titres conserve une copie de secours jusqu’au remplacement du MP4.
- Échecs de sauvegarde et de réouverture couverts par des tests de régression. Les pistes de travail suivent la validation du manifeste. La réouverture valide les trois médias avant leur remplacement et revient aux fichiers précédents en cas d’erreur.
- Vérifications privées sur serveur temporaire avec authentification, accès anonyme refusé, exports original et vertical, audio décodé et sous-titres français intégrés et séparés, redémarrage et comparaison des octets. Les 13 tests ciblés de rendu et de reprise et les 23 tests Node ont réussi. Résultat de la suite complète et de la CI à consigner sur la PR.
- En attente de Matt pour la fusion, le déploiement privé, les accès, les autorisations de production, les valeurs commerciales et les modèles locaux. Les quotas disque et le réseau sont déjà attribués selon le commentaire de la nº 41.

## 12 décembre 2026 — encodage séparé et contrôles privés

- CI 48933205376 réussie sur la nº 42 à 5fd68f4f. Python 116 réussites et deux exclusions liées à l’hôte, Node 23/23, Docker privé et Chromium réussis.
- Sur `feat/private-worker-gateway`, ajout d’un service d’encodage principal facultatif, sans réseau externe, données persistantes ni identifiants de compte. Le processus valide de nouveau les pistes et les coupes avant le rendu. Une réponse tronquée, un service absent ou une annulation préservent le MP4 précédent. Une publication interrompue est réconciliée avant la tentative suivante.
- Vérification locale avec FFmpeg dans un autre processus sur une paire de sockets Unix, avec pistes audio et vidéo, logo, musique, incrustation et sous-titres intégrés. Tests de refus des tailles, identifiants et réponses invalides. Les tests de récupération vérifient aussi le cas d’un fichier de sortie disparu.
- Passerelle V3 testée de l’émetteur Node au serveur Python avec deux identités synthétiques. Import, analyse, sauvegarde, réouverture, rendu et révocation contrôlés. Huit soumissions simultanées dans huit espaces ont produit trois MP4. Les cinq refus ont précédé la réservation de quota.
- Suite locale sur cette branche, 126 tests Python réussis sur 129. Trois exclusions liées à l’hôte pour la socket nommée, Docker Compose et DASH. Node 23/23. Consulter la discussion GitHub pour les résultats de la CI.
- Aucune fusion, aucun déploiement, aucun envoi de courriel. L’accès au VPS, la revue des branches, les valeurs commerciales, l’intégration réelle V1 et les modèles locaux restent à confirmer avec Matt.

### 12 décembre 2026 — vérification Docker et Auto Clipper

- CI 48934101005 de la nº 43 sur 41b2927b réussie. Python 127 réussites, 2 exclusions selon l’hôte, Node 23/23, Chromium et contrôle Docker avec deux conteneurs. Export réel de 0,5 seconde, relecture des sous-titres intégrés et vérification du montage en lecture seule.
- Quatre exports courts via un processus séparé, QHD et 4K en paysage et portrait, tous à 30 images décodées avec son sur une seconde synthétique. Le plus grand pic mesuré sur un processus enfant était de 895 Mio. La mesure ne couvre ni la mémoire cumulée du service ni une charge prolongée sur le VPS.
- Auto Clipper partage maintenant l’encodage isolé, sa validation et la gestion des erreurs. Les réglages de la séquence principale ne se propagent pas aux extraits. Tests locaux avec recadrage temporel, décalage des sous-titres, téléchargement authentifié et préservation de l’export principal. Vérification Docker étendue à un deuxième export de 0,6 seconde. Nouvelle CI à consulter sur la nº 43.

- Référence canadienne revérifiée sur la fiche Apple du 12 décembre. Les deux paliers mensuels nommés correspondent au catalogue inactif. Les prix annuels restent à approuver. Chiffres et mesures des quatre formats dans docs/COMPETITOR_CAPCUT.md. Aucun montant modifié.

### 12 décembre 2026 — projets restaurés et import SRT

- Sur la base `c2ee9bcb0037`, un fichier `project.json` contenant `null` a fait échouer la liste HTTP de tous les projets avec un statut 500. Des lignes vides successives dans un SRT ont aussi provoqué un refus à l’import. Les trois tests de régression ont reproduit les erreurs avant modification.
- Après correction, les trois tests ciblés passent en local. Six formes de manifeste invalide sont signalées sans modifier les fichiers de travail ni le dernier export. La liste répond 200, l’ouverture du projet illisible 400 et celle du projet valide 200. Les trois variantes SRT conservent texte multiligne et minutage après réexport.
- La [procédure privée de la nº 44](https://github.com/takatakca/C4PCUT/pull/44#issuecomment-7664254597) référence la version de base. Pour une nouvelle version, relever ses propres empreintes et sa CI. Aucun déploiement effectué.

### 15 décembre 2026 — sauvegarde en fin de vidéo

- Sur 09e4f933344d, les tests ont reproduit deux sauvegardes HTTP 200 devenant illisibles après limitation à la durée source. Un sous-titre commençait à la fin de la vidéo et un titre devenait plus court que le minimum. Un bloc SRT de 1 ms disparaissait aussi au découpage.
- Les contrôles portent maintenant sur la durée effectivement enregistrée. Tests ciblés locaux réussis (11/11) avec refus HTTP 400, manifeste précédent identique octet par octet, réouverture HTTP 200 et réimport du SRT. Node 23/23. Les anciennes sauvegardes ne sont pas réécrites.
- [Suivi de la certification privée](https://github.com/takatakca/C4PCUT/issues/47) pour la CI, les empreintes et les preuves sur la cible. Aucune fusion ni mise en service.

## 16 décembre 2026 — quotas disque et sortie réseau de l'éditeur (session Claude)
- État relu avant d'agir : PR nº 37 à 41 et 43 à 45 fusionnées par le propriétaire ; main 90a17277, CI 49856460836 verte ; PR nº 46 ouverte (autre fil, non touchée) ; suivi nº 47 ouvert. Les notes Drive et GitHub laissaient « quotas disque et règles de sortie réseau annoncés sur la nº 41 » à cette session.
- Constat : depuis la nº 43, le worker d'encodage tourne avec `network_mode: none`, mais l'éditeur (API) lance encore FFmpeg pour les imports, sondes, miniatures et analyses avec un réseau sortant. Aucun quota disque n'existait.
- Quotas : `storage_quota.py` ; contrôle central dans `server.prepare_media_response` (HTTP 507) ; plafond de sortie calculé au démarrage du rendu dans `main_render.MainRender.render`, appliqué à l'encodeur local (rlimit) et au résultat accepté du worker ; valeurs invalides refusées au démarrage.
- Sortie réseau : `compose.egress.yaml` (éditeur sur réseau interne, port publié retiré) et `edge_proxy.py` (relais TCP asyncio, 64 connexions, cible validée). Étape CI : démarrage de l'overlay, santé via le relais, contrôle positif depuis le relais, puis échec exigé de la connexion sortante et de la résolution DNS depuis l'éditeur.
- Tests ajoutés : `tests/test_storage_quota.py` (5), `tests/test_edge_proxy.py` (6). Local : 144 Python, 23 Node, Chromium PASS. Conflit probable et mineur avec la PR nº 46 dans `.github/workflows/ci.yml` (deux ajouts au même endroit).
- Non fait : essai sur le VPS/Coolify, quota de système de fichiers, limites des journaux. Aucune fusion, mise en service, courriel, achat ni envoi externe. — Taktak
- 16 décembre, 12 h 40 — Pendant ce travail, le propriétaire a fusionné la nº 46 (main a4ad3d70, CI 49859270294 verte). Branche reportée sur ce main ; conflit de `ci.yml` résolu en gardant l'étape de la nº 46 telle quelle et en ajoutant la mienne après. Première CI de la nº 48 (49858828096, avant report) : tests Python, Node et Chromium réussis, relais joignable dans Docker (`/healthz` 200 à travers lui), échec de ma propre vérification du port non publié, mal écrite ; remplacée par `docker inspect`. Suite locale après report : 145 tests Python, 23 Node. — Taktak
