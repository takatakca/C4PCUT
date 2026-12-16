# C4PCUT — TAKATAK AUTO CUT

Local-first automated video editing studio inspired by the supplied reference. The first release implements actual FFmpeg scene detection, selectable cuts, a preview and MP4 rendering. The Python-style script panel is a visualization of trusted operations, never arbitrary executable user code.

## Run locally
Requires Python 3.11+ and FFmpeg/ffprobe on PATH.
```sh
python3 server.py
```
Open http://127.0.0.1:8765. Import an MP4, MOV or WebM, analyze, click a segment to preview, toggle Keep to select clips, then export.

No paid services or API keys required. Temporary files are removed on normal shutdown. This is a single-user localhost prototype, not a public server. Do not expose it through Coolify until authentication, workspace isolation, rate limits, storage retention and worker quotas are implemented.

## Test
```sh
python3 -m unittest discover -s tests -v
```
FFmpeg integration tests are skipped when binaries are missing.

See [project status](docs/PROJECT_STATUS.md), [worklog](WORKLOG.md) and [finalisation status](docs/FINALISATION.md).

Timeline enhancement: analysis also generates genuine scene thumbnails and source audio peak envelopes. Click the ruler to seek; undo/redo restores scene selection within the active session. Effects, captions and music tracks remain placeholders.

Click a scene to select it, edit its in/out times (seconds) and choose an effect, then Apply. Undo/redo covers selection and edits. The monitor shows source footage; the exported MP4 reflects trims and effects.

## Captions
Import an SRT file or optionally generate captions on the local CPU. Install optional dependencies with `python -m pip install -r requirements-ai.txt`, obtain a compatible local CTranslate2 Whisper model separately, and start with `C4PCUT_WHISPER_MODEL=/absolute/model/path python server.py`. No model downloads or hosted AI are triggered by the application. The source preview displays timed captions; export embeds a selectable MP4 subtitle track and offers a remapped SRT. Burned-in animated subtitles and word timing remain future work. Local transcription is optional and requires separate model testing.

## Music and beat cuts
Import an audio file up to 64 MB, or detect onsets from the original soundtrack. The local transient detector plots onset markers and an approximate BPM when enough intervals exist. Mix music with source audio using independent gain controls. Music is anchored to source time; selected cuts remove matching music intervals and short music is padded with silence. Beat-cut mode explicitly replaces scene cuts, trims and effects while keeping captions. Source monitor remains unmixed; export applies the mix. Music settings and replacing the segmentation are not part of undo history. No external services required.

## Cinematic presets
Choose Fade through black or Slow push-in in the scene effect selector. Auto cinematic applies a deterministic alternating set of zoom, warm, fade and contrast effects to selected scenes; existing trims are retained and undo restores edits. Zoom normalizes the sequence to 30 fps. Fades do not overlap, so subtitle/audio mapping remains unchanged. Preview still shows source footage, not rendered effects.

### Burned-in caption styles
Choose Classic, Bold or Karaoke before exporting. These styles are permanently rendered into the output pixels using FFmpeg/libass (requires FFmpeg with the ass filter and DejaVu Sans or a fallback font). SRT export remains available. Karaoke splits each cue's duration evenly across its words; it is not measured word-level speech alignment. Preview is an approximation. Selectable subtitles remain the default.

## AI Director
Analyze media, choose a preset (deterministic, ignores free-form prompt semantics) or Ollama, set a maximum duration, generate and review a plan, then explicitly apply it. Undo restores previous scene selection and edits. The optional AI mode requires Ollama already listening on 127.0.0.1:11434 with an installed model named in C4PCUT_OLLAMA_MODEL. It receives only bounded scene timestamps, caption excerpts and onset counts, not images or audio; no arbitrary code execution. Output is validated against source bounds, effect allowlist and duration. Actual model quality and availability require local testing. No cloud endpoint or model pull is triggered.

