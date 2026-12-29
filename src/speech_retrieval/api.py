from __future__ import annotations

import hmac
import ipaddress
import json
import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Query, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from ._version import __version__
from .analysis import InvalidAnalysisError, UnsupportedAnalysisError
from .audio import audio_cache_status
from .catalogue import CatalogueError, canonical_language, load_catalogue_directory
from .channels import (
    ChannelConflictError,
    ChannelNotFoundError,
    ChannelRepository,
    ChannelRepositoryError,
)
from .contracts import (
    ChannelCreate,
    ChannelRecord,
    ChannelRemoval,
    ChannelUpdate,
    Clip,
    CorpusOperation,
    CorpusOperationRequest,
    CorpusStatistics,
    CorpusStatus,
    CorpusUpdates,
    ErrorResponse,
    SearchResponse,
    SuggestionsResponse,
    TranslationBatch,
    TranslationBatchRequest,
    TranslationJob,
    TranslationRequest,
)
from .operations import CorpusOperations
from .search import Corpus, IncompatibleIndexError, SearchError, sentence_model_status
from .service import CorpusBusyError, Indexer
from .settings import Settings
from .translations import TranslationProvider, TranslationService, WordAlignmentProvider

logger = logging.getLogger("speech_retrieval.api")

ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    400: {"model": ErrorResponse, "description": "Bad Request"},
    401: {"model": ErrorResponse, "description": "Unauthorized"},
    404: {"model": ErrorResponse, "description": "Not Found"},
    409: {"model": ErrorResponse, "description": "Conflict"},
    413: {"model": ErrorResponse, "description": "Content Too Large"},
    422: {"model": ErrorResponse, "description": "Unprocessable Content"},
    503: {"model": ErrorResponse, "description": "Service Unavailable"},
}


class ServiceError(Exception):
    def __init__(self, status: int, code: str, message: str, details: Any = None):
        self.status = status
        self.code = code
        self.message = message
        self.details = details


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", str(uuid.uuid4()))


def _error(request: Request, error: ServiceError) -> JSONResponse:
    body: dict[str, Any] = {
        "error": {"code": error.code, "message": error.message},
        "request_id": _request_id(request),
    }
    if error.details is not None:
        body["error"]["details"] = error.details
    headers = {"X-Request-ID": body["request_id"]}
    if error.status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    return JSONResponse(body, status_code=error.status, headers=headers)


