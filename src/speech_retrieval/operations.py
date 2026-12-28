"""Corpus operations started over HTTP: an update, or a rebuild of the index.

The same `Indexer` the `update --once` and `reindex` commands run, in a worker thread of the serving
process, so a host can keep its corpus fresh without a shell into the container. One operation at a
time: a second request while one is active is answered with the active one, because both callers —
a nightly timer and a person pressing Update now — want the corpus updated, not updated twice.

Operations are recorded in `reports/corpus-operations.json`, newest first and bounded. An operation
still marked active when the process starts ended with the process that ran it, and is recorded as
`interrupted`; nothing resumes. What each update brought is kept for a year in
`reports/corpus-updates.json`, a few facts per update, because a full record is several kilobytes
and only the last fifty of those are kept. The index is swapped in atomically by `build_index`, so the corpus
keeps answering throughout.
"""

from __future__ import annotations

import asyncio
import json
import threading
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

from .contracts import (
    CorpusOperation,
    CorpusOperationKind,
    CorpusUpdate,
    CorpusUpdateLanguage,
    CorpusUpdates,
    UpdateSummary,
)
from .service import Indexer
from .settings import Settings

HISTORY_LIMIT = 50
UPDATES_KEPT = timedelta(days=365)
ACTIVE = ("queued", "running")


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _record_of(operation: CorpusOperation) -> CorpusUpdate:
    """The few facts kept of an update that has ended."""
    summary = operation.summary
    languages = summary.languages if summary else []
    # Before version 0.10 an update recorded neither a target nor why a language stopped, and its
    # counts were of the few videos it looked at.
    counted = bool(languages) and all(item.target is not None for item in languages)
    completed_at = operation.completed_at or operation.created_at
    started_at = operation.started_at or operation.created_at
    error = operation.error
    if summary and summary.index is None:
        error = (
            "The new videos could not be indexed."
            if languages
            else "No channel is enabled, or the channel lists could not be read."
        )
    return CorpusUpdate.model_validate(
        {
            "operation_id": operation.operation_id,
            "status": operation.status,
            "started_at": started_at,
            "completed_at": completed_at,
            "seconds": round(
                (
                    datetime.fromisoformat(completed_at) - datetime.fromisoformat(started_at)
                ).total_seconds(),
                1,
            ),
            "downloaded": summary.downloaded if summary else 0,
            "videos": sum(item.videos for item in languages) if counted else None,
            "refused": any(item.stopped == "refused" for item in languages),
            "languages": [
                CorpusUpdateLanguage(
                    source_language=item.source_language,
                    downloaded=item.downloaded,
                    videos=item.videos if counted else None,
                    stopped=item.stopped or (None if item.complete else "failed"),
                )
                for item in languages
            ],
            "target_videos": operation.target_videos or (languages[0].target if counted else None),
            "acquisition_limit": operation.acquisition_limit,
            "error": error,
        }
    )


class CorpusIndexer(Protocol):
    """What an operation runs: `Indexer`, or a stand-in for it."""

    def update_once(self) -> UpdateSummary: ...

    def reindex(self) -> dict[str, Any]: ...


