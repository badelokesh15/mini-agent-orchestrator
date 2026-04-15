"""
Planner: converts a natural-language request into an executable Plan.

Two backends are available (selected via environment variable):

  PLANNER_MODE=mock   (default) — deterministic regex-based parser.
  PLANNER_MODE=openai            — calls the OpenAI chat completions API.

The mock planner covers the demo scenarios without needing an API key.
The OpenAI planner shows how you would wire a real LLM into the same
interface.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

from .models import Plan, TaskStep

# ---------------------------------------------------------------------------
# OpenAI planner (optional — requires OPENAI_API_KEY)
# ---------------------------------------------------------------------------

OPENAI_SYSTEM_PROMPT = """\
You are a task-planning engine for an order-management agent.

Given a user request, output a JSON object with:
  "intent_summary": a one-line summary of what the user wants,
  "steps": an ordered list of step objects.

Each step object has:
  "id": integer starting at 1,
  "tool": one of "cancel_order" or "send_email",
  "args": a dict of keyword arguments for that tool,
  "depends_on": the id of the step that must succeed first (null if none).

Available tools and their arguments:
  cancel_order(order_id: str)
  send_email(email: str, message: str)

Rules:
- If a send_email logically depends on a prior step, set depends_on to that step's id.
- Only output raw JSON. No markdown fences, no commentary.

Example output:
{"intent_summary":"Cancel order and notify user","steps":[{"id":1,"tool":"cancel_order","args":{"order_id":"9921"},"depends_on":null},{"id":2,"tool":"send_email","args":{"email":"user@example.com","message":"Your order #9921 has been cancelled."},"depends_on":1}]}
"""


async def _plan_with_openai(user_message: str) -> Plan:
    """Call OpenAI to produce a plan.  Requires `openai` package + key."""
    import httpx

    api_key = os.environ["OPENAI_API_KEY"]
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                "temperature": 0,
                "messages": [
                    {"role": "system", "content": OPENAI_SYSTEM_PROMPT},
                    {"role": "user", "content": user_message},
                ],
            },
        )
        resp.raise_for_status()
        raw = resp.json()["choices"][0]["message"]["content"]

    data = json.loads(raw)
    steps = [TaskStep(id=s["id"], tool=s["tool"], args=s["args"],
                      depends_on=s.get("depends_on")) for s in data["steps"]]
    return Plan(intent_summary=data["intent_summary"], steps=steps)


# ---------------------------------------------------------------------------
# Mock planner (default — no API key needed)
# ---------------------------------------------------------------------------

def _extract_order_id(text: str) -> str | None:
    m = re.search(r"#?(\d{3,})", text)
    return m.group(1) if m else None


def _extract_email(text: str) -> str | None:
    m = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+\w", text)
    return m.group(0) if m else None


async def _plan_with_mock(user_message: str) -> Plan:
    """
    Deterministic parser that handles common demo patterns:
      - cancel + email
      - cancel only
      - email only
      - unrecognised
    """
    msg = user_message.lower()
    steps: list[TaskStep] = []
    step_id = 0

    wants_cancel = any(w in msg for w in ("cancel", "revoke", "void", "refund"))
    wants_email = any(w in msg for w in ("email", "mail", "send", "notify"))

    order_id = _extract_order_id(user_message)
    email = _extract_email(user_message)

    if wants_cancel and order_id:
        step_id += 1
        steps.append(TaskStep(
            id=step_id,
            tool="cancel_order",
            args={"order_id": order_id},
        ))

    if wants_email and email:
        step_id += 1
        cancel_step_id = steps[0].id if steps else None
        subject_order = f" #{order_id}" if order_id else ""
        steps.append(TaskStep(
            id=step_id,
            tool="send_email",
            args={
                "email": email,
                "message": f"Your order{subject_order} has been cancelled successfully.",
            },
            depends_on=cancel_step_id,
        ))

    if not steps:
        raise ValueError(
            "Could not parse any actionable steps from the request. "
            "Try something like: 'Cancel order #1234 and email me at a@b.com'."
        )

    summary_parts = []
    if wants_cancel:
        summary_parts.append(f"cancel order #{order_id}")
    if wants_email:
        summary_parts.append(f"email confirmation to {email}")
    intent = " and ".join(summary_parts).capitalize()

    return Plan(intent_summary=intent, steps=steps)


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------

async def create_plan(user_message: str) -> Plan:
    """
    Parse a natural-language request into an executable Plan.

    Set env var PLANNER_MODE=openai to use the OpenAI backend;
    otherwise the mock planner is used.
    """
    mode = os.getenv("PLANNER_MODE", "mock").lower()
    if mode == "openai":
        return await _plan_with_openai(user_message)
    return await _plan_with_mock(user_message)
