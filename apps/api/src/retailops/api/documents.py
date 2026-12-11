"""Document ingestion/listing endpoints (admin ingest; scoped active listing)."""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from retailops.api.dependencies import get_principal, get_session
from retailops.api.problems import ApiProblem
from retailops.application.principal import Principal
from retailops.infrastructure.app_models import (
    ChunkRow,
    DocumentRevisionRow,
    DocumentRow,
)
from retailops.rag.ingestion import IngestionService, default_profile
from retailops.rag.parser import InvalidDocumentError

router = APIRouter(tags=["documents"])


class DocumentMetadata(BaseModel):
    document_id: str
    policy_key: str
    title: str
    language: str
    revision: int
    status: str
    regions: list[str]
    roles: list[str]
    chunk_count: int


class IngestResponse(BaseModel):
    document_id: str
    revision: int
    status: str
    chunk_count: int
    deduplicated: bool
    content_sha256: str


def _service(request: Request) -> IngestionService:
    from retailops.providers.factory import get_embedding_provider

    settings = request.app.state.settings
    factory = request.app.state.session_factory
    if factory is None:
        raise ApiProblem(
            503,
            "DATABASE_NOT_CONFIGURED",
            "Database Not Configured",
            "RETAILOPS_DATABASE_URL is not configured",
        )
    return IngestionService(
        factory,
        embedding_provider=get_embedding_provider(settings),
        profile=default_profile(settings),
    )


@router.post("/documents", response_model=IngestResponse, status_code=202)
async def ingest_document(
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
    file: Annotated[UploadFile, File()],
    document_id: Annotated[str, Form()],
    policy_key: Annotated[str, Form()],
    revision: Annotated[int, Form()],
    title: Annotated[str, Form()],
    language: Annotated[str, Form()] = "en",
    regions: Annotated[str, Form()] = "IST,ANK",
    roles: Annotated[str, Form()] = "analyst,manager,admin",
    activate: Annotated[bool, Form()] = False,
) -> IngestResponse:
    if principal.role != "admin":
        raise ApiProblem(
            403,
            "FORBIDDEN_SCOPE",
            "Forbidden Scope",
            "only admin may ingest policy documents",
        )
    content = await file.read()
    service = _service(request)
    try:
        result = service.ingest(
            principal,
            document_id=document_id,
            policy_key=policy_key,
            revision=revision,
            content=content,
            title=title,
            language=language,
            regions=[r.strip() for r in regions.split(",") if r.strip()],
            roles=[r.strip() for r in roles.split(",") if r.strip()],
            activate=activate,
        )
    except InvalidDocumentError as exc:
        raise ApiProblem(422, "VALIDATION_ERROR", "Validation Error", str(exc)) from exc
    except PermissionError as exc:
        raise ApiProblem(403, "FORBIDDEN_SCOPE", "Forbidden Scope", str(exc)) from exc
    return IngestResponse(**asdict(result))


@router.get("/documents", response_model=list[DocumentMetadata])
def list_documents(
    principal: Annotated[Principal, Depends(get_principal)],
    session: Annotated[Session, Depends(get_session)],
) -> list[DocumentMetadata]:
    rows = session.execute(
        select(DocumentRevisionRow, DocumentRow)
        .join(DocumentRow, DocumentRow.document_id == DocumentRevisionRow.document_id)
        .where(DocumentRevisionRow.status == "ACTIVE")
        .order_by(DocumentRow.policy_key)
    ).all()
    out: list[DocumentMetadata] = []
    for revision_row, document in rows:
        regions = list(revision_row.regions)
        roles = list(revision_row.roles)
        if not principal.is_admin:
            if not (set(regions) & set(principal.regions)):
                continue
            if principal.role not in roles:
                continue
        chunk_count = int(
            session.scalar(
                select(func.count())
                .select_from(ChunkRow)
                .where(
                    ChunkRow.document_id == revision_row.document_id,
                    ChunkRow.revision == revision_row.revision,
                )
            )
            or 0
        )
        out.append(
            DocumentMetadata(
                document_id=document.document_id,
                policy_key=document.policy_key,
                title=document.title,
                language=document.language,
                revision=revision_row.revision,
                status=revision_row.status,
                regions=regions,
                roles=roles,
                chunk_count=chunk_count,
            )
        )
    return out
