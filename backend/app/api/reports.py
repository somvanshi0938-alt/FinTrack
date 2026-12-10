"""Financial report generation (PDF and CSV exports)."""

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.services.report_service import generate_financial_report_pdf

router = APIRouter(prefix="/reports", tags=["Reports"])


@router.get("/pdf")
def download_pdf_report(
    report_type: str = Query(default="monthly", pattern="^(monthly|annual|custom)$"),
    currency: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    curr = (currency or current_user.default_currency).upper()
    pdf_bytes = generate_financial_report_pdf(
        db,
        user=current_user,
        report_type=report_type,
        currency=curr,
        start_date=start_date,
        end_date=end_date,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="fintrackk_{report_type}_report.pdf"'},
    )
