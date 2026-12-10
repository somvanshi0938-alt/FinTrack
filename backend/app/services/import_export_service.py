"""CSV statement ingestion, column mapping, deduplication, and safe CSV export."""

import csv
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import io
import json
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.metrics import CSV_PROCESSING_DURATION
from app.core.security import sanitize_csv_cell
from app.models.finance import Account, Transaction
from app.models.intelligence import ImportJob, ImportRecord
from app.services.finance_service import (
    compute_tx_fingerprint,
    create_ledger_transaction,
    create_notification_once,
    quantize_money,
)


DATE_FORMATS = (
    "%Y-%m-%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%Y/%m/%d",
    "%d-%b-%Y",
    "%d %b %Y",
    "%m/%d/%Y",
)


def parse_flexible_date(raw: str) -> datetime:
    text = (raw or "").strip()
    if not text:
        raise ValueError("Empty date")
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise ValueError(f"Unsupported date format: {text}") from exc


def parse_money(raw: Any) -> Optional[Decimal]:
    if raw is None:
        return None
    text = str(raw).strip().replace(",", "").replace("₹", "").replace("INR", "").strip()
    if not text or text == "-":
        return None
    try:
        val = quantize_money(Decimal(text))
        return val
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid monetary amount: {raw}") from exc


def preview_csv_bytes(content: bytes, max_rows: int = 10) -> Dict[str, Any]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("latin-1")
    reader = csv.DictReader(io.StringIO(text))
    headers = list(reader.fieldnames or [])
    rows = []
    for idx, row in enumerate(reader):
        if idx >= max_rows:
            break
        rows.append(row)
    return {"headers": headers, "preview_rows": rows}