## Auto Clipper
Analyze footage, choose 15/30/60 seconds, up to ten suggestions and a fixed look. Candidate windows are ranked using available caption coverage, local audio onsets and scene boundaries; near-duplicate windows are rejected, so shorter media may return fewer clips. This is heuristic ranking, not a guarantee of virality or visual understanding. Preview seeks source footage. Render a candidate or render all sequentially; every MP4 uses current caption and music settings. Results are separate from the main edit. Generating another batch replaces previous batch files for that source; download any needed exports first. All files remain local and temporary. Social aspect ratios, persistent batch storage and model-ranked highlights remain planned.

## Social exports and private deployment
Choose original, vertical, square or landscape formats in 720p/1080p presets. Fit pads; crop centers the image (not AI subject tracking). Both main export and clipper use the selected format. Preview remains source footage. See [private Docker deployment guide](docs/DEPLOYMENT.md). No public deployment or persistent library is included.

## Saved projects
Save explicitly to preserve source media, validated scene edits, captions, export settings and a soundtrack snapshot. Open restores the saved edit and regenerates timeline visuals. Undo history and clipper batches are not restored. Default storage remains temporary; set C4PCUT_DATA_DIR to an owner-only persistent directory or use the Compose persistence overlay. Delete permanently removes the selected project and media after confirmation. Maximum eight imported project folders per storage root; abandoned unsaved imports may require owner cleanup. Use browser-supported MP4 footage for reliable reopen playback. See deployment guide for disk precautions.

The project picker lists unsaved or unreadable imports for deletion and provides Last MP4 when an export is available. Only saved projects can be opened for editing. Source MIME is saved separately from the editable project name.

## Rendering queue and quality
Main export uses a bounded queue (one worker, maximum three active jobs, one per project). The interface polls measured FFmpeg output time and offers cancellation. All other media mutations are blocked while the queue is active to keep source/soundtrack stable. Completed export URLs refer to the latest project export. With persistent storage, the private ledger queues validated edits across restarts. Waiting exports resume in order under their original quota reservations. Interrupted work is reported and never automatically charged again. The clipper runs synchronously. QHD/4K portrait and landscape presets are available with fixed compact/standard/high CRF profiles. Explicit QHD renders are limited to 120 seconds and 4K to 60 seconds; upscaling cannot recover missing source detail. High-resolution real-world performance is not yet benchmarked. Progress is estimated from encoded timestamps, and a cancellation arriving after publication may complete normally.

## Private owner access
Optional C4PCUT_OWNER_PASSWORD enables Basic authentication for the entire editor and media API (except minimal health check). Use a unique long password and a trusted local/SSH-tunnel connection. The owner Compose overlay requires a configured password. Cross-origin mutation requests and missing CSRF tokens are rejected. This is a single-owner access boundary, not TAKATAK account integration or a public multi-tenant service.

## Local render usage
The owner-local SQLite ledger records rounded requested output seconds for main and clipper render attempts, with terminal outcomes. Optional C4PCUT_MONTHLY_RENDER_SECONDS sets a UTC calendar-month cap; unset means no cap. Cancelled, failed and interrupted accepted attempts still count toward this resource protection cap; queue rejections are excluded. This is not billable usage, no payments or customer subscriptions are enabled. Persistent storage retains the ledger across restarts. See docs/STUDIO_INTEGRATION.md for the proposed future account boundary.

## Private workspace mode
Optional administrator-provisioned workspace configuration gives each workspace separate project directories, in-memory job maps, CSRF tokens, and SQLite usage ledgers. Render status and cancellation are workspace-scoped; one shared worker and mutation lock protect host capacity. Credentials are workspace slug + unique high-entropy password over the private SSH tunnel. This is not public multi-tenant hosting or live TAKATAK login. The default single-owner mode is unchanged. See docs/DEPLOYMENT.md for setup and limits.

