"""Private main exports, with restart recovery for admitted, waiting jobs."""
import json
import logging
import math
import os
import shutil
import sqlite3
import subprocess
from pathlib import Path

import audio_tracks
import capabilities
import captions
import engine
import projects
import storage_quota
import titles
import video_library
import video_tracks
from render_queue import Cancelled, StorageBusy


def result_urls(project, has_captions):
    return {"url": "/api/export/" + project,
            "captions_url": "/api/captions/" + project if has_captions else None}


class MainRender:
    def __init__(self, job, payload, policy):
        self.folder = job["folder"]
        self.scenes = job["clips"]
        self.metadata = job["metadata"]
        for name in ("source.media", "music.wav", "logo.png", "pip.mp4", "rendering.mp4", "rendering.srt"):
            if (self.folder / name).is_symlink():
                raise ValueError("Invalid media path")
        # Use the same validated, path-free edit representation as saved projects.
        # Do not restore the saved revision over potentially newer working media.
        edit = {**payload, "name": "Export", "selected": payload["clips"],
                "studio_brief": None, "source_mime": "",
                "audio_tracks": payload.get("audio_tracks", job.get("audio_tracks", [])),
                "video_tracks": payload.get("video_tracks", job.get("video_tracks", []))}
        self.state = projects.validate_state(
            edit, self.scenes, self.metadata, (self.folder / "music.wav").is_file(),
            (self.folder / "logo.png").is_file(),
            job.get("pip_meta") if (self.folder / "pip.mp4").is_file() else None, job)
        state = self.state
        self.selected = engine.validate_edits(state["selected"], self.scenes, state["edits"], state["order"])
        self.duration = sum(c["end"] - c["start"] for c in self.selected)
        self.mapped = captions.remap(state["cues"], self.selected)
        self.audio_tracks = audio_tracks.resolve(job, state["audio_tracks"])
        self.video_tracks = video_tracks.resolve(job, state["video_tracks"])
        engine.validate_render_budget(state["preset"], state["framing"], self.duration, state["quality"])
        if policy:
            policy.render(state["preset"], state["framing"], state["quality"], self.duration,
                          self.metadata, state["caption_mode"], state["use_music"] or bool(self.audio_tracks))

    def snapshot(self, plan):
        return json.dumps({"version": 1, "plan": plan, "scenes": self.scenes, "state": self.state},
                          allow_nan=False, ensure_ascii=False, separators=(",", ":"))

    def submit(self, queue, ledger, scope, *, limit=None, plan=None, existing=None):
        if ledger is None:
            return queue.submit(self.folder.name, self.render, scope=scope)
        ident = existing

        def admit():
            nonlocal ident
            if ident is None:
                ident = ledger.reserve(self.folder.name, "main", self.duration, limit,
                                       snapshot=self.snapshot(plan), captions=bool(self.mapped))
            return ident

        def claim():
            try:
                ledger.claim(ident)
            except (OSError, sqlite3.Error) as exc:
                raise StorageBusy() from exc

        return queue.submit(self.folder.name, self.render, scope=scope, admit=admit, claim=claim,
                            on_finish=lambda status: ledger.finish(ident, status))

    @classmethod
    def from_snapshot(cls, folder, record, policy):
        if record["version"] != 1 or (folder / "source.media").is_symlink():
            raise ValueError("Invalid render snapshot")
        metadata = engine.probe(folder / "source.media")
        job = {"folder": folder, "metadata": metadata,
               "clips": projects.validate_segments(record["scenes"], metadata["duration"])}
        edit = record["state"]
        if edit["pip"]["enabled"]:
            job["pip_meta"] = video_library.metadata(folder / "pip.mp4")
        return cls(job, {**edit, "clips": edit["selected"]}, policy)

    @classmethod
    def for_clip(cls, job, ranges, payload, policy):
        """Represent a suggested window as trims of a full source partition."""
        scenes = [{"id": i, "start": part["start"], "end": part["end"]}
                  for i, part in enumerate(ranges)]
        scenes[0]["start"] = 0
        scenes[-1]["end"] = job["metadata"]["duration"]
        projects.validate_segments(scenes, job["metadata"]["duration"])
        # Only Auto Clipper settings apply. Never inherit tracks, logos or edits
        # from the main timeline or let a request override the selected ranges.
        keys = ("cues", "caption_mode", "use_music", "music_gain", "source_gain",
                "preset", "framing", "quality")
        edit = {key: payload[key] for key in keys if key in payload}
        edit.update(clips=list(range(len(scenes))), edits={str(i): part for i, part in enumerate(ranges)},
                    audio_tracks=[], video_tracks=[])
        return cls({"folder": job["folder"], "metadata": job["metadata"], "clips": scenes}, edit, policy)

    def encode(self, cancel, progress, temp, subtitle):
        state = self.state
        logo, pip = state["logo"], state["pip"]
        title_items = titles.for_output(state["titles"], self.duration)
        soft = state["caption_mode"] == "soft"
        engine.render(
            self.folder / "source.media", temp, self.selected, self.metadata["audio"],
            subtitle if self.mapped and soft else None,
            self.folder / "music.wav" if state["use_music"] else None,
            state["music_gain"], state["source_gain"],
            burn_ass=captions.to_ass(self.mapped, state["caption_mode"]) if self.mapped and not soft else None,
            preset=state["preset"], framing=state["framing"], quality=state["quality"],
            cancel=cancel, progress=progress, title_ass=titles.to_ass(title_items) if title_items else None,
            logo_path=self.folder / "logo.png" if logo["enabled"] else None, logo_position=logo["position"],
            logo_size=logo["size"], logo_opacity=logo["opacity"], logo_start=logo["start"], logo_end=logo["end"],
            pip_path=self.folder / "pip.mp4" if pip["enabled"] else None, pip_settings=pip,
            transition=state["transition"], audio_tracks=self.audio_tracks, video_tracks=self.video_tracks,
            max_output_bytes=getattr(self, "max_output_bytes", None))

    def write_output(self, temp, subtitle, cancel, progress):
        if self.mapped:
            subtitle.write_text(captions.to_srt(self.mapped), encoding="utf-8")
        if "C4PCUT_WORKER_SOCKET" in os.environ:
            import render_worker
            render_worker.dispatch(os.environ["C4PCUT_WORKER_SOCKET"], self, temp, cancel, progress)
        else:
            self.encode(cancel, progress, temp, subtitle)
        if cancel.is_set():
            raise Cancelled()

    def render(self, cancel, progress):
        # Complete a previous rollback before reusing its staging files.
        reconcile_output(self.folder)
        temp = self.folder / "rendering.mp4"
        subtitle = self.folder / "rendering.srt"
        # The export may use only the room left in this storage root, checked when the job starts.
        self.max_output_bytes = storage_quota.output_cap(self.folder.parent)
        try:
            self.write_output(temp, subtitle, cancel, progress)
            publish(self.folder, bool(self.mapped))
            return result_urls(self.folder.name, self.mapped)
        finally:
            if not (self.folder / "publishing").exists():
                temp.unlink(missing_ok=True)
                subtitle.unlink(missing_ok=True)