def process_csv_import(
    db: Session,
    *,
    user_id: str,
    account_id: str,
    filename: str,
    content: bytes,
    column_mapping: Dict[str, str],
) -> ImportJob:
    """Ingest a bank statement CSV with file checksum & row fingerprint deduplication."""
    account = (
        db.query(Account)
        .filter(Account.id == account_id, Account.user_id == user_id)
        .first()
    )
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")

    checksum = hashlib.sha256(content).hexdigest()
    dup_job = (
        db.query(ImportJob)
        .filter(ImportJob.user_id == user_id, ImportJob.file_checksum == checksum)
        .first()
    )
    if dup_job:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"This exact CSV file was already imported (Job ID: {dup_job.id}).",
        )

    with CSV_PROCESSING_DURATION.time():
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = content.decode("latin-1")

        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV file has no headers")

        job = ImportJob(
            user_id=user_id,
            account_id=account.id,
            filename=filename[:255],
            file_checksum=checksum,
            status="processing",
            column_mapping_json=json.dumps(column_mapping),
        )
        db.add(job)
        db.flush()

        date_col = column_mapping.get("date", "Date")
        desc_col = column_mapping.get("description", "Narration")
        merchant_col = column_mapping.get("merchant", "Merchant")
        debit_col = column_mapping.get("debit", "Debit")
        credit_col = column_mapping.get("credit", "Credit")
        amount_col = column_mapping.get("amount", "")
        type_col = column_mapping.get("type", "")
        method_col = column_mapping.get("payment_method", "PaymentMethod")

        total = 0
        imported = 0
        duplicates = 0
        failed = 0
        seen_in_file: dict[str, int] = {}

        for row_num, row in enumerate(reader, start=1):
            total += 1
            raw_json = json.dumps(row, ensure_ascii=True)
            try:
                tx_date = parse_flexible_date(row.get(date_col, ""))
                description = (row.get(desc_col) or "").strip()
                if not description:
                    raise ValueError("Missing transaction description")
                merchant = (row.get(merchant_col) or "").strip() or None
                method = (row.get(method_col) or "bank_transfer").strip().lower() or "bank_transfer"

                debit_val = parse_money(row.get(debit_col)) if debit_col in row else None
                credit_val = parse_money(row.get(credit_col)) if credit_col in row else None

                if debit_val and debit_val > 0:
                    tx_type = "expense"
                    amt = debit_val
                elif credit_val and credit_val > 0:
                    tx_type = "income"
                    amt = credit_val
                elif amount_col and amount_col in row:
                    raw_amt = parse_money(row.get(amount_col))
                    if raw_amt is None or raw_amt == 0:
                        raise ValueError("Missing non-zero amount")
                    if type_col and type_col in row:
                        t_raw = (row.get(type_col) or "").strip().lower()
                        tx_type = "income" if t_raw in ("credit", "cr", "income") else "expense"
                        amt = abs(raw_amt)
                    else:
                        tx_type = "income" if raw_amt > 0 else "expense"
                        amt = abs(raw_amt)
                else:
                    raise ValueError("Neither Debit/Credit nor Amount column contained a valid positive value")

                base_fp = compute_tx_fingerprint(user_id, account.id, tx_date, amt, tx_type, description)
                occ_idx = seen_in_file.get(base_fp, 0) + 1
                seen_in_file[base_fp] = occ_idx

                # Preserve legitimate repeated rows within same file unless already in DB at same occurrence count
                existing_count = (
                    db.query(Transaction)
                    .filter(Transaction.user_id == user_id, Transaction.fingerprint == base_fp)
                    .count()
                )
                if existing_count >= occ_idx:
                    duplicates += 1
                    db.add(
                        ImportRecord(
                            job_id=job.id,
                            row_number=row_num,
                            status="duplicate",
                            raw_payload=raw_json,
                            error_message="Matching transaction already exists in ledger",
                        )
                    )
                    continue

                tx, _ = create_ledger_transaction(
                    db,
                    user_id=user_id,
                    account_id=account.id,
                    amount=amt,
                    transaction_type=tx_type,
                    description=description,
                    merchant=merchant,
                    transaction_date=tx_date,
                    payment_method=method,
                    auto_categorize=True,
                    import_job_id=job.id,
                    allow_duplicate=True,
                )
                imported += 1
                db.add(
                    ImportRecord(
                        job_id=job.id,
                        row_number=row_num,
                        status="imported",
                        transaction_id=tx.id,
                        raw_payload=raw_json,
                    )
                )
            except Exception as exc:
                failed += 1
                db.add(
                    ImportRecord(
                        job_id=job.id,
                        row_number=row_num,
                        status="failed",
                        raw_payload=raw_json,
                        error_message=str(exc)[:490],
                    )
                )

        job.total_rows = total
        job.imported_rows = imported
        job.duplicate_rows = duplicates
        job.failed_rows = failed
        job.status = "completed"

        create_notification_once(
            db,
            user_id=user_id,
            notification_type="import_completed",
            title=f"CSV Import Completed: {filename}",
            message=f"Imported {imported} of {total} rows ({duplicates} duplicates skipped, {failed} failed).",
            dedup_key=f"import:{job.id}",
        )
        db.commit()
        db.refresh(job)
        return job


def export_transactions_csv(transactions: List[Transaction]) -> str:
    """Export transactions to CSV with formula-injection neutralization."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Transaction ID",
            "Date",
            "Account",
            "Type",
            "Amount",
            "Currency",
            "Category",
            "Merchant",
            "Description",
            "Payment Method",
            "Tags",
            "ML Confidence",
        ]
    )
    for tx in transactions:
        writer.writerow(
            [
                tx.id,
                tx.transaction_date.isoformat(),
                sanitize_csv_cell(tx.account.name if tx.account else tx.account_id),
                tx.transaction_type,
                str(tx.amount),
                tx.currency,
                sanitize_csv_cell(tx.category.name if tx.category else "Uncategorized"),
                sanitize_csv_cell(tx.merchant or ""),
                sanitize_csv_cell(tx.description),
                sanitize_csv_cell(tx.payment_method),
                sanitize_csv_cell(", ".join(t.name for t in tx.tags)),
                tx.prediction_confidence if tx.prediction_confidence is not None else "",
            ]
        )
    return buf.getvalue()


def export_import_errors_csv(records: List[ImportRecord]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Row Number", "Status", "Error Message", "Raw Payload"])
    for r in records:
        writer.writerow(
            [
                r.row_number,
                r.status,
                sanitize_csv_cell(r.error_message or ""),
                sanitize_csv_cell(r.raw_payload or ""),
            ]
        )
    return buf.getvalue()
