# main_api.py

import os
import asyncio
import logging
from datetime import datetime
from contextlib import asynccontextmanager
from typing import Dict, Any, List

import pandas as pd
import numpy as np
import structlog
from cachetools import TTLCache
from fastapi import FastAPI, HTTPException, Depends, Query, BackgroundTasks, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

from dotenv import load_dotenv
from rag_system import RAGPipeline

load_dotenv()

rag_pipeline = RAGPipeline(
    openrouter_api_key=os.getenv("OPENROUTER_API_KEY"),
    openai_api_key=os.getenv("OPENAI_API_KEY")
)


# -----------------------------
# Structured Logging
# -----------------------------
logging.basicConfig(format="%(message)s", stream=os.sys.stdout, level=logging.INFO)
logger = structlog.get_logger()

# -----------------------------
# Security
# -----------------------------
security = HTTPBearer()
API_KEY = os.getenv("API_KEY", "changeme")
REQUIRE_AUTH = os.getenv("REQUIRE_AUTH", "false").lower() == "true"

def get_current_token(credentials: HTTPAuthorizationCredentials = Depends(security)):
    if REQUIRE_AUTH and credentials.credentials != API_KEY:
        raise HTTPException(status_code=403, detail="Invalid or missing API key")
    return credentials.credentials

# -----------------------------
# Cache
# -----------------------------
cache = TTLCache(maxsize=100, ttl=60)

# -----------------------------
# RAG System
# -----------------------------
from rag_system import RAGPipeline

rag_pipeline = RAGPipeline(
    openrouter_api_key=os.getenv("OPENROUTER_API_KEY"),
    openai_api_key=os.getenv("OPENAI_API_KEY"),
    openai_base_url=os.getenv("OPENAI_BASE_URL", "https://openrouter.ai/api/v1"),
    openai_model=os.getenv("OPENAI_MODEL", "xai/grok-4"),
)

# -----------------------------
# Mock Database
# -----------------------------
def load_billing_data() -> pd.DataFrame:
    """Load or mock billing dataset."""
    dates = pd.date_range("2024-01-01", periods=12, freq="MS")
    providers = ["AWS", "Azure", "GCP"]
    services = ["compute", "storage", "network"]

    data = []
    for date in dates:
        for provider in providers:
            for service in services:
                cost = np.random.randint(100, 1000)
                data.append({
                    "invoice_month": date.strftime("%Y-%m"),
                    "provider": provider,
                    "service": service,
                    "cost": float(cost),
                })

    return pd.DataFrame(data)

billing_df = load_billing_data()

# -----------------------------
# Models
# -----------------------------
class AskRequest(BaseModel):
    question: str = Field(..., example="Which cloud had the highest spend last month?")
    include_charts: bool = Field(default=True)

# -----------------------------
# Lifespan
# -----------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("🚀 Starting AI-Native Cloud Spend Analytics API")
    yield
    logger.info("👋 Shutting down API")

# -----------------------------
# App Init
# -----------------------------
app = FastAPI(
    title="AI-Native Cloud Spend Analytics",
    version="1.1.0",
    description="Cloud cost analytics with AI + RAG",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -----------------------------
# Routes
# -----------------------------
@app.get("/health")
async def health():
    return {"status": "ok", "detail": "API running"}

@app.get("/metrics")
async def metrics():
    return {"records": len(billing_df), "providers": billing_df["provider"].nunique()}

@app.get("/api/v1/kpis")
async def get_kpis(token: str = Depends(get_current_token)):
    total_cost = billing_df["cost"].sum()
    avg_monthly_cost = billing_df.groupby("invoice_month")["cost"].sum().mean()
    peak_month = billing_df.groupby("invoice_month")["cost"].sum().idxmax()
    top_services = (
        billing_df.groupby("service")["cost"].sum().reset_index().sort_values("cost", ascending=False).head(5)
    )
    return {
        "total_cost": float(total_cost),
        "avg_monthly_cost": float(avg_monthly_cost),
        "peak_month": peak_month,
        "top_services": top_services.to_dict(orient="records"),
    }

@app.get("/api/v1/cost-trends")
async def cost_trends(
    start_month: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
    end_month: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
    groupby: str = Query("provider", pattern="^(provider|service)$"),
    token: str = Depends(get_current_token)
):
    df = billing_df[
        (billing_df["invoice_month"] >= start_month) &
        (billing_df["invoice_month"] <= end_month)
    ]
    if df.empty:
        raise HTTPException(status_code=404, detail="No data for range")

    grouped = df.groupby(["invoice_month", groupby])["cost"].sum().reset_index()
    return {"data": grouped.to_dict(orient="records")}

@app.get("/api/v1/breakdown")
async def breakdown(
    month: str = Query(..., pattern=r"^\d{4}-\d{2}$"),
    dimension: str = Query("provider", pattern="^(provider|service)$"),
    token: str = Depends(get_current_token)
):
    df = billing_df[billing_df["invoice_month"] == month]
    if df.empty:
        raise HTTPException(status_code=404, detail="No data for month")

    grouped = df.groupby(dimension)["cost"].sum().reset_index()
    return {"data": grouped.to_dict(orient="records")}

@app.get("/api/v1/recommendations")
async def recommendations(token: str = Depends(get_current_token)):
    # Placeholder — could be RAG + LLM too
    recs = [
        "Optimize compute workloads by scheduling shutdowns during off-peak hours.",
        "Consider shifting storage workloads to lower-cost regions.",
        "Review unused resources tagged as 'test' to cut unnecessary spend.",
    ]
    return {"recommendations": recs}

@app.post("/api/v1/ask")
async def ask_question(request: AskRequest, token: str = Depends(get_current_token)):
    try:
        answer, charts = rag_pipeline.answer_question(request.question, billing_df, include_charts=request.include_charts)
        return {
            "answer": answer,
            "charts": charts if request.include_charts else []
        }
    except Exception as e:
        logger.error("RAG pipeline failed", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to process question")

# -----------------------------
# Error Handling
# -----------------------------
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("Unhandled error", error=str(exc))
    return JSONResponse(status_code=500, content={"detail": str(exc)})

# -----------------------------
# Run
# -----------------------------
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main_api:app", host="0.0.0.0", port=8000, reload=True)
