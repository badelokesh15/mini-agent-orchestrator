"""
Mock asynchronous tools the orchestrator can invoke.

Each tool follows a uniform signature:
    async def tool_name(**kwargs) -> ToolResult

cancel_order: simulates a 20% random failure rate.
send_email:   simulates a 1-second async delay, always succeeds.
"""

from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass
from typing import Any, Callable, Awaitable

# ---------------------------------------------------------------------------
# Tool result wrapper
# ---------------------------------------------------------------------------

@dataclass
class ToolResult:
    success: bool
    message: str


# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------

async def cancel_order(order_id: str) -> ToolResult:
    """
    Simulate cancelling an order.
    ~20% chance of failure (e.g. order already shipped).
    """
    await asyncio.sleep(0.3)                       # simulate I/O
    if random.random() < 0.20:
        return ToolResult(
            success=False,
            message=f"Failed to cancel order {order_id}: order has already been shipped.",
        )
    return ToolResult(
        success=True,
        message=f"Order {order_id} cancelled successfully.",
    )


async def send_email(email: str, message: str) -> ToolResult:
    """
    Simulate sending an email (1-second async sleep).
    """
    await asyncio.sleep(1.0)
    return ToolResult(
        success=True,
        message=f"Email sent to {email}.",
    )


# ---------------------------------------------------------------------------
# Tool registry — maps tool names to callables
# ---------------------------------------------------------------------------

TOOL_REGISTRY: dict[str, Callable[..., Awaitable[ToolResult]]] = {
    "cancel_order": cancel_order,
    "send_email": send_email,
}
