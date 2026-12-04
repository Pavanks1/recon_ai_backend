from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from database.db_connection import Transaction, get_db

router = APIRouter(prefix="/api/v1")


def _dashboard(days: int, db: Session) -> dict:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    transactions = db.scalars(
        select(Transaction)
        .where(Transaction.created_at >= cutoff)
        .order_by(desc(Transaction.created_at))
    ).all()

    totals = {"match": 0, "mismatch": 0, "review": 0}
    trend = {}
    for transaction in transactions:
        totals[transaction.status] = totals.get(transaction.status, 0) + 1
        created_at = transaction.created_at
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        day = created_at.date().isoformat()
        trend.setdefault(day, {"date": day, "transactions": 0, "matches": 0, "mismatches": 0})
        trend[day]["transactions"] += 1
        if transaction.status == "match":
            trend[day]["matches"] += 1
        elif transaction.status == "mismatch":
            trend[day]["mismatches"] += 1

    total = len(transactions)
    return {
        "period_days": days,
        "total_transactions": total,
        "matches": totals["match"],
        "mismatches": totals["mismatch"],
        "needs_review": totals["review"],
        "match_percentage": round(100 * totals["match"] / total, 2) if total else 0.0,
        "mismatch_percentage": round(100 * totals["mismatch"] / total, 2) if total else 0.0,
        "low_confidence_mismatches": sum(
            item.status == "mismatch" and item.confidence < 0.4 for item in transactions
        ),
        "transactions_by_date": list(sorted(trend.values(), key=lambda item: item["date"])),
    }


@router.get("/dashboard/summary")
@router.get("/dashboard/match-vs-mismatch")
def get_dashboard(
    days: int = Query(default=30, ge=1, le=365),
    db: Session = Depends(get_db),
):
    return _dashboard(days, db)


@router.post("/dashboard/match_vs_missmatch")
def legacy_dashboard(
    days: int = Query(default=30, ge=1, le=365),
    db: Session = Depends(get_db),
):
    return _dashboard(days, db)
