"""
Orchestrator: walks a Plan's steps and executes them asynchronously.

Key design decisions
--------------------
1. **Dependency guard** — before running a step, the orchestrator checks
   whether its `depends_on` step succeeded.  If not, the step is SKIPPED
   (never executed), which satisfies the requirement that send_email must
   not fire when cancel_order fails.

2. **Immutable result capture** — each step's `status` and `result` are
   written directly onto the TaskStep model so the final response carries
   full provenance.

3. **Async-native** — every tool call is awaited inside the orchestrator's
   async loop, keeping the FastAPI event loop non-blocking.
"""

from __future__ import annotations

import logging

from .models import Plan, StepStatus
from .tools import TOOL_REGISTRY

logger = logging.getLogger(__name__)


async def execute_plan(plan: Plan) -> Plan:
    """
    Execute every step in *plan* in order, respecting dependency edges.

    Returns the same Plan object with each step's `status` and `result`
    fields populated.
    """
    # Build a quick lookup for step results by id
    step_map = {step.id: step for step in plan.steps}

    for step in plan.steps:
        # ── Dependency check ───────────────────────────────────────────
        if step.depends_on is not None:
            dep = step_map.get(step.depends_on)
            if dep is None or dep.status != StepStatus.SUCCESS:
                step.status = StepStatus.SKIPPED
                step.result = (
                    f"Skipped: prerequisite step {step.depends_on} "
                    f"did not succeed (status={dep.status.value if dep else 'missing'})."
                )
                logger.info("Step %d skipped (dependency %d not met)", step.id, step.depends_on)
                continue

        # ── Tool lookup ────────────────────────────────────────────────
        tool_fn = TOOL_REGISTRY.get(step.tool)
        if tool_fn is None:
            step.status = StepStatus.FAILED
            step.result = f"Unknown tool: {step.tool}"
            logger.error("Step %d failed — unknown tool '%s'", step.id, step.tool)
            continue

        # ── Execute ────────────────────────────────────────────────────
        step.status = StepStatus.RUNNING
        logger.info("Step %d running: %s(%s)", step.id, step.tool, step.args)

        try:
            result = await tool_fn(**step.args)
        except Exception as exc:
            step.status = StepStatus.FAILED
            step.result = f"Exception during execution: {exc}"
            logger.exception("Step %d raised an exception", step.id)
            continue

        if result.success:
            step.status = StepStatus.SUCCESS
        else:
            step.status = StepStatus.FAILED
        step.result = result.message
        logger.info("Step %d finished — %s: %s", step.id, step.status.value, step.result)

    return plan