def publish(folder, has_captions):
    """Keep the previous subtitle recoverable until the MP4 rename commits the pair."""
    current = folder / "export.srt"
    previous = folder / "previous.srt"
    marker = folder / "publishing"
    if current.is_symlink() or previous.is_symlink() or marker.is_symlink():
        raise ValueError("Invalid export path")
    if current.is_file():
        shutil.copyfile(current, previous)
    else:
        previous.unlink(missing_ok=True)
    marker.touch(exist_ok=False)
    try:
        if has_captions:
            (folder / "rendering.srt").replace(current)
        else:
            current.unlink(missing_ok=True)
        (folder / "rendering.mp4").replace(folder / "export.mp4")
    except BaseException:
        reconcile_output(folder)
        raise
    try:
        reconcile_output(folder)
    except OSError:
        # The MP4 rename already committed the pair. Cleanup can be retried.
        logging.warning("Export published with cleanup pending")


def reconcile_output(folder):
    """Roll back a partially published pair and discard uncommitted render files."""
    marker = folder / "publishing"
    previous = folder / "previous.srt"
    temp = folder / "rendering.mp4"
    if marker.exists() and temp.exists():
        current = folder / "export.srt"
        if previous.is_file() and not previous.is_symlink():
            # A second interruption during rollback must leave the backup intact.
            staged = folder / "rendering.srt"
            if staged.is_symlink():
                raise ValueError("Invalid subtitle staging file")
            shutil.copyfile(previous, staged)
            staged.replace(current)
        else:
            current.unlink(missing_ok=True)
    marker.unlink(missing_ok=True)
    previous.unlink(missing_ok=True)
    temp.unlink(missing_ok=True)
    (folder / "rendering.srt").unlink(missing_ok=True)