## Import a TAKATAK Studio creative brief
With footage imported, attach a TAKATAKSTUDIO production_request_pack v1 JSON (maximum 16 KiB). Review the populated project name and Director prompt; explicitly save to keep the whitelisted creative brief with the project. No jobs, identities, billing permissions, remote URLs or publishing instructions are imported. No AI runs until explicitly requested. This is offline interoperability, not SSO.

Optional private gateway assertion verifier has been implemented for future Studio service-to-service integration. It is disabled by default, requires a server-side workspace mapping and private signing key, verifies short-lived request-bound claims, and rejects replay within one running process. No V1 issuer or public SSO is connected. See docs/STUDIO_INTEGRATION.md.

Gateway receiver v2 adds mandatory exact body digest, bounded authenticated body staging and persistent SQLite nonce reservations. V1 assertions are rejected. See the v2 contract in docs/STUDIO_INTEGRATION.md.

Server-only Node issuer reference: integration/studio-issuer.mjs verifies injected authoritative workspace permission and dedicated C4PCUT entitlement before signing exact request bytes. It is not wired into TAKATAK v1; disabled by default and cannot be used as a browser token endpoint. Cross-language tests cover its compatibility with the Python receiver.

The reference issuer validates an explicit, current C4PCUT product grant for every plan, including Free. A disabled Canadian price catalog is validated separately; no plan selection can grant access or initiate payment. Plan quotas remain undecided.

Private grant registry reference: see docs/PRIVATE_GRANTS.md for offline explicit provisioning and revocation, audit history and read-only Node lookup. No actual clients were provisioned and no invoices are generated.

A read-only V1 GrowthSubscription adapter candidate is available in integration/v1-billing-adapter.mjs with explicit rollout flag and dedicated proposed plan keys. It is not connected to live V1 or Stripe; mocked integration tests exercise the contract.

Commercial catalog preflight candidate checks the proposed disabled C4PCUT product against V1 ProductCatalog shape, without mutation. See docs/V1_CATALOG_HANDOFF.md.

Optional private workspace capability profiles constrain export size/quality/duration, projects and selected AI/media features, before render quota reservation. No commercial plan allowances are assigned yet; see docs/DEPLOYMENT.md.

Gateway protocol v3 binds the validated plan to explicit server-managed profiles and intersects with workspace restrictions. Shared monthly ledger prevents quota reset on plan change. No commercial allowance defaults or live V1 wiring.

Editor account panel shows the authenticated plan or local/private mode, configured capability limits, monthly render-attempt usage, and disabled unavailable controls. Refresh manually or every 30 seconds while visible/idle. Server remains authoritative; no checkout or subscription management is simulated.

Chromium smoke in CI exercises the real private editor with generated two-second footage: restricted workspace, import/analyze/render/download, quota exhaustion and saved project lifecycle. No customer media or provider calls. Editor now disables export when known remaining quota is insufficient and serializes mutations during account refresh.

Private operator reporting: `python admin_report.py` reads configured workspaces, plan profiles, grant state and monthly ledger usage without initializing or changing ledgers. No HTTP administration route or live billing integration; see docs/PRIVATE_GRANTS.md.

C4PCUT ADMIN V2: append `--html /private/new-report.html` to the private admin report command to create a standalone visual dashboard. Status groups, usage meters, effective capabilities and summary metrics are available offline; no external scripts, HTTP admin endpoint, billing controls or live data connection. New files only, mode 0600.

Optional monitor effect preview applies approximate browser filters for committed scene edits (mono, warm, contrast, fade, zoom) at source time. Trimmed/excluded portions show original footage. Toggle off for unmodified source view. It is not an exact FFmpeg/output framing, cut-sequence or music preview.

Play edited sequence previews selected trims in source order, jumps across excluded ranges, and exposes a separate edited-time scrubber. Playback is approximate (browser seek/frame timing), source audio only; no soundtrack mix or export geometry preview. No rendering quota is consumed by playback.

Edited sequence audio monitor uses the normalized private WAV soundtrack and source-time cut alignment, approximate drift correction and volume controls. It pauses music on seeks/stalls/stop and restores ordinary source volume. Browser mixing is not FFmpeg limiter-accurate; mobile autoplay/volume behavior may vary. No render quota for preview.