class CorpusOperations:
    def __init__(
        self, settings: Settings, *, indexer: Callable[[Settings], CorpusIndexer] = Indexer
    ) -> None:
        self.settings = settings
        self.indexer = indexer
        self.path = settings.data_dir / "reports" / "corpus-operations.json"
        self.updates_path = settings.data_dir / "reports" / "corpus-updates.json"
        self._lock = threading.Lock()
        self._task: asyncio.Task[None] | None = None
        self._recover()

    # ── the record ───────────────────────────────────────────────────────────

    def _read(self, path: Path | None = None) -> list[dict[str, Any]]:
        try:
            value = json.loads((path or self.path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []

    def _write(self, records: list[dict[str, Any]], path: Path | None = None) -> None:
        target = path or self.path
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        temporary.replace(target)

    def _remember(self, *ended: dict[str, Any]) -> None:
        """Add updates that have ended, newest first, to the year's history."""
        oldest = datetime.now(UTC) - UPDATES_KEPT
        records = [
            _record_of(CorpusOperation.model_validate(item)).model_dump(mode="json")
            for item in ended
            if item.get("operation") == "update" and item.get("status") not in ACTIVE
        ]
        kept = [
            item
            for item in [*records, *self._read(self.updates_path)]
            if datetime.fromisoformat(item["completed_at"]) >= oldest
        ]
        self._write(kept, self.updates_path)

    def _update(self, operation_id: str, **changes: Any) -> CorpusOperation:
        with self._lock:
            records = self._read()
            for record in records:
                if record["operation_id"] == operation_id:
                    record.update(changes)
                    self._write(records)
                    if record["status"] not in ACTIVE:
                        self._remember(record)
                    return CorpusOperation.model_validate(record)
        raise KeyError(operation_id)

    def _recover(self) -> None:
        with self._lock:
            records = self._read()
            interrupted = []
            for record in records:
                if record.get("status") in ACTIVE:
                    record.update(
                        status="interrupted",
                        error="The service stopped before this operation ended.",
                        completed_at=_now(),
                    )
                    interrupted.append(record)
            if interrupted:
                self._write(records)
            if not self.updates_path.exists():
                # The history begins with the updates that are still recorded in full.
                self._remember(*records)
            elif interrupted:
                self._remember(*interrupted)

    # ── reading ──────────────────────────────────────────────────────────────

    def get(self, operation_id: str) -> CorpusOperation:
        for record in self._read():
            if record.get("operation_id") == operation_id:
                return CorpusOperation.model_validate(record)
        raise KeyError(operation_id)

    def list(self, limit: int = 20) -> list[CorpusOperation]:
        return [CorpusOperation.model_validate(item) for item in self._read()[:limit]]

    def active(self) -> CorpusOperation | None:
        return next((item for item in self.list(HISTORY_LIMIT) if item.status in ACTIVE), None)

    def updates(self) -> CorpusUpdates:
        return CorpusUpdates(
            target_videos=self.settings.target_videos,
            acquisition_limit=self.settings.acquisition_limit,
            updates=[CorpusUpdate.model_validate(item) for item in self._read(self.updates_path)],
        )

    # ── starting ─────────────────────────────────────────────────────────────

    async def start(
        self,
        operation: CorpusOperationKind,
        *,
        target_videos: int | None = None,
        acquisition_limit: int | None = None,
    ) -> tuple[CorpusOperation, bool]:
        """Start an operation, or return the active one. The flag says whether this started it.

        The two numbers count for the update this starts, in place of the service's own.
        """
        settings = self.settings
        if operation == "update":
            settings = settings.with_overrides(
                target_videos=target_videos or settings.target_videos,
                acquisition_limit=acquisition_limit or settings.acquisition_limit,
            )
        with self._lock:
            current = next((item for item in self._read() if item.get("status") in ACTIVE), None)
            if current is not None:
                return CorpusOperation.model_validate(current), False
            record = CorpusOperation(
                operation_id=str(uuid.uuid4()),
                operation=operation,
                status="queued",
                target_videos=settings.target_videos if operation == "update" else None,
                acquisition_limit=settings.acquisition_limit if operation == "update" else None,
                created_at=_now(),
            )
            self._write([record.model_dump(mode="json"), *self._read()][:HISTORY_LIMIT])
        self._task = asyncio.create_task(self._run(record.operation_id, operation, settings))
        return record, True

    async def _run(
        self, operation_id: str, operation: CorpusOperationKind, settings: Settings
    ) -> None:
        self._update(operation_id, status="running", started_at=_now())
        indexer = self.indexer(settings)
        try:
            if operation == "reindex":
                report = await asyncio.to_thread(indexer.reindex)
                self._update(
                    operation_id,
                    status="completed",
                    successful=True,
                    index=report,
                    completed_at=_now(),
                )
            else:
                summary = await asyncio.to_thread(indexer.update_once)
                self._update(
                    operation_id,
                    status="completed",
                    successful=summary.successful,
                    summary=summary.model_dump(mode="json"),
                    completed_at=_now(),
                )
        except Exception as error:  # noqa: BLE001 - recorded on the operation, which is its report
            self._update(
                operation_id,
                status="failed",
                successful=False,
                error=str(error),
                completed_at=_now(),
            )

    async def wait(self) -> None:
        """For tests and shutdown: the operation this process started, to its end."""
        if self._task is not None:
            await asyncio.shield(self._task)

    async def aclose(self) -> None:
        # A thread cannot be interrupted. The operation keeps its lock until it ends; if the process
        # ends first, the next start records it as interrupted.
        self._task = None
