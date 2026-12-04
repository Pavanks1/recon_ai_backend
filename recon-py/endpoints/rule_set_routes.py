from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database.db_connection import RuleSet, get_db
from schema.api_schemas import RuleSetCreate, RuleSetResponse, RuleSetUpdate
from services.comparison_service import DEFAULT_RULES

router = APIRouter(prefix="/api/v1")


@router.post("/rulesets", response_model=RuleSetResponse, status_code=201)
@router.post("/ruleset/create", response_model=RuleSetResponse, status_code=201)
def create_ruleset(ruleset_data: RuleSetCreate, db: Session = Depends(get_db)):
    ruleset = RuleSet(
        ruleset_id=str(uuid4()),
        ruleset_name=ruleset_data.ruleset_name.strip(),
        rules=ruleset_data.rules,
        default_rules=ruleset_data.default_rules or DEFAULT_RULES,
        created_by=ruleset_data.created_by,
    )
    db.add(ruleset)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="A rule set with that name already exists.") from exc
    db.refresh(ruleset)
    return ruleset


@router.get("/rulesets", response_model=list[RuleSetResponse])
def list_rulesets(db: Session = Depends(get_db)):
    return db.scalars(select(RuleSet).order_by(RuleSet.ruleset_name)).all()


@router.get("/rulesets/{ruleset_id}", response_model=RuleSetResponse)
@router.get("/ruleset/{ruleset_id}", response_model=RuleSetResponse)
def get_ruleset(ruleset_id: str, db: Session = Depends(get_db)):
    ruleset = db.get(RuleSet, ruleset_id)
    if ruleset is None:
        raise HTTPException(status_code=404, detail="Rule set not found.")
    return ruleset


@router.put("/rulesets/{ruleset_id}", response_model=RuleSetResponse)
@router.put("/ruleset/update/{ruleset_id}", response_model=RuleSetResponse)
def update_ruleset(
    ruleset_id: str, ruleset_data: RuleSetUpdate, db: Session = Depends(get_db)
):
    ruleset = db.get(RuleSet, ruleset_id)
    if ruleset is None:
        raise HTTPException(status_code=404, detail="Rule set not found.")
    for field, value in ruleset_data.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(ruleset, field, value.strip() if field == "ruleset_name" else value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="A rule set with that name already exists.") from exc
    db.refresh(ruleset)
    return ruleset


@router.delete("/rulesets/{ruleset_id}", status_code=204)
@router.delete("/ruleset/delete/{ruleset_id}", status_code=204)
def delete_ruleset(ruleset_id: str, db: Session = Depends(get_db)):
    ruleset = db.get(RuleSet, ruleset_id)
    if ruleset is None:
        raise HTTPException(status_code=404, detail="Rule set not found.")
    db.delete(ruleset)
    db.commit()
