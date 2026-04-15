"""
Mini Agent Orchestrator — FastAPI entry point.

Single endpoint:  POST /process
Accepts a JSON body with a `message` field containing a natural-language
request, plans it, executes it, and returns a structured result.
"""

from __future__ import annotations

import logging
import time

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .models import AgentRequest, AgentResponse, StepStatus
from .planner import create_plan
from .orchestrator import execute_plan

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
)
logger = logging.getLogger("agent")

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
app = FastAPI(
    title="Mini Agent Orchestrator",
    description=(
        "A lightweight, event-driven order-processing agent. "
        "Send a natural-language request and the agent will plan, "
        "execute tools, and return structured results."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------

@app.post("/process", response_model=AgentResponse)
async def process_request(req: AgentRequest) -> AgentResponse:
    """
    Receive a natural-language request, plan it, execute the plan,
    and return the outcome.
    """
    t0 = time.perf_counter()
    logger.info("▶ Incoming request: %s", req.message)

    # ── 1. Plan ────────────────────────────────────────────────────────
    try:
        plan = await create_plan(req.message)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.exception("Planner error")
        raise HTTPException(status_code=500, detail=f"Planning failed: {exc}")

    logger.info("Plan: %s (%d steps)", plan.intent_summary, len(plan.steps))

    # ── 2. Execute ─────────────────────────────────────────────────────
    plan = await execute_plan(plan)

    # ── 3. Summarise ───────────────────────────────────────────────────
    all_ok = all(s.status == StepStatus.SUCCESS for s in plan.steps)
    any_failed = any(s.status == StepStatus.FAILED for s in plan.steps)

    if all_ok:
        summary = "All steps completed successfully."
    elif any_failed:
        failed_names = [s.tool for s in plan.steps if s.status == StepStatus.FAILED]
        summary = f"Workflow failed. Failed step(s): {', '.join(failed_names)}."
    else:
        summary = "Workflow partially completed (some steps were skipped)."

    elapsed = time.perf_counter() - t0
    logger.info("◀ Done in %.2fs — %s", elapsed, summary)

    return AgentResponse(
        success=all_ok,
        intent_summary=plan.intent_summary,
        steps=plan.steps,
        message=summary,
    )


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

@app.get("/health")
async def health():
    return {"status": "ok"}
