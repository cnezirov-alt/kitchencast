import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from .config import get_settings
from .db import engine
from .migrate import ensure_schema
from .routers import admin, auth, inventory, menu, orders, planning, restaurants, waste
from .services.bootstrap import ensure_demo

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_schema(engine, get_settings().sql_dir)
    ensure_demo(engine)
    yield


app = FastAPI(title="KitchenCast API", version="1.0.0", lifespan=lifespan,
              description="Restaurant demand forecasting (LightGBM P10/P50/P90), recipe-based inventory planning, "
                          "purchase orders and waste tracking on Oracle Database 23ai.")
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_list, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])

for r in (auth, restaurants, menu, inventory, planning, orders, waste, admin):
    app.include_router(r.router)


@app.get("/api/health", tags=["system"])
def health():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM dual"))
        return {"status": "ok", "db": "ok", "business_date": get_settings().business_date.isoformat()}
    except Exception:
        return {"status": "degraded", "db": "unreachable"}
