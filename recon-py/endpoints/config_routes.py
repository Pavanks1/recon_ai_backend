from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database.db_connection import AppConfig, get_db
from schema.api_schemas import ConfigUpdate

router = APIRouter(prefix="/api/v1")
OCR_PROVIDERS = {"built_in", "tesseract"}
LLM_PROVIDERS = {"rules", "gemini", "ollama", "openai_compatible"}


def _get_config(db: Session) -> AppConfig:
    config = db.get(AppConfig, 1)
    if config is None:
        config = AppConfig(id=1)
        db.add(config)
        db.commit()
        db.refresh(config)
    return config


def _serialize_config(config: AppConfig) -> dict:
    return {
        "active_ocr": config.active_ocr,
        "active_llm": config.active_llm,
        "active_model": config.active_model,
        "mismatch_threshold": config.mismatch_threshold,
        "temperature": 0,
        "available_ocr_providers": sorted(OCR_PROVIDERS),
        "available_llm_providers": sorted(LLM_PROVIDERS),
        "updated_at": config.updated_at,
    }


@router.get("/config")
def get_config(db: Session = Depends(get_db)):
    return _serialize_config(_get_config(db))


@router.put("/config")
@router.put("/config/update")
@router.post("/config/update")
def update_config(config_data: ConfigUpdate, db: Session = Depends(get_db)):
    updates = config_data.model_dump(exclude_unset=True)
    if "active_ocr" in updates and updates["active_ocr"] not in OCR_PROVIDERS:
        raise HTTPException(status_code=422, detail=f"active_ocr must be one of {sorted(OCR_PROVIDERS)}.")
    if "active_llm" in updates and updates["active_llm"] not in LLM_PROVIDERS:
        raise HTTPException(status_code=422, detail=f"active_llm must be one of {sorted(LLM_PROVIDERS)}.")

    config = _get_config(db)
    for field, value in updates.items():
        setattr(config, field, value)
    db.commit()
    db.refresh(config)
    return _serialize_config(config)
