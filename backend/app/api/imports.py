"""Bank statement CSV preview, column mapping import, history, and error report download."""

import json
from pathlib import Path
from typing import List

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_write_access
from app.core.config import get_settings
from app.database.session import get_db
from app.models.intelligence import ImportJob, ImportRecord
from app.models.user import User
from app.schemas.planning import ImportJobResponse
from app.services.import_export_service import (
    export_import_errors_csv,
    preview_csv_bytes,
    process_csv_import,
)

router = APIRouter(prefix="/imports", tags=["CSV Imports"])


def _validate_csv_upload(file: UploadFile, content: bytes) -> None:
    ext = Path(file.filename or "").suffix.lower()
    if ext != ".csv":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only .csv files are accepted")
    max_bytes = get_settings().MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(content) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded CSV file is empty")
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"CSV exceeds maximum size of {get_settings().MAX_UPLOAD_SIZE_MB} MB",
        )


@router.post("/preview")
async def preview_csv(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    content = await file.read()
    _validate_csv_upload(file, content)
    return preview_csv_bytes(content)


@router.post("", response_model=ImportJobResponse, status_code=status.HTTP_201_CREATED)
async def import_csv(
    account_id: str = Form(...),
    column_mapping: str = Form(default="{}"),
    file: UploadFile = File(...),
    current_user: User = Depends(require_write_access),
    db: Session = Depends(get_db),
):
    content = await file.read()
    _validate_csv_upload(file, content)
    try:
        mapping = json.loads(column_mapping) if column_mapping else {}
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid column_mapping JSON") from exc

    job = process_csv_import(
        db,
        user_id=current_user.id,
        account_id=account_id,
        filename=file.filename or "statement.csv",
        content=content,
        column_mapping=mapping,
    )
    errors = [
        {"row_number": r.row_number, "status": r.status, "error": r.error_message}
        for r in job.records
        if r.status != "imported"
    ]
    return ImportJobResponse(
        id=job.id,
        account_id=job.account_id,
        filename=job.filename,
        status=job.status,
        total_rows=job.total_rows,
        imported_rows=job.imported_rows,
        duplicate_rows=job.duplicate_rows,
        failed_rows=job.failed_rows,
        created_at=job.created_at,
        errors=errors[:50],
    )


@router.get("", response_model=List[ImportJobResponse])
def list_import_jobs(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    jobs = (
        db.query(ImportJob)
        .filter(ImportJob.user_id == current_user.id)
        .order_by(ImportJob.created_at.desc())
        .all()
    )
    return [
        ImportJobResponse(
            id=j.id,
            account_id=j.account_id,
            filename=j.filename,
            status=j.status,
            total_rows=j.total_rows,
            imported_rows=j.imported_rows,
            duplicate_rows=j.duplicate_rows,
            failed_rows=j.failed_rows,
            created_at=j.created_at,
            errors=[],
        )
        for j in jobs
    ]


@router.get("/{job_id}/errors")
def download_import_errors(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.query(ImportJob).filter(ImportJob.id == job_id, ImportJob.user_id == current_user.id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import job not found")
    records = (
        db.query(ImportRecord)
        .filter(ImportRecord.job_id == job.id, ImportRecord.status != "imported")
        .order_by(ImportRecord.row_number.asc())
        .all()
    )
    csv_text = export_import_errors_csv(records)
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="import_errors_{job.id[:8]}.csv"'},
    )
