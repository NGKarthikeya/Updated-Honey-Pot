"""
app.py — FastAPI HTTP wrapper for HoneypotEnv (OpenEnv HTTP Interface)
=======================================================================
Exposes the environment over HTTP so the OpenEnv validator can ping it:

  POST /reset    → env.reset(task_name)   → HoneypotObservation (JSON)
  POST /step     → env.step(action)       → {observation, reward, done, info}
  GET  /state    → env.state()            → full state dict
  GET  /health   → {"status": "ok"}
  GET  /tasks    → list of available tasks
  GET  /         → service info

Usage:
  uvicorn app:app --host 0.0.0.0 --port 7860
"""

import logging
import os

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Any, Dict, Optional

from env import HoneypotEnv, HoneypotAction
from tasks import TASK_DESCRIPTIONS

# Load .env file if present
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("honeypot_env")

# ─────────────────────────────────────────────────────────────────
# App Setup
# ─────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Scam Honeypot OpenEnv",
    description=(
        "OpenEnv-compliant environment for training AI agents to role-play "
        "as scam honeypots, engaging fraudsters and extracting UPI IDs, "
        "phishing links, and bank account numbers."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global environment instance (single session — sequential use for hackathon)
_env = HoneypotEnv()


# ─────────────────────────────────────────────────────────────────
# Request / Response Models
# ─────────────────────────────────────────────────────────────────

class ResetRequest(BaseModel):
    task_name: Optional[str] = "task_medium"


class StepRequest(BaseModel):
    honeypot_reply: str


class StepResponse(BaseModel):
    observation: Dict[str, Any]
    reward: float
    done: bool
    info: Dict[str, Any]


# ─────────────────────────────────────────────────────────────────
# Routes
# ─────────────────────────────────────────────────────────────────

@app.get("/")
async def root():
    """Service info endpoint."""
    return {
        "status": "ok",
        "service": "scam-honeypot-env",
        "version": "1.0.0",
        "description": "OpenEnv scam honeypot training environment",
        "docs": "/docs",
        "tasks": list(TASK_DESCRIPTIONS.keys()),
    }


@app.get("/health")
async def health():
    """Health check for container orchestration."""
    return {"status": "ok"}


@app.get("/tasks")
async def list_tasks():
    """List all available tasks with metadata."""
    return {"tasks": TASK_DESCRIPTIONS}


@app.post("/reset")
async def reset(body: Optional[ResetRequest] = None):
    """
    Reset the environment and return the first observation.

    Body (optional JSON):
      { "task_name": "task_easy" | "task_medium" | "task_hard" }

    Returns: HoneypotObservation as JSON
    """
    task_name = "task_medium"
    if body and body.task_name:
        task_name = body.task_name

    logger.info("reset called: task=%s", task_name)

    if task_name not in TASK_DESCRIPTIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown task '{task_name}'. Valid: {list(TASK_DESCRIPTIONS.keys())}",
        )

    obs = _env.reset(task_name=task_name)
    return obs.dict()


@app.post("/step")
async def step(body: StepRequest):
    """
    Apply agent action and advance the environment.

    Body (required JSON):
      { "honeypot_reply": "Sir, which account is blocked?" }

    Returns: { observation, reward, done, info }
    """
    if not body.honeypot_reply or not body.honeypot_reply.strip():
        raise HTTPException(status_code=400, detail="honeypot_reply cannot be empty")

    action = HoneypotAction(honeypot_reply=body.honeypot_reply)
    obs, reward, done, info = _env.step(action)

    logger.info(
        "step: turn=%d reward=%.3f done=%s phase=%s",
        info.get("turn", 0),
        reward,
        done,
        info.get("phase", "?"),
    )

    return StepResponse(
        observation=obs.dict(),
        reward=reward,
        done=done,
        info=info,
    )


@app.get("/state")
async def state():
    """Return full internal environment state (for debugging and grading)."""
    return _env.state()
