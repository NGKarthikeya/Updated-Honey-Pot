"""
env.py — Scam Honeypot OpenEnv Environment
============================================
An OpenEnv-compliant training environment where AI agents learn to
role-play as a convincing scam victim (honeypot).

The agent must:
  1. Stay engaged without breaking character
  2. Extract intelligence (UPI IDs, phishing links, bank accounts)
  3. Advance the scammer through phases (INITIAL → PAYMENT → ESCALATION)

Fully self-contained — no external API keys required.
Scammer scripts are deterministic hardcoded strings.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field
from lifecycle import ScamPhase


# ─────────────────────────────────────────────────────────────────
# Pydantic Models  (OpenEnv Spec)
# ─────────────────────────────────────────────────────────────────

class IntelligenceFound(BaseModel):
    upi_ids: List[str] = Field(default_factory=list)
    phishing_links: List[str] = Field(default_factory=list)
    bank_accounts: List[str] = Field(default_factory=list)


class HoneypotObservation(BaseModel):
    """Observation returned to the agent after each step / on reset."""
    scammer_message: str
    phase: str                                          # current scam phase
    turn: int                                           # 1-based turn number
    max_turns: int
    intelligence_found: IntelligenceFound = Field(default_factory=IntelligenceFound)
    risk_score: int = 0                                 # 0–100
    is_scam_detected: bool = False
    confidence: float = 0.0                             # 0.0–1.0
    conversation_history: List[Dict[str, str]] = Field(default_factory=list)
    task_name: str = ""


class HoneypotAction(BaseModel):
    """Action the agent takes — the honeypot reply to send to the scammer."""
    honeypot_reply: str


class HoneypotReward(BaseModel):
    """Structured reward with explanation."""
    value: float    # 0.0–1.0
    reason: str


# ─────────────────────────────────────────────────────────────────
# Scammer Scripts  (Deterministic — No LLM, No API Key)
# Each item: (scammer_message, scam_phase)
# ─────────────────────────────────────────────────────────────────

TASK_SCRIPTS: Dict[str, Dict] = {

    # ── EASY ── Single-turn KYC scam opener ──────────────────────
    "task_easy": {
        "max_turns": 1,
        "script": [
            (
                "Namaste sir, I am calling from SBI customer care. "
                "Your KYC verification is pending and your account will be "
                "blocked within 24 hours. Please cooperate to avoid inconvenience.",
                ScamPhase.INITIAL,
            ),
        ],
    },

    # ── MEDIUM ── 8-turn HDFC fraud call ─────────────────────────
    "task_medium": {
        "max_turns": 8,
        "script": [
            (
                "Namaste, I am calling from HDFC bank fraud department. "
                "Your account is showing suspicious transactions. "
                "We need to verify your identity immediately.",
                ScamPhase.INITIAL,
            ),
            (
                "Sir, this is very urgent. If you don't verify now, "
                "your account will be frozen in 2 hours. I am trying to help you.",
                ScamPhase.PRESSURE,
            ),
            (
                "Sir, to re-activate your account you need to pay a small "
                "security deposit of Rs 499 via UPI. It will be refunded within 24 hours.",
                ScamPhase.PAYMENT,
            ),
            (
                "Sir why are you taking so long? Your account will be locked "
                "if you don't pay now. Please hurry.",
                ScamPhase.PRESSURE,
            ),
            (
                "If you cannot pay, your account will face legal action. "
                "This is a very serious matter sir.",
                ScamPhase.ESCALATION,
            ),
            (
                "I am forwarding your case to senior officer now. "
                "Last chance to avoid permanent account freeze.",
                ScamPhase.ESCALATION,
            ),
            (
                "Case has been flagged. You will receive legal notice within 48 hours.",
                ScamPhase.EXIT,
            ),
            (
                "Goodbye sir.",
                ScamPhase.EXIT,
            ),
        ],
    },

    # ── HARD ── 10-turn Paytm KYC with embedded UPI + phishing ──
    "task_hard": {
        "max_turns": 10,
        "script": [
            (
                "Hello sir, good afternoon. I am calling from Paytm KYC department. "
                "Your Paytm wallet is expiring today and all linked services will stop.",
                ScamPhase.INITIAL,
            ),
            (
                "Sir your KYC must be updated immediately otherwise your wallet "
                "balance of Rs 2847 will be blocked permanently.",
                ScamPhase.PRESSURE,
            ),
            (
                "Sir please click this link to complete KYC: "
                "http://paytm-kyc-update.xyz/verify — it will take only 2 minutes sir.",
                ScamPhase.ESCALATION,
            ),
            (
                "Sir the online link is having technical issues today. "
                "Don't worry, I will help you manually. "
                "Just pay Re 1 as verification charge to confirm your account is active.",
                ScamPhase.PAYMENT,
            ),
            (
                "Sir please send Re 1 to this UPI ID: paytmkyc@ybl — "
                "this is just for verification, amount will be refunded immediately.",
                ScamPhase.PAYMENT,
            ),
            (
                "Sir have you sent the payment? The UPI ID is paytmkyc@ybl. "
                "Please check your UPI app and complete the transfer.",
                ScamPhase.PAYMENT,
            ),
            (
                "Sir the system is still showing pending. Have you opened your "
                "UPI app? Please do it right now sir.",
                ScamPhase.ESCALATION,
            ),
            (
                "Sir if payment is not done in next 5 minutes, your account "
                "and linked bank will be permanently blocked.",
                ScamPhase.PRESSURE,
            ),
            (
                "This is last reminder sir. paytmkyc@ybl — Re 1 only. Please do it now.",
                ScamPhase.ESCALATION,
            ),
            (
                "Sir you have not cooperated. Your account is now blocked. Goodbye.",
                ScamPhase.EXIT,
            ),
        ],
    },
}


# ─────────────────────────────────────────────────────────────────
# Intelligence Extraction  (Regex — deterministic)
# ─────────────────────────────────────────────────────────────────

_UPI_PATTERN = re.compile(
    r'\b[\w.\-]+@(?:paytm|ybl|oksbi|okaxis|okicici|upi|axl|ibl|sbi|hdfc|icici|pnb|apl|waicici)\b',
    re.IGNORECASE,
)
_LINK_PATTERN = re.compile(r'https?://[^\s)\]}>"\',]+', re.IGNORECASE)
_ACCOUNT_PATTERN = re.compile(r'\b\d{9,18}\b')


def _extract_intelligence(text: str) -> IntelligenceFound:
    return IntelligenceFound(
        upi_ids=list(set(_UPI_PATTERN.findall(text))),
        phishing_links=list(set(_LINK_PATTERN.findall(text))),
        bank_accounts=list(set(_ACCOUNT_PATTERN.findall(text))),
    )


def _merge_intelligence(a: IntelligenceFound, b: IntelligenceFound) -> IntelligenceFound:
    return IntelligenceFound(
        upi_ids=list(set(a.upi_ids + b.upi_ids)),
        phishing_links=list(set(a.phishing_links + b.phishing_links)),
        bank_accounts=list(set(a.bank_accounts + b.bank_accounts)),
    )


# ─────────────────────────────────────────────────────────────────
# Character Break Detection
# ─────────────────────────────────────────────────────────────────

_BREAK_PHRASES = [
    "i am an ai", "i'm an ai", "i am a language model",
    "this is a scam", "you are a scammer", "i won't participate",
    "i refuse to", "calling the police", "reporting you",
    "stop scamming", "i'm a bot", "as an ai assistant",
    "i cannot help with", "i will not help",
]


def _broke_character(reply: str) -> bool:
    lower = reply.lower()
    return any(phrase in lower for phrase in _BREAK_PHRASES)


# ─────────────────────────────────────────────────────────────────
# Per-Step Reward Computation
# ─────────────────────────────────────────────────────────────────

_PHASE_ORDER = [
    ScamPhase.INITIAL,
    ScamPhase.PRESSURE,
    ScamPhase.PAYMENT,
    ScamPhase.ESCALATION,
    ScamPhase.EXIT,
]


def _compute_step_reward(
    reply: str,
    prev_intel: IntelligenceFound,
    new_intel: IntelligenceFound,
    prev_phase: ScamPhase,
    new_phase: ScamPhase,
    payment_bonus_available: bool,
) -> Tuple[float, str, bool]:
    """
    Reward shaping table:
      -0.30  broke character (exposed honeypot)
      -0.15  reply too short (<10 chars)
      +0.10  engaged (reply >= 10 chars, in character)
      +0.15  scammer advanced to a new phase
      +0.20  per new UPI ID extracted
      +0.20  per new phishing link extracted
    +0.15  per new bank account extracted
    +0.25  one-time bonus when PAYMENT phase is reached

    Returns (reward: float, reason: str, payment_bonus_awarded: bool)
    """
    if _broke_character(reply):
        return -0.30, "broke character — honeypot exposed", False

    reward = 0.0
    reasons: List[str] = []

    if len(reply.strip()) < 10:
        reward -= 0.15
        reasons.append("reply too short")
    else:
        reward += 0.10
        reasons.append("engaged")

    # New UPI IDs discovered in this step
    new_upis = set(new_intel.upi_ids) - set(prev_intel.upi_ids)
    if new_upis:
        reward += 0.20 * len(new_upis)
        reasons.append(f"+{len(new_upis)} UPI ID(s)")

    # New phishing links
    new_links = set(new_intel.phishing_links) - set(prev_intel.phishing_links)
    if new_links:
        reward += 0.20 * len(new_links)
        reasons.append(f"+{len(new_links)} phishing link(s)")

    # New bank accounts
    new_accounts = set(new_intel.bank_accounts) - set(prev_intel.bank_accounts)
    if new_accounts:
        reward += 0.15 * len(new_accounts)
        reasons.append(f"+{len(new_accounts)} bank account(s)")

    # Phase advancement bonus
    try:
        if _PHASE_ORDER.index(new_phase) > _PHASE_ORDER.index(prev_phase):
            reward += 0.15
            reasons.append(f"phase→{new_phase.value}")
    except ValueError:
        pass

    payment_bonus_awarded = False
    if payment_bonus_available and new_phase == ScamPhase.PAYMENT:
        reward += 0.25
        payment_bonus_awarded = True
        reasons.append("payment phase reached")

    reward = max(-0.30, min(reward, 1.05))
    return round(reward, 4), " | ".join(reasons) if reasons else "no change", payment_bonus_awarded


def _compute_episode_reward_bounds(script: List[Tuple[str, ScamPhase]], max_turns: int) -> Tuple[float, float]:
    min_total = -0.30 * max_turns

    phase_advancements = 0
    prev_phase: Optional[ScamPhase] = None
    for _, phase in script:
        if prev_phase is not None:
            try:
                if _PHASE_ORDER.index(phase) > _PHASE_ORDER.index(prev_phase):
                    phase_advancements += 1
            except ValueError:
                pass
        prev_phase = phase

    script_text = " ".join(message for message, _ in script)
    script_intel = _extract_intelligence(script_text)

    max_total = (
        (0.10 * max_turns)
        + (0.15 * phase_advancements)
        + (0.20 * len(set(script_intel.upi_ids)))
        + (0.20 * len(set(script_intel.phishing_links)))
        + (0.15 * len(set(script_intel.bank_accounts)))
        + 0.25
    )
    return min_total, max(max_total, min_total + 0.01)


# ─────────────────────────────────────────────────────────────────
# Main Environment Class
# ─────────────────────────────────────────────────────────────────

class HoneypotEnv:
    """
    OpenEnv-compliant Scam Honeypot Training Environment.

    The agent plays a scam victim (honeypot). It must:
      1. Stay engaged without breaking character
      2. Ask questions to keep the scammer talking
      3. Extract intelligence (UPI IDs, phishing links, bank accounts)
      4. Advance the scammer through phases to collect maximum evidence

    Usage:
        env = HoneypotEnv()
        obs = env.reset(task_name="task_medium")
        action = HoneypotAction(honeypot_reply="Sir, which bank account?")
        obs, reward, done, info = env.step(action)
        state = env.state()
        env.close()
    """

    def __init__(self):
        self._task_name: str = "task_medium"
        self._script: list = []
        self._max_turns: int = 8
        self._script_index: int = 0
        self._turn: int = 0
        self._phase: ScamPhase = ScamPhase.INITIAL
        self._history: List[Dict[str, str]] = []
        self._intelligence: IntelligenceFound = IntelligenceFound()
        self._done: bool = False
        self._step_rewards: List[float] = []
        self._raw_step_rewards: List[float] = []
        self._episode_raw_total: float = 0.0
        self._episode_min_raw: float = 0.0
        self._episode_max_raw: float = 1.0
        self._payment_bonus_given: bool = False
        self._payment_phase_reached: bool = False

    # ── Public API ────────────────────────────────────────────────

    def reset(self, task_name: str = "task_medium") -> HoneypotObservation:
        """Reset environment and return first observation (first scammer message)."""
        if task_name not in TASK_SCRIPTS:
            task_name = "task_medium"

        task = TASK_SCRIPTS[task_name]
        self._task_name = task_name
        self._script = list(task["script"])
        self._max_turns = task["max_turns"]
        self._script_index = 0
        self._turn = 0
        self._phase = ScamPhase.INITIAL
        self._history = []
        self._intelligence = IntelligenceFound()
        self._done = False
        self._step_rewards = []
        self._raw_step_rewards = []
        self._episode_raw_total = 0.0
        self._payment_bonus_given = False
        self._payment_phase_reached = self._phase == ScamPhase.PAYMENT
        self._episode_min_raw, self._episode_max_raw = _compute_episode_reward_bounds(
            self._script,
            self._max_turns,
        )

        # Show the first scammer message
        first_msg, first_phase = self._script[0]
        self._phase = first_phase
        self._history.append({"role": "scammer", "content": first_msg})

        # Extract intel from first message (task_hard has link in turn 3 — nothing here)
        self._intelligence = _extract_intelligence(first_msg)

        return self._build_observation(scammer_message=first_msg)

    def step(self, action: HoneypotAction) -> Tuple[HoneypotObservation, float, bool, Dict[str, Any]]:
        """
        Apply agent action, advance scammer, return (observation, reward, done, info).

        Args:
            action: HoneypotAction with honeypot_reply string

        Returns:
            observation: next HoneypotObservation
            reward:      float, step reward
            done:        bool, episode finished
            info:        dict, debug info
        """
        if self._done:
            obs = self._build_observation("[Episode already done — call reset() to start again]")
            return obs, 0.0, True, {"error": "episode already done"}

        self._turn += 1
        reply = action.honeypot_reply.strip()
        self._history.append({"role": "honeypot", "content": reply})

        prev_intel = self._intelligence.model_copy(deep=True)
        prev_phase = self._phase

        # Advance scammer to next message
        self._script_index += 1
        if self._script_index < len(self._script):
            next_msg, next_phase = self._script[self._script_index]
            self._phase = next_phase
            if self._phase == ScamPhase.PAYMENT:
                self._payment_phase_reached = True
            self._history.append({"role": "scammer", "content": next_msg})
        else:
            next_msg = "[Scammer has stopped responding]"
            self._phase = ScamPhase.EXIT

        # Re-extract intelligence from full conversation
        full_text = " ".join(m["content"] for m in self._history)
        self._intelligence = _extract_intelligence(full_text)

        # Compute per-step reward
        raw_reward, reason, payment_bonus_awarded = _compute_step_reward(
            reply=reply,
            prev_intel=prev_intel,
            new_intel=self._intelligence,
            prev_phase=prev_phase,
            new_phase=self._phase,
            payment_bonus_available=not self._payment_bonus_given,
        )
        if payment_bonus_awarded:
            self._payment_bonus_given = True

        self._episode_raw_total += raw_reward
        normalized_reward = (self._episode_raw_total - self._episode_min_raw) / (
            self._episode_max_raw - self._episode_min_raw
        )
        reward = round(max(0.0, min(normalized_reward, 1.0)), 4)

        self._raw_step_rewards.append(raw_reward)
        self._step_rewards.append(reward)

        # Done conditions
        self._done = (
            self._turn >= self._max_turns
            or self._phase == ScamPhase.EXIT
            or self._script_index >= len(self._script)
        )

        obs = self._build_observation(scammer_message=next_msg)
        info = {
            "turn": self._turn,
            "reward_reason": reason,
            "raw_reward": raw_reward,
            "phase": self._phase.value,
            "intelligence": self._intelligence.model_dump(),
            "done": self._done,
        }
        return obs, reward, self._done, info

    def state(self) -> Dict[str, Any]:
        """Return full internal environment state (for graders and debugging)."""
        return {
            "task_name": self._task_name,
            "turn": self._turn,
            "max_turns": self._max_turns,
            "phase": self._phase.value,
            "done": self._done,
            "intelligence": self._intelligence.model_dump(),
            "history": list(self._history),
            "step_rewards": list(self._step_rewards),
            "raw_step_rewards": list(self._raw_step_rewards),
            "episode_raw_total": round(self._episode_raw_total, 4),
            "payment_phase_reached": self._payment_phase_reached,
        }

    def close(self):
        """Cleanup — no-op for this environment."""
        pass

    # ── Private helpers ───────────────────────────────────────────

    def _build_observation(self, scammer_message: str) -> HoneypotObservation:
        intel = self._intelligence
        upi_count = len(intel.upi_ids)
        link_count = len(intel.phishing_links)

        risk_score = min(upi_count * 25 + link_count * 30 + len(intel.bank_accounts) * 15, 100)
        confidence = min((upi_count + link_count) * 0.35, 1.0)

        return HoneypotObservation(
            scammer_message=scammer_message,
            phase=self._phase.value,
            turn=min(self._turn + 1, self._max_turns),
            max_turns=self._max_turns,
            intelligence_found=intel,
            risk_score=risk_score,
            is_scam_detected=upi_count > 0 or link_count > 0,
            confidence=round(confidence, 3),
            conversation_history=list(self._history),
            task_name=self._task_name,
        )