def recover(server, queue):
    """Recover waiting jobs in admission order, scoped to the configured storage roots."""
    roots = [(None, Path(server.storage), server.ledger, None)]
    if server.workspaces:
        roots = [(ws.slug, ws.storage, ws.ledger, ws.policy) for ws in server.workspaces.values()]
    waiting = []
    for scope, root, ledger, policy in roots:
        for folder in root.iterdir():
            if projects.ID.fullmatch(folder.name) and not folder.is_symlink() and folder.is_dir():
                reconcile_output(folder)
        for created, ident, project, seconds, raw in ledger.waiting():
            waiting.append((created, ident, project, seconds, raw, scope, root, ledger, policy))
    for _, ident, project, seconds, raw, scope, root, ledger, policy in sorted(waiting, key=lambda row: row[0]):
        try:
            record = json.loads(raw)
            if record["version"] != 1 or not projects.ID.fullmatch(project) or not projects.ID.fullmatch(ident):
                raise ValueError("Invalid queued export")
            folder = root / project
            if folder.is_symlink() or not folder.is_dir() or (folder / "source.media").is_symlink():
                raise ValueError("Invalid project folder")
            if server.studio_gateway is not None:
                profile = server.plan_profiles[record["plan"]]
                policy = capabilities.intersect(profile.policy, policy)
            elif record["plan"] is not None:
                raise ValueError("Gateway configuration changed")
            render = MainRender.from_snapshot(folder, record, policy)
            if math.ceil(render.duration) != seconds:
                raise ValueError("Inconsistent render duration")
            render.submit(queue, ledger, scope, existing=ident)
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError,
                OSError, RuntimeError, subprocess.SubprocessError):
            logging.warning("Could not recover a queued export", exc_info=True)
            ledger.finish(ident, "failed")

def previous_status(ledger, storage, ident):
    """Return only the latest terminal outcome in this authenticated workspace."""
    record = ledger.last_export(ident) if ledger else None
    if not record:
        raise KeyError("Unknown render")
    project, status, has_captions = record
    if not projects.ID.fullmatch(project) or status not in ("completed", "cancelled", "failed", "interrupted"):
        raise KeyError("Unknown render")
    folder = Path(storage) / project
    if folder.is_symlink() or not folder.is_dir():
        raise KeyError("Missing project")
    if status == "completed":
        expected = ["export.mp4", "export.srt"] if has_captions else ["export.mp4"]
        if any((folder / name).is_symlink() or not (folder / name).is_file() for name in expected):
            return {"status": "failed", "reason": "missing_output", "progress": 0, "result": None}
        return {"status": status, "progress": 100, "result": result_urls(project, has_captions)}
    if status == "interrupted":
        return {"status": "failed", "reason": "interrupted", "progress": 0, "result": None}
    return {"status": status, "progress": 0, "result": None}