Timeline output-order strip supports drag-and-drop and earlier/later buttons. Explicit selected-scene permutation drives playback and FFmpeg export; saved projects preserve order, old projects default to chronological. Source tracks remain chronological; captions and music follow source intervals into output order. No arbitrary overlapping multi-layer editing yet.

Output title track: up to 12 non-overlapping plain-text titles, top/center, anchored to edited output time, persisted with projects and burned into main MP4 alongside optional captions. Sequence playback provides approximate preview. Titles extending past shortened output are clipped or hidden. Auto Clipper remains independent; arbitrary video/image layers are not yet implemented.

Graphic title presets: classic, purple banner and dark banner; top, center or lower-left third above normal caption area. Fixed colors and styles only; existing projects default to classic. Monitor styling is approximate; MP4 composition uses libass.

Single PNG watermark: 2 MiB upload, maximum 1024×1024, fixed corner and size, normalized into private RGBA PNG. Saved project revisions retain the asset independently. Main MP4 only; no general image/video layering. Browser preview is approximate.

Watermark V2: adjustable 10–40% size relative to shorter output edge, 10–100% opacity, optional edited-time interval. Exact authenticated asset URLs, no query parameter needed; monitor uses a local blob and releases it on project change. Existing saved watermark settings default to full duration/20%/opaque. No general image/video layer yet.

Developer engine increment: a bounded secondary MP4 can be normalized to silent H.264 (30 seconds, 24 MiB input, maximum 720-pixel output edge) and composited at an edited-time offset with a selected source trim and corner. Supports coexistence with existing logo/title/caption filters in the engine. No HTTP upload, editor controls or project persistence for the secondary video yet; do not expose this directly to clients.

Picture-in-picture editor: one private silent secondary MP4 per project, corner/size, edited-time start, secondary source trim and duration. Saved revisions preserve the video; authenticated preview uses a local blob. Main export only; preview synchronization is approximate. Existing projects have no secondary video by default.

Sequence transitions: hard cuts or dip through black/white between adjacent selected scenes, adjustable 0.2–2s, shortened automatically for short scenes. The effect preserves output duration and audio/subtitle timing, is saved with the project and supports undo/redo. Approximate browser preview; applies to base video, not overlay layers.

Cross-dissolve: a fourth transition mode blends the outgoing and incoming scenes over 0.2–2s on export. Output duration, audio and subtitle timing are unchanged: the overlap uses source handles (footage just after the outgoing cut and just before the incoming cut), so with back-to-back scenes the blend shows the neighbouring footage. A boundary without handles (scene ending at the source end, or starting at 0) stays a hard cut. Exports using a dissolve are normalized to 30 fps. Audio is not crossfaded. The program monitor shows hard cuts; the blend exists only in the exported file.

Per-cut transitions: the chosen mode and duration are the default for every cut. The Cut picker selects one boundary (named by the scene it follows) and gives it its own transition; hard cuts, dips and cross-dissolves can be mixed in one export. A custom cut travels with its outgoing scene when scenes are reordered, is saved with the project and supports undo/redo. Joining or splitting scenes renumbers them and resets custom cuts to the default.

Audio crossfade: an optional checkbox makes cross-dissolved cuts also crossfade the sound over the same source handles (source audio and soundtrack). Off by default; dips and hard cuts keep hard audio cuts. It is applied on export only.

Monitor dissolve preview: during sequence playback a second, muted copy of the source is drawn over the playing scene around each cross-dissolved cut, using the same handle rule as the renderer. It is approximate: it can start late while the second layer seeks, does not include scene effects, and the audio crossfade is not previewed. Use "Preview rendered MP4" for the exact result.

