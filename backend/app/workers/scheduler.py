"""Lightweight background worker for recurring payment processing."""

import logging
import time

from app.core.metrics import BACKGROUND_JOB_FAILURES
from app.database.session import SessionLocal
from app.services.finance_service import process_due_recurring_rules

logger = logging.getLogger("fintrackk.worker")


def run_once() -> int:
    db = SessionLocal()
    try:
        processed = process_due_recurring_rules(db)
        logger.info("Processed %d recurring occurrences", processed)
        return processed
    except Exception:
        BACKGROUND_JOB_FAILURES.labels("recurring_processor").inc()
        logger.exception("Recurring processor job failed")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    while True:
        run_once()
        time.sleep(3600)
