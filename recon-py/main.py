from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from database.db_connection import Base, get_engine
from endpoints.config_routes import router as config_router
from endpoints.dashboard_routes import router as dashboard_router
from endpoints.rule_set_routes import router as ruleset_router
from endpoints.transaction_routes import router as transaction_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=get_engine())
    yield


app = FastAPI(
    title="Invoice and Purchase Order Reconciliation API",
    version="1.0.0",
    description="Extracts and compares invoice and purchase-order documents.",
    lifespan=lifespan,
)

app.include_router(transaction_router)
app.include_router(ruleset_router)
app.include_router(config_router)
app.include_router(dashboard_router)


@app.get("/health")
def health_check():
    with get_engine().connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ok"}