Media process confinement (`sandbox.py`): every FFmpeg/ffprobe child runs with a minimal environment, no stdin, resource limits (CPU time, 4 GiB output file size via `C4PCUT_RENDER_MAX_FILE_MB`, open files, no core dumps, optional address-space cap via `C4PCUT_RENDER_MEMORY_MB`), and per-input protocol (`file,pipe`) and demuxer whitelists. The demuxer whitelist rejects manifest formats (DASH, HLS, concat scripts, SDP) disguised as uploads; without it a crafted DASH manifest made FFmpeg request an arbitrary URL at import time. Where unprivileged user namespaces are allowed, children also run in an empty network namespace (`C4PCUT_RENDER_NETNS=auto|required|off`; `required` refuses to start otherwise). Default Docker seccomp blocks user namespaces, so in the shipped container the whitelists and limits apply but the network namespace does not. This is process-level hardening, not a replacement for separate network-isolated render workers before any public service.

Manual scene splitting: select a retained scene and move the source playhead inside its trim, then split. Each part must retain at least 0.1s; 60-scene limit. Existing selection/order and per-scene effects are remapped, captions and soundtrack stay source-anchored. The split starts a new undo history and is persisted when saving the project. Scene-based transitions/effects can restart at the newly created boundary.

Manual split history update: undo/redo now restores the server-side source partition through a bounded compare-and-swap endpoint, with refreshed thumbnails. The history is session-local and cleared on reopen or reanalysis. No general cross-device editing or version history.

Join adjacent scenes when both are retained consecutively in source/output order, their trims touch and their effects match. Joining preserves retained duration, removes the internal transition, and may change scene-local effect timing. Undo/redo is server-backed; save to persist the layout.

Editor shortcuts outside text fields and buttons: Ctrl/Command+Z undo, Ctrl/Command+Shift+Z or Ctrl+Y redo, S split, J join. Split/join retain confirmation and server validation. Disabled actions are not invoked.

Project media management: inventory lists working music/logo/secondary video; explicit remove actions leave the primary source and last saved revisions untouched until a new save. One asset of each kind remains the current limit. No general asset library yet.

Project image library: archive the current normalized PNG logo, deduplicate by SHA-256, retain up to 8 images and 16 MiB total, activate an archived image as the working logo, or explicitly delete an archive. Archives persist independently of project saves and are deleted with the project. Activation/deletion does not modify existing saved logo revisions. One active logo only; not yet simultaneous image tracks.

Secondary video archive: retain up to four normalized silent MP4s (48 MiB total), reactivate or delete by content ID, with saved revisions independent. Only one active secondary clip is rendered at once.

Audio archive: up to four normalized stereo WAV soundtracks, 160 MiB aggregate per project, deduplicated and independently archived. Archive/activation require music entitlement; listing and deletion remain available for recovery. Activation replaces the single working track; no simultaneous multitrack mixing yet.

Multitrack audio V1 backend: up to four archived WAV tracks can be mixed at independent output-timeline start times with source in-points, durations, gain and mute. Overlapping tracks are mixed during FFmpeg export, including projects whose source video has no audio. Project references are persisted and prevent deleting in-use library assets.

Video overlay tracks V1: up to four archived silent MP4s can be placed simultaneously on the output timeline with independent start, source in-point, duration, corner, size and visibility. Overlays are composited during FFmpeg export and previewed in the program monitor. Project references prevent deleting assets still used by current or saved timelines.

### Optional private encoder

`compose.worker.yaml` moves timeline and Auto Clipper encoding into a separate container. The worker accepts a private Unix socket, receives no owner credentials or project mount and uses Docker network mode `none`. A missing configured worker fails the attempt and preserves the previous export. Import, analysis, media probes and clip selection still run in the API container. See [private deployment and isolated encoder checks](docs/DEPLOYMENT.md#optional-isolated-encoder).

Storage quota and editor egress isolation: see `docs/DEPLOYMENT.md` ("Storage quota", "Optional egress isolation for the editor"). Uploads and renders answer HTTP 507 when a storage root is full; `compose.egress.yaml` removes all outbound network from the editor container.
