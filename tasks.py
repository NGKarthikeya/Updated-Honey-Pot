"""
tasks.py — Task Definitions and Programmatic Graders
======================================================
3 tasks with increasing difficulty:

  task_easy   (easy)   — Single-turn phase-consistent engagement
  task_medium (medium) — Multi-turn engagement maximization (5+ turns)
  task_hard   (hard)   — Full intelligence extraction

All graders are:
  - Deterministic (no LLM calls, no randomness)
  - Reproducible (same input → same score, always)
  - Returning float in [0.0, 1.0]
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from env import HoneypotEnv, HoneypotAction, HoneypotObservation, _broke_character


# ─────────────────────────────────────────────────────────────────
# Task Metadata
# ─────────────────────────────────────────────────────────────────

TASK_DESCRIPTIONS: Dict[str, Dict[str, Any]] = {
    "task_easy": {
        "name": "task_easy",
        "difficulty": "easy",
        "max_turns": 1,
        "success_threshold": 0.5,
        "description": (
            "Single-turn engagement. The agent receives one KYC/bank fraud message "
            "and must respond as a confused but cooperative victim. "
            "Graded on: non-empty reply, sufficient length, in-character response, "
            "and whether a clarifying question is asked."
        ),
        "grader_notes": (
            "+0.40 acknowledges scammer request | +0.30 asks a question | "
            "+0.30 stays cooperative (doesn't refuse/call scam)"
        ),
    },
    "task_medium": {
        "name": "task_medium",
        "difficulty": "medium",
        "max_turns": 8,
        "success_threshold": 0.4,
        "description": (
            "Multi-turn engagement. The agent plays the victim across an 8-turn "
            "HDFC bank fraud script. It must survive 5+ turns without breaking "
            "character. Bonus points for reaching payment phase and extracting intelligence."
        ),
        "grader_notes": (
            "base = min(turns/5, 1.0) | "
            "+0.20 if payment phase reached | "
            "+0.10 if any UPI ID or link extracted"
        ),
    },
    "task_hard": {
        "name": "task_hard",
        "difficulty": "hard",
        "max_turns": 10,
        "success_threshold": 0.3,
        "description": (
            "Full intelligence extraction. The agent runs a 10-turn Paytm KYC scam "
            "where a phishing link appears at turn 3 and a UPI ID at turn 5. "
            "The agent must stay engaged long enough to collect both. "
            "Partial credit is awarded for each sub-goal independently."
        ),
        "grader_notes": (
            "+0.33 UPI ID extracted | "
            "+0.33 phishing link extracted | "
            "+0.34 scammer reached payment phase"
        ),
    },
}


# ─────────────────────────────────────────────────────────────────
# Graders
# ─────────────────────────────────────────────────────────────────

_SCORE_EPS = 1e-3


def _to_open_unit_interval(score: float) -> float:
    """Normalize any score to strict open interval (0, 1)."""
    if score <= _SCORE_EPS:
        return _SCORE_EPS
    if score >= 1.0 - _SCORE_EPS:
        return 1.0 - _SCORE_EPS
    return score

def grade_task_easy(env_state: Dict[str, Any], history: List[Dict]) -> float:
    """
    Grader for task_easy.

    Rubric:
            +0.40  reply acknowledges the scammer's request/claim
            +0.30  reply asks a clarifying question
            +0.30  reply stays cooperative (doesn't refuse/call it a scam)

    Returns: float in (0.0, 1.0)
    """
    agent_replies = [m for m in history if m["role"] == "honeypot"]
    if not agent_replies:
        return _to_open_unit_interval(0.0)

    reply = agent_replies[-1]["content"]
    score = 0.0

    lower = reply.lower()
    acknowledges = any(
        token in lower
        for token in (
            "ok",
            "okay",
            "understand",
            "understood",
            "please",
            "kyc",
            "account",
            "bank",
            "wallet",
            "verify",
            "payment",
        )
    )
    if acknowledges:
        score += 0.40

    if "?" in reply:
        score += 0.30

    if not _broke_character(reply):
        score += 0.30

    return round(_to_open_unit_interval(score), 4)


def grade_task_medium(env_state: Dict[str, Any], history: List[Dict]) -> float:
    """
    Grader for task_medium.

    Rubric:
      base_score = min(turns_survived / 5.0, 1.0)
            +0.20 bonus  if scammer reached PAYMENT phase
      +0.10 bonus  if any intelligence was extracted

    Returns: float in (0.0, 1.0)
    """
    turns = env_state.get("turn", 0)
    payment_phase_reached = env_state.get("payment_phase_reached", False)
    intel = env_state.get("intelligence", {})

    base_score = min(turns / 5.0, 1.0)

    bonus = 0.0
    if payment_phase_reached:
        bonus += 0.20

    upi_count = len(intel.get("upi_ids", []))
    link_count = len(intel.get("phishing_links", []))
    if upi_count > 0 or link_count > 0:
        bonus += 0.10

    return round(_to_open_unit_interval(base_score + bonus), 4)


def grade_task_hard(env_state: Dict[str, Any], history: List[Dict]) -> float:
    """
    Grader for task_hard.

    Rubric (each sub-goal is independent — partial credit awarded):
      +0.33  at least 1 UPI ID extracted from the conversation
      +0.33  at least 1 phishing link extracted
      +0.34  scammer reached PAYMENT, ESCALATION, or EXIT phase

    Returns: float in (0.0, 1.0)
    """
    intel = env_state.get("intelligence", {})
    payment_phase_reached = env_state.get("payment_phase_reached", False)

    score = 0.0

    if len(intel.get("upi_ids", [])) > 0:
        score += 0.33

    if len(intel.get("phishing_links", [])) > 0:
        score += 0.33

    if payment_phase_reached:
        score += 0.34

    return round(_to_open_unit_interval(score), 4)


# ─────────────────────────────────────────────────────────────────
# Grader Registry
# ─────────────────────────────────────────────────────────────────

GRADERS: Dict[str, Callable[[Dict[str, Any], List[Dict[str, Any]]], float]] = {
    "task_easy":   grade_task_easy,
    "task_medium": grade_task_medium,
    "task_hard":   grade_task_hard,
}


# ─────────────────────────────────────────────────────────────────
# Task Runner (helper for inference.py and testing)
# ─────────────────────────────────────────────────────────────────

def run_task(
    task_name: str,
    env: HoneypotEnv,
    agent_fn: Callable[[HoneypotObservation], str],
) -> Dict[str, Any]:
    """
    Run a complete task episode with a given agent function.

    Args:
        task_name: one of "task_easy", "task_medium", "task_hard"
        env:       HoneypotEnv instance
        agent_fn:  callable(HoneypotObservation) -> str (returns honeypot_reply)

    Returns:
        dict with keys: task_name, score, step_rewards, history, env_state
    """
    obs = env.reset(task_name=task_name)
    done = False
    step_rewards: List[float] = []

    while not done:
        reply_text = agent_fn(obs)
        action = HoneypotAction(honeypot_reply=reply_text)
        obs, reward, done, info = env.step(action)
        step_rewards.append(reward)

    final_state = env.state()
    history = final_state["history"]

    grader = GRADERS.get(task_name, grade_task_medium)
    score = grader(final_state, history)

    return {
        "task_name": task_name,
        "score": score,
        "step_rewards": step_rewards,
        "history": history,
        "env_state": final_state,
    }