def _is_loopback(host: str) -> bool:
    if host.casefold() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def create_app(
    settings: Settings,
    *,
    translation_provider: TranslationProvider | None = None,
    alignment_provider: WordAlignmentProvider | None = None,
) -> FastAPI:
    if (
        settings.enable_channel_mutations
        and not settings.operator_token
        and not _is_loopback(settings.host)
    ):
        raise ValueError("non-loopback channel management requires an operator token")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.corpus = Corpus(settings)
        app.state.channels = ChannelRepository(settings.catalogue_dir)
        app.state.translations = TranslationService.configured(
            settings, app.state.corpus, translation_provider, alignment_provider
        )
        app.state.operations = CorpusOperations(settings)
        try:
            yield
        finally:
            await app.state.operations.aclose()
            await app.state.translations.aclose()
            app.state.corpus.close()

    app = FastAPI(
        title="Spoken Usage Retrieval API",
        version=__version__,
        lifespan=lifespan,
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/v1/docs",
        redoc_url=None,
        responses=ERROR_RESPONSES,
    )
    app.state.settings = settings
    bearer = HTTPBearer(auto_error=False)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        supplied = request.headers.get("X-Request-ID", "")
        request.state.request_id = (
            supplied if supplied.isascii() and 1 <= len(supplied) <= 128 else str(uuid.uuid4())
        )
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > settings.max_json_body_bytes:
                    return _error(
                        request,
                        ServiceError(413, "payload_too_large", "Request body is too large"),
                    )
            except ValueError:
                return _error(
                    request,
                    ServiceError(400, "invalid_content_length", "Invalid Content-Length header"),
                )
        if request.method in {"POST", "PATCH"} and "application/json" in request.headers.get(
            "content-type", ""
        ):
            body = await request.body()
            if len(body) > settings.max_json_body_bytes:
                return _error(
                    request,
                    ServiceError(413, "payload_too_large", "Request body is too large"),
                )
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        logger.info(
            json.dumps(
                {
                    "event": "request_complete",
                    "request_id": request.state.request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
                }
            )
        )
        return response

    @app.exception_handler(ServiceError)
    async def service_error(request: Request, error: ServiceError) -> JSONResponse:
        return _error(request, error)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
        return _error(
            request,
            ServiceError(
                422,
                "validation_error",
                "Request validation failed",
                jsonable_encoder(error.errors()),
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, error: StarletteHTTPException) -> JSONResponse:
        message = str(error.detail) if error.detail else "HTTP request failed"
        return _error(request, ServiceError(error.status_code, "http_error", message))

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, _error_value: Exception) -> JSONResponse:
        logger.exception("Unhandled service error", extra={"request_id": _request_id(request)})
        return _error(request, ServiceError(500, "internal_error", "Unexpected service error"))

    def corpus(request: Request) -> Corpus:
        return request.app.state.corpus

    def channels(request: Request) -> ChannelRepository:
        return request.app.state.channels

    def translations(request: Request) -> TranslationService:
        return request.app.state.translations

    def operations(request: Request) -> CorpusOperations:
        return request.app.state.operations

    def management(
        credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    ) -> None:
        if not settings.enable_channel_mutations:
            raise ServiceError(404, "management_disabled", "Channel management is disabled")
        if settings.operator_token:
            valid = credentials is not None and hmac.compare_digest(
                credentials.credentials, settings.operator_token
            )
            if not valid:
                raise ServiceError(401, "invalid_operator_token", "Valid operator token required")

    def translate_domain_error(error: Exception) -> ServiceError:
        if isinstance(error, UnsupportedAnalysisError):
            return ServiceError(400, "unsupported_analysis", str(error))
        if isinstance(error, (SearchError, CatalogueError, ChannelRepositoryError, ValueError)):
            return ServiceError(400, "invalid_request", str(error))
        if isinstance(error, (FileNotFoundError, IncompatibleIndexError, InvalidAnalysisError)):
            return ServiceError(503, "corpus_unavailable", str(error))
        return ServiceError(500, "internal_error", "Unexpected service error")

    @app.get(
        "/api/v1/search",
        response_model=SearchResponse,
    )
    def search(
        language: str = Query(examples=["es"]),
        q: str = Query(min_length=1, max_length=settings.max_query_length, examples=["la verdad"]),
        match_mode: str = "auto",
        order: str = "ranked",
        limit: int = Query(20, ge=1, le=settings.max_search_limit),
        seed: int | None = None,
        variety: str | None = Query(
            None,
            description="Regional variety whose speakers rank first, naming a country.",
            examples=["es-MX"],
        ),
        variety_mode: str = Query(
            "prefer",
            description="`prefer` ranks the variety first; `only` leaves other varieties out.",
        ),
        explain: bool = Query(False, description="Say for every result what its score is made of."),
        value: Corpus = Depends(corpus),
    ) -> SearchResponse:
        try:
            return value.search(
                q,
                source_language=language,
                match_mode=match_mode,
                order=order,
                limit=limit,
                seed=seed,
                variety=variety,
                variety_mode=variety_mode,
                explain=explain,
            )
        except Exception as error:
            raise translate_domain_error(error) from error

    @app.get("/api/v1/suggestions", response_model=SuggestionsResponse)
    def suggestions(
        language: str = Query(examples=["es"]),
        limit: int = Query(12, ge=1, le=settings.max_suggestion_limit),
        value: Corpus = Depends(corpus),
    ) -> SuggestionsResponse:
        try:
            source_language = canonical_language(language)
            return SuggestionsResponse(
                source_language=source_language,
                suggestions=value.suggestions(source_language=source_language, limit=limit),
            )
        except Exception as error:
            raise translate_domain_error(error) from error

    @app.get("/api/v1/clips", response_model=Clip)
    def clip_at(
        video_url: str = Query(
            min_length=1, max_length=500, description="The `video.url` that came with the clip."
        ),
        start: float = Query(ge=0, description="Where the clip started, in seconds."),
        end: float = Query(gt=0, description="Where it ended. Both may be rounded outwards."),
        text: str = Query(
            "",
            max_length=2000,
            description="Its text, which finds the exact first and last word. Not found if most of "
            "it is not said there. Without it, the clip is whatever is said between the times.",
        ),
        value: Corpus = Depends(corpus),
    ) -> Clip:
        """A clip saved earlier, by its place in the video, for when its ID is not known any more."""
        try:
            return value.clip_at(video_url=video_url, start=start, end=end, text=text)
        except KeyError as error:
            raise ServiceError(404, "clip_not_found", "The clip was not found there") from error
        except Exception as error:
            raise translate_domain_error(error) from error

    @app.get("/api/v1/clips/{segment_id}", response_model=Clip)
    def clip(segment_id: str, value: Corpus = Depends(corpus)) -> Clip:
        try:
            return value.clip(segment_id)
        except KeyError as error:
            raise ServiceError(404, "segment_not_found", "Segment was not found") from error
        except Exception as error:
            raise translate_domain_error(error) from error

    @app.post(
        "/api/v1/clips/{segment_id}/translations",
        response_model=TranslationJob,
        status_code=202,
    )
    async def request_translation(
        segment_id: str,
        body: TranslationRequest,
        service: TranslationService = Depends(translations),
    ) -> TranslationJob:
        try:
            return await service.request(
                segment_id,
                body.target_language,
                retry_failed=body.retry_failed,
                target_text=body.target_text,
            )
        except KeyError as error:
            raise ServiceError(404, "segment_not_found", "Segment was not found") from error
        except Exception as error:
            raise translate_domain_error(error) from error

    @app.get("/api/v1/translations/{job_id}", response_model=TranslationJob)
    def translation_job(
        job_id: str, service: TranslationService = Depends(translations)
    ) -> TranslationJob:
        try:
            return service.job(job_id)
        except KeyError as error:
            raise ServiceError(
                404, "translation_job_not_found", "Translation job was not found"
            ) from error

    @app.delete("/api/v1/translations/{job_id}", response_model=TranslationJob)
    async def cancel_translation(
        job_id: str, service: TranslationService = Depends(translations)
    ) -> TranslationJob:
        try:
            return await service.cancel(job_id)
        except KeyError as error:
            raise ServiceError(
                404, "translation_job_not_found", "Translation job was not found"
            ) from error

    @app.post(
        "/api/v1/translation-batches",
        response_model=TranslationBatch,
        status_code=202,
    )
    async def create_translation_batch(
        body: TranslationBatchRequest,
        service: TranslationService = Depends(translations),
    ) -> TranslationBatch:
        try:
            return await service.create_batch(
                body.segment_ids, body.target_language, retry_failed=body.retry_failed
            )
        except KeyError as error:
            raise ServiceError(
                404, "segment_not_found", f"Segment was not found: {error.args[0]}"
            ) from error
        except Exception as error:
            raise translate_domain_error(error) from error

    @app.get("/api/v1/translation-batches/{batch_id}", response_model=TranslationBatch)
    def translation_batch(
        batch_id: str, service: TranslationService = Depends(translations)
    ) -> TranslationBatch:
        try:
            return service.batch(batch_id)
        except KeyError as error:
            raise ServiceError(
                404, "translation_batch_not_found", "Translation batch was not found"
            ) from error

    @app.delete("/api/v1/translation-batches/{batch_id}", response_model=TranslationBatch)
    async def cancel_translation_batch(
        batch_id: str, service: TranslationService = Depends(translations)
    ) -> TranslationBatch:
        try:
            return await service.cancel_batch(batch_id)
        except KeyError as error:
            raise ServiceError(
                404, "translation_batch_not_found", "Translation batch was not found"
            ) from error

    @app.get("/api/v1/channels", response_model=list[ChannelRecord])
    def list_channels(
        language: str | None = None,
        repository: ChannelRepository = Depends(channels),
    ) -> list[ChannelRecord]:
        try:
            return repository.list(language)
        except Exception as error:
            raise translate_domain_error(error) from error

    @app.post("/api/v1/channels", response_model=ChannelRecord, status_code=201)
    def add_channel(
        body: ChannelCreate,
        _allowed: None = Depends(management),
        repository: ChannelRepository = Depends(channels),
    ) -> ChannelRecord:
        """Add a channel to a language's catalogue.

        A language with no catalogue yet gets a new one, holding a single section whose ID and name
        are `section_id`. For a language that has a catalogue, `section_id` must name an existing
        section, or the response is 404 `catalogue_not_found`.
        """
        try:
            return repository.add(body)
        except ChannelConflictError as error:
            raise ServiceError(409, "channel_conflict", str(error)) from error
        except ChannelNotFoundError as error:
            raise ServiceError(404, "catalogue_not_found", str(error)) from error
        except Exception as error:
            raise translate_domain_error(error) from error

    @app.patch("/api/v1/channels/{language}/{channel_id}", response_model=ChannelRecord)
    def update_channel(
        language: str,
        channel_id: str,
        body: ChannelUpdate,
        _allowed: None = Depends(management),
        repository: ChannelRepository = Depends(channels),
    ) -> ChannelRecord:
        try:
            return repository.update(language, channel_id, body)
        except ChannelNotFoundError as error:
            raise ServiceError(404, "channel_not_found", str(error)) from error
        except Exception as error:
            raise translate_domain_error(error) from error

    @app.delete("/api/v1/channels/{language}/{channel_id}", response_model=ChannelRemoval)
    def remove_channel(
        language: str,
        channel_id: str,
        _allowed: None = Depends(management),
        repository: ChannelRepository = Depends(channels),
    ) -> ChannelRemoval:
        """Remove a channel and delete its downloaded captions and audio.

        Its clips leave search at the next update or reindex. While one of those is running the
        response is 409 `corpus_busy`, and nothing is removed.
        """
        try:
            return Indexer(settings).remove_channel(repository, language, channel_id)
        except ChannelNotFoundError as error:
            raise ServiceError(404, "channel_not_found", str(error)) from error
        except CorpusBusyError as error:
            raise ServiceError(
                409,
                "corpus_busy",
                "The corpus is being updated. Remove the channel when the update has finished.",
            ) from error
        except OSError as error:
            raise ServiceError(
                500,
                "channel_files_not_deleted",
                f"The channel's files could not be deleted: {error.strerror or error}",
            ) from error
        except Exception as error:
            raise translate_domain_error(error) from error

    def set_channel_enabled(
        language: str,
        channel_id: str,
        enabled: bool,
        repository: ChannelRepository,
    ) -> ChannelRecord:
        try:
            return repository.set_enabled(language, channel_id, enabled)
        except ChannelNotFoundError as error:
            raise ServiceError(404, "channel_not_found", str(error)) from error
        except Exception as error:
            raise translate_domain_error(error) from error

    @app.post("/api/v1/channels/{language}/{channel_id}/enable", response_model=ChannelRecord)
    def enable_channel(
        language: str,
        channel_id: str,
        _allowed: None = Depends(management),
        repository: ChannelRepository = Depends(channels),
    ) -> ChannelRecord:
        return set_channel_enabled(language, channel_id, True, repository)

    @app.post("/api/v1/channels/{language}/{channel_id}/disable", response_model=ChannelRecord)
    def disable_channel(
        language: str,
        channel_id: str,
        _allowed: None = Depends(management),
        repository: ChannelRepository = Depends(channels),
    ) -> ChannelRecord:
        return set_channel_enabled(language, channel_id, False, repository)

    @app.post(
        "/api/v1/corpus/operations",
        response_model=CorpusOperation,
        status_code=202,
        responses={200: {"model": CorpusOperation, "description": "Already active"}},
    )
    async def start_corpus_operation(
        body: CorpusOperationRequest,
        response: Response,
        _allowed: None = Depends(management),
        service: CorpusOperations = Depends(operations),
    ) -> CorpusOperation:
        """Start an update or a rebuild of the index, or return the one already active.

        The same work as `update --once` and `reindex`, run by the serving process. Follow it with
        `GET /api/v1/corpus/operations/{operation_id}`; the corpus keeps answering throughout.
        `target_videos` and `acquisition_limit` count for the update they start: an update that is
        already running goes on with its own.
        """
        operation, started = await service.start(
            body.operation,
            target_videos=body.target_videos,
            acquisition_limit=body.acquisition_limit,
        )
        if not started:
            response.status_code = 200
        return operation

    @app.get("/api/v1/corpus/operations", response_model=list[CorpusOperation])
    def list_corpus_operations(
        limit: int = Query(20, ge=1, le=50),
        _allowed: None = Depends(management),
        service: CorpusOperations = Depends(operations),
    ) -> list[CorpusOperation]:
        return service.list(limit)

    @app.get("/api/v1/corpus/updates", response_model=CorpusUpdates)
    def list_corpus_updates(
        _allowed: None = Depends(management),
        service: CorpusOperations = Depends(operations),
    ) -> CorpusUpdates:
        """What each update of the last year brought, one small record each."""
        return service.updates()

    @app.get("/api/v1/corpus/operations/{operation_id}", response_model=CorpusOperation)
    def get_corpus_operation(
        operation_id: str,
        _allowed: None = Depends(management),
        service: CorpusOperations = Depends(operations),
    ) -> CorpusOperation:
        try:
            return service.get(operation_id)
        except KeyError as error:
            raise ServiceError(
                404, "corpus_operation_not_found", "Corpus operation was not found"
            ) from error

    @app.get("/api/v1/statistics", response_model=CorpusStatistics)
    def statistics(
        value: Corpus = Depends(corpus), service: TranslationService = Depends(translations)
    ) -> CorpusStatistics:
        try:
            return value.statistics().model_copy(
                update={"translation_cache": service.status().cache}
            )
        except Exception as error:
            raise translate_domain_error(error) from error

    @app.get("/api/v1/status", response_model=CorpusStatus)
    def status(
        value: Corpus = Depends(corpus), service: TranslationService = Depends(translations)
    ) -> CorpusStatus:
        try:
            value.check_ready(load=False)
            return value.status().model_copy(update={"translation": service.status()})
        except Exception as error:
            try:
                catalogues = load_catalogue_directory(settings.catalogue_dir)
            except Exception:
                catalogues = ()
            return CorpusStatus(
                ready=False,
                error=str(error),
                package_version=__version__,
                database_schema_version=None,
                built_at=None,
                max_ngram=None,
                analyzer_selection=None,
                analyzer_id=None,
                configured_languages=sorted(item.language for item in catalogues),
                enabled_languages=sorted(
                    item.language for item in catalogues if item.enabled_channels
                ),
                indexed_languages=[],
                languages=[],
                videos=0,
                segments=0,
                occurrences=0,
                caption_kinds={},
                channel_mutations_enabled=settings.enable_channel_mutations,
                translation=service.status(),
                audio=audio_cache_status(settings.data_dir, enabled=settings.with_audio),
                sentence_model=sentence_model_status(settings),
            )

    @app.get("/api/v1/health/live")
    def live() -> dict[str, Any]:
        return {"status": "live", "package_version": __version__}

    @app.get("/api/v1/health/ready")
    def ready(value: Corpus = Depends(corpus)) -> dict[str, Any]:
        try:
            value.check_ready()
            result = value.status()
            return {"status": "ready", "built_at": result.built_at}
        except Exception as error:
            raise ServiceError(503, "not_ready", str(error)) from error

    if settings.web_dist is not None:
        dist = settings.web_dist.resolve()
        assets = dist / "assets"
        if assets.exists():
            app.mount("/assets", StaticFiles(directory=assets), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def frontend(full_path: str) -> FileResponse:
            target = (dist / full_path).resolve()
            if full_path and target.is_relative_to(dist) and target.is_file():
                return FileResponse(target)
            index = dist / "index.html"
            if not index.exists():
                raise ServiceError(404, "frontend_not_found", "Frontend build not found")
            return FileResponse(index)

    return app
