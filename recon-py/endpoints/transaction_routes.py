from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from database.db_connection import AppConfig, RuleSet, Transaction, get_db
from services.comparison_service import DEFAULT_RULES, compare_with_llm, compare_with_rules
from services.document_service import extract_document

router = APIRouter(prefix="/api/v1")


def _get_config(db: Session) -> AppConfig:
    config = db.get(AppConfig, 1)
    if config is None:
        config = AppConfig(id=1)
        db.add(config)
        db.flush()
    return config


async def _compare_documents(
    upload_invoice: UploadFile,
    upload_po: UploadFile,
    ruleset_id: str | None,
    user_name: str | None,
    db: Session,
    transaction_id: str | None = None,
):
    config = _get_config(db)
    ruleset = None
    if ruleset_id:
        ruleset = db.get(RuleSet, ruleset_id)
        if ruleset is None:
            raise HTTPException(status_code=404, detail="Rule set not found.")

    invoice_data = await upload_invoice.read(15 * 1024 * 1024 + 1)
    po_data = await upload_po.read(15 * 1024 * 1024 + 1)
    invoice_text, invoice_type = extract_document(
        upload_invoice.filename or "invoice", invoice_data, config.active_ocr
    )
    po_text, po_type = extract_document(upload_po.filename or "purchase-order", po_data, config.active_ocr)
    rules = "\n\n".join(
        part
        for part in (
            ruleset.default_rules if ruleset else DEFAULT_RULES,
            ruleset.rules if ruleset else "",
        )
        if part.strip()
    )

    if config.active_llm == "rules":
        if ruleset and (
            ruleset.rules.strip() or ruleset.default_rules.strip() != DEFAULT_RULES
        ):
            raise HTTPException(
                status_code=422,
                detail="This rule set has custom instructions. Select an LLM provider in /api/v1/config to apply them.",
            )
        result = compare_with_rules(invoice_text, po_text, config.mismatch_threshold)
    else:
        result = await compare_with_llm(
            invoice_text,
            po_text,
            config.active_llm,
            config.active_model or "",
            rules,
            config.mismatch_threshold,
        )

    current_id = transaction_id or str(uuid4())
    result["transaction_id"] = current_id
    transaction = Transaction(
        transaction_id=current_id,
        invoice_name=(upload_invoice.filename or "invoice")[:256],
        po_name=(upload_po.filename or "purchase-order")[:256],
        invoice_type=invoice_type,
        po_type=po_type,
        ruleset_id=ruleset.ruleset_id if ruleset else None,
        ruleset_name=ruleset.ruleset_name if ruleset else None,
        user_name=user_name,
        active_ocr=config.active_ocr,
        active_llm=config.active_llm,
        active_model=config.active_model,
        status=result["status"],
        confidence=result["confidence"],
        mismatch_percentage=result["mismatch_percentage"],
        result_json=result,
    )
    db.add(transaction)
    db.commit()
    db.refresh(transaction)
    return {
        "transaction_id": transaction.transaction_id,
        "created_at": transaction.created_at,
        "invoice_name": transaction.invoice_name,
        "po_name": transaction.po_name,
        "ruleset_name": transaction.ruleset_name,
        **result,
    }


@router.post("/compare")
async def compare_transactions(
    upload_invoice: UploadFile = File(...),
    upload_po: UploadFile = File(...),
    ruleset_id: str | None = Form(default=None),
    user_name: str | None = Form(default=None, max_length=320),
    db: Session = Depends(get_db),
):
    return await _compare_documents(upload_invoice, upload_po, ruleset_id, user_name, db)


@router.post("/compare/{transaction_id}")
async def compare_transactions_with_id(
    transaction_id: str,
    upload_invoice: UploadFile = File(...),
    upload_po: UploadFile = File(...),
    ruleset_id: str | None = Form(default=None),
    user_name: str | None = Form(default=None, max_length=320),
    db: Session = Depends(get_db),
):
    if len(transaction_id) > 36:
        raise HTTPException(status_code=422, detail="Transaction ID must be 36 characters or fewer.")
    if db.get(Transaction, transaction_id) is not None:
        raise HTTPException(status_code=409, detail="Transaction ID already exists.")
    return await _compare_documents(
        upload_invoice, upload_po, ruleset_id, user_name, db, transaction_id
    )


@router.get("/transactions")
def list_transactions(
    limit: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
):
    transactions = db.scalars(
        select(Transaction).order_by(desc(Transaction.created_at)).limit(limit)
    ).all()
    return [
        {
            "transaction_id": item.transaction_id,
            "invoice_name": item.invoice_name,
            "po_name": item.po_name,
            "ruleset_name": item.ruleset_name,
            "status": item.status,
            "confidence": item.confidence,
            "mismatch_percentage": item.mismatch_percentage,
            "created_at": item.created_at,
        }
        for item in transactions
    ]


@router.get("/transactions/{transaction_id}")
def get_transaction(transaction_id: str, db: Session = Depends(get_db)):
    transaction = db.get(Transaction, transaction_id)
    if transaction is None:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    return {
        "transaction_id": transaction.transaction_id,
        "invoice_name": transaction.invoice_name,
        "po_name": transaction.po_name,
        "invoice_type": transaction.invoice_type,
        "po_type": transaction.po_type,
        "ruleset_name": transaction.ruleset_name,
        "user_name": transaction.user_name,
        "active_ocr": transaction.active_ocr,
        "active_llm": transaction.active_llm,
        "active_model": transaction.active_model,
        "status": transaction.status,
        "confidence": transaction.confidence,
        "mismatch_percentage": transaction.mismatch_percentage,
        "created_at": transaction.created_at,
        "result": transaction.result_json,
    }
