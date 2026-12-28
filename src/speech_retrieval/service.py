from __future__ import annotations

import json
import math
import os
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .acquisition import Runner, acquire
from .cached_videos import delete_channel_videos, usable_by_channel
from .catalogue import load_catalogue, load_catalogue_directory
from .channels import ChannelRepository
from .contracts import ChannelRemoval, FailureRecord, LanguageUpdate, UpdateSummary
from .indexing import build_index
from .settings import Settings


def _now() -> str:
    return datetime.now(UTC).isoformat()


def activity_is_alive(activity: object) -> bool:
    if not isinstance(activity, dict):
        return False
    pid = activity.get("pid")
    if not isinstance(pid, (int, str)):
        return False
    try:
        os.kill(int(pid), 0)
    except (OSError, TypeError, ValueError):
        return False
    return True


class CorpusBusyError(RuntimeError):
    """Another update, reindex or removal holds the corpus."""


class Indexer:
    """Foreground updates and full rebuilds of the corpus, and removing a channel."""

    def __init__(self, settings: Settings, *, runner: Runner | None = None):
        self.settings = settings
        self.runner = runner
        self.state_path = settings.data_dir / "reports" / "update-state.json"
        self.lock_path = settings.data_dir / "reports" / "corpus-operation.lock"

    def _read_state(self) -> dict[str, Any]:
        try:
            value = json.loads(self.state_path.read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def _write_state(self, state: dict[str, Any]) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.state_path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        temporary.replace(self.state_path)

    def _start(self, operation: str) -> tuple[str, dict[str, Any]]:
        started_at = _now()
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            descriptor = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError as error:
            try:
                owner = int(self.lock_path.read_text(encoding="utf-8"))
                os.kill(owner, 0)
            except (OSError, TypeError, ValueError):
                self.lock_path.unlink(missing_ok=True)
                return self._start(operation)
            raise CorpusBusyError("another corpus operation is already running") from error
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            output.write(str(os.getpid()))
        state = self._read_state()
        current = state.get("current_activity")
        if current:
            current_record = current if isinstance(current, dict) else {}
            if not activity_is_alive(current):
                stale = FailureRecord(
                    occurred_at=started_at,
                    operation=str(current_record.get("operation", "unknown")),
                    message="Previous corpus operation ended without clearing its activity marker",
                )
                state["recent_failures"] = [
                    stale.model_dump(mode="json"),
                    *state.get("recent_failures", []),
                ][: self.settings.recent_failure_limit]
            else:
                self.lock_path.unlink(missing_ok=True)
                raise CorpusBusyError(
                    "another corpus operation is already recorded: "
                    f"{current_record.get('operation', 'unknown')}"
                )
        state["current_activity"] = {
            "operation": operation,
            "started_at": started_at,
            "pid": os.getpid(),
        }
        state.setdefault("recent_failures", [])
        try:
            self._write_state(state)
        except Exception:
            self.lock_path.unlink(missing_ok=True)
            raise
        return started_at, state

    def _finish(
        self,
        state: dict[str, Any],
        failures: list[FailureRecord],
        *,
        successful_update: str | None = None,
    ) -> None:
        state["current_activity"] = None
        if successful_update is not None:
            state["last_successful_update"] = successful_update
        previous = state.get("recent_failures", [])
        state["recent_failures"] = [
            *(item.model_dump(mode="json") for item in failures),
            *previous,
        ][: self.settings.recent_failure_limit]
        try:
            self._write_state(state)
        finally:
            self.lock_path.unlink(missing_ok=True)

    def _build_index(self, *, incremental: bool) -> dict[str, Any]:
        # A build that was killed leaves its unfinished file, as large as the index. The lock says
        # that no other build is using it.
        for path in (self.settings.data_dir / "index").glob("corpus-*.sqlite3*"):
            path.unlink(missing_ok=True)
        return build_index(
            data_dir=self.settings.data_dir,
            max_ngram=self.settings.max_ngram,
            analyzer=self.settings.analyzer,
            models_dir=self.settings.resolved_models_dir,
            catalogue_dir=self.settings.catalogue_dir,
            incremental=incremental,
            sentence_model_dir=self.settings.resolved_sentence_model_dir,
            sentence_model_threads=self.settings.sentence_model_threads,
        )

    def reindex(self) -> dict[str, Any]:
        """Build the whole index again from the cached captions."""
        _started_at, state = self._start("reindex")
        failures: list[FailureRecord] = []
        try:
            return self._build_index(incremental=False)
        except Exception as error:
            failures.append(
                FailureRecord(occurred_at=_now(), operation="reindex", message=str(error))
            )
            raise
        finally:
            self._finish(state, failures)

    def remove_channel(
        self, channels: ChannelRepository, source_language: str, channel_id: str
    ) -> ChannelRemoval:
        """Remove a channel, and delete everything downloaded from it.

        Only this deletes: a channel that is merely missing from a catalogue keeps its videos. Its
        clips leave search at the next index build. The files go first, so a removal that fails
        leaves the channel listed and can be repeated. It holds the lock of an update, which would
        otherwise read or write the same files.
        """
        channel = channels.get(source_language, channel_id)
        _started_at, state = self._start("remove_channel")
        failures: list[FailureRecord] = []
        try:
            path = channels.catalogue_dir / f"{channel.source_language}.json"
            deleted = delete_channel_videos(
                self.settings.data_dir, load_catalogue(path), channel.id
            )
            channels.remove(channel.source_language, channel.id)
            return ChannelRemoval(channel=channel, videos_deleted=deleted)
        except Exception as error:
            failures.append(
                FailureRecord(
                    occurred_at=_now(),
                    operation="remove_channel",
                    source_language=channel.source_language,
                    channel=channel.id,
                    message=str(error),
                )
            )
            raise
        finally:
            self._finish(state, failures)

    def update_once(self) -> UpdateSummary:
        """Download new videos, then index what changed."""
        started_at, state = self._start("update")
        failures: list[FailureRecord] = []
        languages: list[LanguageUpdate] = []
        index_report: dict[str, Any] | None = None
        try:
            catalogues = load_catalogue_directory(self.settings.catalogue_dir)
        except Exception as error:
            failure = FailureRecord(occurred_at=_now(), operation="update", message=str(error))
            self._finish(state, [failure])
            return UpdateSummary(
                started_at=started_at,
                completed_at=_now(),
                successful=False,
                downloaded=0,
                cached=0,
                failures=1,
                languages=[],
                index=None,
                with_audio=self.settings.with_audio,
                audio_complete=not self.settings.with_audio,
            )
        enabled = [catalogue for catalogue in catalogues if catalogue.enabled_channels]
        if not enabled:
            failure = FailureRecord(
                occurred_at=_now(),
                operation="update",
                message="No enabled channel catalogues were found",
            )
            self._finish(state, [failure])
            return UpdateSummary(
                started_at=started_at,
                completed_at=_now(),
                successful=False,
                downloaded=0,
                cached=0,
                failures=1,
                languages=[],
                index=None,
                with_audio=self.settings.with_audio,
                audio_complete=not self.settings.with_audio,
            )

        target = self.settings.target_videos
        have = {
            catalogue.language: usable_by_channel(self.settings.data_dir, catalogue).total()
            for catalogue in enabled
        }
        # The language with the fewest videos goes first: when YouTube refuses halfway, it is the
        # one that needed the update most.
        enabled.sort(key=lambda catalogue: (have[catalogue.language], catalogue.language))
        remaining = self.settings.acquisition_limit
        below_target = sum(count < target for count in have.values())
        refused = False
        for catalogue in enabled:
            count = have[catalogue.language]
            share = 0
            if count < target:
                # An equal part of what is left, so what one language does not use goes to the next.
                share = math.ceil(remaining / below_target)
                below_target -= 1
            if refused:
                languages.append(
                    LanguageUpdate(
                        source_language=catalogue.language,
                        downloaded=0,
                        cached=count,
                        failures=0,
                        complete=count >= target,
                        videos=count,
                        target=target,
                        stopped="target" if count >= target else "refused",
                    )
                )
                continue
            try:
                arguments: dict[str, Any] = {
                    "config_path": self.settings.catalogue_dir / f"{catalogue.language}.json",
                    "data_dir": self.settings.data_dir,
                    "limit": share,
                    "target": target,
                    "scan_limit": self.settings.scan_limit,
                }
                if self.settings.with_audio:
                    arguments["with_audio"] = True
                    arguments["audio_limit"] = math.ceil(
                        self.settings.acquisition_limit / len(enabled)
                    )
                    arguments["ffprobe"] = self.settings.ffprobe_path
                if self.runner is not None:
                    arguments["runner"] = self.runner
                report = acquire(**arguments)
                downloaded = sum(item.get("status") == "downloaded" for item in report["videos"])
                remaining -= downloaded
                refused = report.get("stopped") == "refused"
                for item in report["failures"]:
                    failures.append(
                        FailureRecord(
                            occurred_at=report.get("completed_at", _now()),
                            operation="acquisition",
                            source_language=catalogue.language,
                            channel=item.get("channel"),
                            item=item.get("video_id"),
                            message=item.get("error", "Acquisition failed"),
                        )
                    )
                for item in report.get("audio_failures", []):
                    failures.append(
                        FailureRecord(
                            occurred_at=report.get("completed_at", _now()),
                            operation="audio",
                            source_language=catalogue.language,
                            channel=item.get("channel"),
                            item=item.get("video_id"),
                            message=item.get("error") or "Audio acquisition failed",
                        )
                    )
                languages.append(
                    LanguageUpdate(
                        source_language=catalogue.language,
                        downloaded=downloaded,
                        cached=int(report.get("cached", 0)),
                        failures=len(report["failures"]),
                        complete=bool(report["complete"]),
                        videos=int(report.get("usable", 0)),
                        target=target,
                        stopped=report.get("stopped"),
                        skipped=dict(report.get("skipped", {})),
                        rechecked=int(report.get("rechecked", 0)),
                        unavailable=int(report.get("unavailable", 0)),
                        audio_requested=len(report["videos"])
                        if report.get("audio_requested")
                        else 0,
                        audio_downloaded=int(report.get("audio_downloaded", 0)),
                        audio_cached=int(report.get("audio_cached", 0)),
                        audio_failed=int(report.get("audio_failed", 0)),
                        audio_complete=bool(report.get("audio_complete", True)),
                        captions_switched=int(report.get("captions_switched", 0)),
                        captions_refused=dict(report.get("captions_refused", {})),
                    )
                )
            except Exception as error:
                failures.append(
                    FailureRecord(
                        occurred_at=_now(),
                        operation="acquisition",
                        source_language=catalogue.language,
                        message=str(error),
                    )
                )
                languages.append(
                    LanguageUpdate(
                        source_language=catalogue.language,
                        downloaded=0,
                        cached=count,
                        failures=1,
                        complete=False,
                        videos=count,
                        target=target,
                        stopped="failed",
                        audio_complete=not self.settings.with_audio,
                    )
                )

        try:
            index_report = self._build_index(incremental=True)
        except Exception as error:
            failures.append(
                FailureRecord(occurred_at=_now(), operation="index", message=str(error))
            )

        completed_at = _now()
        audio_complete = all(item.audio_complete for item in languages)
        successful = (
            index_report is not None
            and all(item.complete for item in languages)
            and (not self.settings.with_audio or audio_complete)
        )
        self._finish(
            state,
            failures,
            successful_update=completed_at if successful else None,
        )
        return UpdateSummary(
            started_at=started_at,
            completed_at=completed_at,
            successful=successful,
            downloaded=sum(item.downloaded for item in languages),
            cached=sum(item.cached for item in languages),
            failures=sum(item.failures for item in languages) + (1 if index_report is None else 0),
            languages=languages,
            index=index_report,
            with_audio=self.settings.with_audio,
            audio_requested=sum(item.audio_requested for item in languages),
            audio_downloaded=sum(item.audio_downloaded for item in languages),
            audio_cached=sum(item.audio_cached for item in languages),
            audio_failed=sum(item.audio_failed for item in languages),
            audio_complete=audio_complete,
            captions_switched=sum(item.captions_switched for item in languages),
            captions_refused=dict(
                sum((Counter(item.captions_refused) for item in languages), Counter())
            ),
        )


def read_update_state(path: Path) -> dict[str, Any]:
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
        return result if isinstance(result, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}
