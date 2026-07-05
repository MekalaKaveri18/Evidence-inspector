from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse, StreamingResponse
from sqlmodel import Session

from app.api.dependencies import session_dependency
from app.core.config import get_settings
from app.core.database import engine
from app.core.logging import logger
from app.models.entities import ReportBundle, SourceDocument, utc_now
from app.schemas.api import (
    AnalyzeRequest,
    AnalyzeResponse,
    DebugResponse,
    EvaluationResponse,
    ProgressResponse,
    UploadResponse,
)
from app.services.pipeline import EvidenceValidationPipeline, build_report_response, sha256_for_file

router = APIRouter(tags=["reports"])
settings = get_settings()


def _persist_upload(file: UploadFile, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("wb") as target:
        shutil.copyfileobj(file.file, target)


def _allowed_upload(file: UploadFile) -> bool:
    return Path(file.filename or "").suffix.lower() in {".pdf", ".txt", ".md"}


def run_analysis_job(bundle_id: str, use_mock: bool | None, force_reanalyze: bool) -> None:
    from sqlmodel import Session

    with Session(engine) as session:
        bundle = session.get(ReportBundle, bundle_id)
        if not bundle:
            logger.error("Bundle %s disappeared before analysis could begin.", bundle_id)
            return

        bundle.status = "processing"
        bundle.updated_at = utc_now()
        session.add(bundle)
        session.commit()

        try:
            pipeline = EvidenceValidationPipeline(
                session,
                settings,
                use_mock=(use_mock if use_mock is not None else not settings.openai_api_key),
            )
            pipeline.run(bundle_id, force_reanalyze=force_reanalyze)
        except Exception as exc:  # pragma: no cover - exercised during manual flows
            logger.exception("Analysis failed for bundle %s", bundle_id)
            bundle = session.get(ReportBundle, bundle_id)
            if bundle:
                debug_json = dict(bundle.debug_json or {})
                debug_json["error"] = str(exc)
                bundle.debug_json = debug_json
                bundle.status = "failed"
                bundle.updated_at = utc_now()
                bundle.error_message = str(exc)
                session.add(bundle)
                session.commit()


@router.post("/upload", response_model=UploadResponse, status_code=status.HTTP_201_CREATED)
def upload_documents(
    patent_file: UploadFile = File(...),
    product_file: UploadFile = File(...),
    session: Session = Depends(session_dependency),
) -> UploadResponse:
    if not _allowed_upload(patent_file) or not _allowed_upload(product_file):
        raise HTTPException(status_code=400, detail="Only PDF, TXT, and MD uploads are supported in this MVP.")

    bundle = ReportBundle(status="uploaded")
    session.add(bundle)
    session.commit()
    session.refresh(bundle)

    bundle_dir = settings.upload_root / bundle.id
    bundle_dir.mkdir(parents=True, exist_ok=True)

    patent_destination = bundle_dir / f"patent{Path(patent_file.filename or '').suffix.lower() or '.pdf'}"
    product_destination = bundle_dir / f"product{Path(product_file.filename or '').suffix.lower() or '.pdf'}"
    _persist_upload(patent_file, patent_destination)
    _persist_upload(product_file, product_destination)

    patent_doc = SourceDocument(
        bundle_id=bundle.id,
        document_type="patent",
        file_name=patent_file.filename or patent_destination.name,
        mime_type=patent_file.content_type or "application/octet-stream",
        file_path=str(patent_destination),
        checksum=sha256_for_file(patent_destination),
    )
    product_doc = SourceDocument(
        bundle_id=bundle.id,
        document_type="product",
        file_name=product_file.filename or product_destination.name,
        mime_type=product_file.content_type or "application/octet-stream",
        file_path=str(product_destination),
        checksum=sha256_for_file(product_destination),
    )
    session.add(patent_doc)
    session.add(product_doc)
    session.commit()
    session.refresh(patent_doc)
    session.refresh(product_doc)

    return UploadResponse(
        bundle_id=bundle.id,
        status=bundle.status,
        documents=[
            {
                "id": patent_doc.id,
                "document_type": patent_doc.document_type,
                "file_name": patent_doc.file_name,
                "mime_type": patent_doc.mime_type,
                "page_count": patent_doc.page_count,
                "download_url": f"/documents/{patent_doc.id}/file",
                "metadata": patent_doc.metadata_json or {},
            },
            {
                "id": product_doc.id,
                "document_type": product_doc.document_type,
                "file_name": product_doc.file_name,
                "mime_type": product_doc.mime_type,
                "page_count": product_doc.page_count,
                "download_url": f"/documents/{product_doc.id}/file",
                "metadata": product_doc.metadata_json or {},
            },
        ],
    )


@router.post("/analyze", response_model=AnalyzeResponse, status_code=status.HTTP_202_ACCEPTED)
def analyze_bundle(
    payload: AnalyzeRequest,
    background_tasks: BackgroundTasks,
    session: Session = Depends(session_dependency),
) -> AnalyzeResponse:
    bundle = session.get(ReportBundle, payload.bundle_id)
    if not bundle:
        raise HTTPException(status_code=404, detail="Bundle not found.")

    if payload.use_mock is False and not settings.openai_api_key and not settings.allow_mock_analysis:
        raise HTTPException(status_code=400, detail="OPENAI_API_KEY is required when mock analysis is disabled.")

    bundle.status = "queued"
    bundle.updated_at = utc_now()
    bundle.error_message = None
    session.add(bundle)
    session.commit()

    background_tasks.add_task(
        run_analysis_job,
        payload.bundle_id,
        payload.use_mock,
        payload.force_reanalyze,
    )
    return AnalyzeResponse(
        bundle_id=payload.bundle_id,
        status="queued",
        message="Analysis has been queued. Subscribe to the report events stream or poll the report endpoints for progress.",
    )


@router.get("/report/{bundle_id}")
def get_report(bundle_id: str, session: Session = Depends(session_dependency)):
    try:
        return build_report_response(session, bundle_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/report/{bundle_id}/review-queue")
def get_review_queue(bundle_id: str, session: Session = Depends(session_dependency)):
    report = get_report(bundle_id, session)
    return {"bundle_id": bundle_id, "items": report.review_queue}


@router.get("/report/{bundle_id}/validation")
def get_validation(bundle_id: str, session: Session = Depends(session_dependency)):
    report = get_report(bundle_id, session)
    return {"bundle_id": bundle_id, "statements": report.statements}


@router.get("/report/{bundle_id}/metrics")
def get_metrics(bundle_id: str, session: Session = Depends(session_dependency)):
    report = get_report(bundle_id, session)
    return {"bundle_id": bundle_id, "metrics": report.metrics}


@router.get("/report/{bundle_id}/progress", response_model=ProgressResponse)
def get_progress(bundle_id: str, session: Session = Depends(session_dependency)) -> ProgressResponse:
    report = get_report(bundle_id, session)
    return report.progress


@router.get("/report/{bundle_id}/evaluation", response_model=EvaluationResponse)
def get_evaluation(bundle_id: str, session: Session = Depends(session_dependency)) -> EvaluationResponse:
    report = get_report(bundle_id, session)
    return report.evaluation


@router.get("/report/{bundle_id}/events")
async def get_report_events(bundle_id: str):
    with Session(engine) as session:
        bundle = session.get(ReportBundle, bundle_id)
        if not bundle:
            raise HTTPException(status_code=404, detail="Bundle not found.")

    async def event_stream():
        while True:
            with Session(engine) as stream_session:
                report = build_report_response(stream_session, bundle_id)
                payload = json.dumps(
                    {
                        "bundle_id": bundle_id,
                        "status": report.status,
                        "updated_at": report.updated_at.isoformat(),
                        "progress": report.progress.model_dump(mode="json"),
                    }
                )
                yield f"data: {payload}\n\n"
                if report.status in {"completed", "failed"}:
                    break
            await asyncio.sleep(1.5)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/debug/{bundle_id}", response_model=DebugResponse)
def get_debug(bundle_id: str, session: Session = Depends(session_dependency)) -> DebugResponse:
    bundle = session.get(ReportBundle, bundle_id)
    if not bundle:
        raise HTTPException(status_code=404, detail="Bundle not found.")
    return DebugResponse(bundle_id=bundle_id, data=bundle.debug_json or {})


@router.get("/report/{bundle_id}/export")
def export_report(bundle_id: str, session: Session = Depends(session_dependency)):
    bundle = session.get(ReportBundle, bundle_id)
    if not bundle:
        raise HTTPException(status_code=404, detail="Bundle not found.")
    if bundle.status != "completed":
        raise HTTPException(status_code=409, detail="Report export is only available after analysis completes.")

    pipeline = EvidenceValidationPipeline(session, settings)
    export_path = pipeline.export(bundle_id)
    return FileResponse(
        export_path,
        media_type="application/pdf",
        filename=export_path.name,
    )


@router.get("/documents/{document_id}/file")
def download_document(document_id: str, session: Session = Depends(session_dependency)):
    document = session.get(SourceDocument, document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found.")

    path = Path(document.file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Stored file is missing.")

    return FileResponse(path, media_type=document.mime_type, filename=document.file_name)
