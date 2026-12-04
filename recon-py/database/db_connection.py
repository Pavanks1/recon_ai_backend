import os
from collections.abc import Generator
from datetime import datetime
from functools import lru_cache

from dotenv import load_dotenv
from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Text, create_engine, func
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker

load_dotenv()


class Base(DeclarativeBase):
    pass


class RuleSet(Base):
    __tablename__ = "rulesets"

    ruleset_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    ruleset_name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    rules: Mapped[str] = mapped_column(Text, nullable=False, default="")
    default_rules: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[str | None] = mapped_column(String(320))
    updated_by: Mapped[str | None] = mapped_column(String(320))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="ruleset")


class Transaction(Base):
    __tablename__ = "transactions"

    transaction_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    invoice_name: Mapped[str] = mapped_column(String(256), nullable=False)
    po_name: Mapped[str] = mapped_column(String(256), nullable=False)
    invoice_type: Mapped[str] = mapped_column(String(32), nullable=False)
    po_type: Mapped[str] = mapped_column(String(32), nullable=False)
    ruleset_id: Mapped[str | None] = mapped_column(ForeignKey("rulesets.ruleset_id", ondelete="SET NULL"))
    ruleset_name: Mapped[str | None] = mapped_column(String(128))
    user_name: Mapped[str | None] = mapped_column(String(320))
    active_ocr: Mapped[str] = mapped_column(String(64), nullable=False)
    active_llm: Mapped[str] = mapped_column(String(64), nullable=False)
    active_model: Mapped[str | None] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    mismatch_percentage: Mapped[float] = mapped_column(Float, nullable=False)
    result_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    ruleset: Mapped[RuleSet | None] = relationship(back_populates="transactions")


class AppConfig(Base):
    __tablename__ = "app_config"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    active_ocr: Mapped[str] = mapped_column(String(64), nullable=False, default="built_in")
    active_llm: Mapped[str] = mapped_column(String(64), nullable=False, default="rules")
    active_model: Mapped[str | None] = mapped_column(String(128))
    mismatch_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=0.6)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


@lru_cache(maxsize=1)
def get_engine():
    database_url = os.getenv("DATABASE_URL", "sqlite:///./reconai.db")
    # print(f"Using database URL: {database_url}")
    options = {"pool_pre_ping": True}
    if database_url.startswith("sqlite"):
        options["connect_args"] = {"check_same_thread": False}
    return create_engine(database_url, **options)


@lru_cache(maxsize=1)
def _get_session_factory():
    return sessionmaker(bind=get_engine(), autoflush=False, autocommit=False)


def get_db() -> Generator[Session, None, None]:
    db = _get_session_factory()()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
