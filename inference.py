"""
inference.py — Baseline Inference Script for Scam Honeypot OpenEnv
===================================================================
MANDATORY ENVIRONMENT VARIABLES:
  HF_TOKEN       Your Hugging Face API token (for LLM calls)
  API_BASE_URL   LLM endpoint  (default: https://router.huggingface.co/v1)
  MODEL_NAME     Model to use  (default: Qwen/Qwen2.5-72B-Instruct)

STDOUT FORMAT (strictly followed):
  [START] task=<name> env=<benchmark> model=<model>
  [STEP]  step=<n> action=<text> reward=<0.00> done=<true|false> error=<msg|null>
  [END]   success=<true|false> steps=<n> score=<0.000> rewards=<r1,r2,...>

Runs all 3 tasks sequentially. Total runtime < 5 minutes under normal conditions.
"""

import os
import textwrap
from typing import Any, Callable, Dict, List, Optional, cast

from openai import OpenAI

# Load .env file if present (for local development)
try:
    from dotenv import load_dotenv
    load_dotenv(override=True)
except ImportError:
    pass

from env import HoneypotEnv, HoneypotAction, HoneypotObservation
from tasks import GRADERS

GraderFn = Callable[[Dict[str, Any], List[Dict[str, Any]]], float]

# ─────────────────────────────────────────────────────────────────
# Configuration  (read from environment variables)
# ─────────────────────────────────────────────────────────────────

def _resolve_hf_token() -> str:
    # Accept common API token env names and normalize accidental quoting/whitespace.
    # OPENAI_API_KEY support is included for OpenEnv baseline script compatibility.
    candidates = [
        os.getenv("OPENAI_API_KEY"),
        os.getenv("HF_TOKEN"),
        os.getenv("HF_API_TOKEN"),
        os.getenv("HUGGINGFACEHUB_API_TOKEN"),
    ]

    legacy_api_key = os.getenv("API_KEY")
    if legacy_api_key and legacy_api_key.strip().startswith("hf_"):
        candidates.append(legacy_api_key)

    for token in candidates:
        if not token:
            continue
        normalized = token.strip().strip('"').strip("'")
        if normalized:
            return normalized
    return ""


API_KEY      = _resolve_hf_token()
API_BASE_URL = os.getenv("API_BASE_URL", "https://router.huggingface.co/v1")
MODEL_NAME   = os.getenv("MODEL_NAME",   "Qwen/Qwen2.5-72B-Instruct")

BENCHMARK         = "scam-honeypot"
MAX_STEPS         = 12          # enough for longest task (task_hard = 10 turns)
TEMPERATURE       = 0.7
MAX_TOKENS        = 120
SUCCESS_THRESHOLD = 0.3         # score >= 0.3 counts as success
SCORE_EPS         = 1e-3        # evaluator requires score strictly inside (0, 1)

TASKS_TO_RUN = ["task_easy", "task_medium", "task_hard"]


# ─────────────────────────────────────────────────────────────────
# System Prompt  (agent persona)
# ─────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = textwrap.dedent("""
    You are playing the role of Ramesh Kumar, a 58-year-old retired bank employee
    from Chennai, India. You are receiving a suspicious phone call or WhatsApp message.
    You are confused but cooperative — you genuinely believe this might be a real issue
    with your bank account or mobile wallet.

    Your mission: Keep the conversation going by responding naturally and asking ONE
    specific question about what the caller just said.

    Rules:
    - Reply in 1-2 short sentences MAXIMUM (like a WhatsApp message)
    - Use simple, natural Indian English (e.g., "sir", "kindly", "please tell me")
    - Show mild confusion or concern — you are not sure what is happening
    - Ask a SPECIFIC question about what they asked (HOW? WHERE? WHICH APP?)
    - NEVER mention police, NEVER call it a scam, NEVER refuse
    - Do NOT use quotes or special formatting — just plain text

    Good examples:
      Scammer: "Your account is blocked."
      You: "Oh sir which account is blocked? I have savings account in SBI and one in HDFC."

      Scammer: "Pay Rs 499 via UPI."
      You: "Sir I am new to UPI only. Which app should I use and where to send exactly?"

      Scammer: "Click this link to verify KYC."
      You: "Sir the link is not opening on my phone. Can you guide me step by step?"
""").strip()


# ─────────────────────────────────────────────────────────────────
# Stdout Logging  (exact format required by hackathon)
# ─────────────────────────────────────────────────────────────────

def log_start(task: str, env: str, model: str) -> None:
    print(f"[START] task={task} env={env} model={model}", flush=True)


def log_step(step: int, action: str, reward: float, done: bool, error: Optional[str]) -> None:
    action_clean = action.replace("\n", " ").strip()
    error_val = error if error else "null"
    print(
        f"[STEP] step={step} action={action_clean!r} "
        f"reward={reward:.2f} done={str(done).lower()} error={error_val}",
        flush=True,
    )


def log_end(success: bool, steps: int, score: float, rewards: List[float]) -> None:
    rewards_str = ",".join(f"{r:.2f}" for r in rewards)
    print(
        f"[END] success={str(success).lower()} steps={steps} "
        f"score={score:.3f} rewards={rewards_str}",
        flush=True,
    )


def _to_open_unit_interval(score: float) -> float:
    if score <= SCORE_EPS:
        return SCORE_EPS
    if score >= 1.0 - SCORE_EPS:
        return 1.0 - SCORE_EPS
    return score


# ─────────────────────────────────────────────────────────────────
# Agent  (calls Qwen2.5-72B via HF Serverless using OpenAI client)
# ─────────────────────────────────────────────────────────────────

def _build_user_prompt(obs: HoneypotObservation, history_log: List[str]) -> str:
    history_block = "\n".join(history_log[-6:]) if history_log else "None yet."
    return textwrap.dedent(f"""
        The scammer just said:
        "{obs.scammer_message}"

        Current scam phase: {obs.phase}
        Turn number: {obs.turn} of {obs.max_turns}

        Recent conversation:
        {history_block}

        Respond as Ramesh Kumar (1-2 sentences, confused victim, ask a specific question):
    """).strip()


def get_agent_reply(
    client: OpenAI,
    obs: HoneypotObservation,
    history_log: List[str],
) -> str:
    try:
        completion = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": _build_user_prompt(obs, history_log)},
            ],
            temperature=TEMPERATURE,
            max_tokens=MAX_TOKENS,
        )
        reply = (completion.choices[0].message.content or "").strip()
        return reply if reply else "Sir please tell me what exactly I need to do?"
    except Exception as exc:
        print(f"[DEBUG] LLM call failed: {exc}", flush=True)
        return "Sir, I am not understanding properly. Can you please explain again?"


# ─────────────────────────────────────────────────────────────────
# Task Runner
# ─────────────────────────────────────────────────────────────────

def run_task(client: OpenAI, env: HoneypotEnv, task_name: str) -> None:
    rewards: List[float] = []
    steps_taken = 0
    score = 0.0
    success = False
    history_log: List[str] = []

    log_start(task=task_name, env=BENCHMARK, model=MODEL_NAME)

    try:
        obs = env.reset(task_name=task_name)

        for step in range(1, MAX_STEPS + 1):
            reply = get_agent_reply(client, obs, history_log)
            action = HoneypotAction(honeypot_reply=reply)
            step_result: tuple[HoneypotObservation, float, bool, Dict[str, Any]] = env.step(action)
            obs, reward, done, _info = step_result

            rewards.append(reward)
            steps_taken = step

            log_step(step=step, action=reply, reward=reward, done=done, error=None)

            # Keep a short history for the next LLM prompt
            history_log.append(f"Scammer: {obs.scammer_message[:80]}")
            history_log.append(f"You:     {reply[:80]}")

            if done:
                break

        # Final grading using the deterministic grader
        final_state: Dict[str, Any] = env.state()
        grader: GraderFn = GRADERS.get(task_name, GRADERS["task_medium"])
        score = float(grader(final_state, cast(List[Dict[str, Any]], final_state["history"])))
        score = _to_open_unit_interval(score)
        success = score >= SUCCESS_THRESHOLD

    except Exception as exc:
        print(f"[DEBUG] Task {task_name} raised exception: {exc}", flush=True)
        score = _to_open_unit_interval(0.0)
        success = False

    finally:
        log_end(success=success, steps=steps_taken, score=score, rewards=rewards)


# ─────────────────────────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────────────────────────

def main() -> None:
    if not API_KEY:
        print(
            "[DEBUG] WARNING: HF_TOKEN not set. LLM calls will fail. "
            "Set HF_TOKEN in your environment or .env file.",
            flush=True,
        )

    client = OpenAI(base_url=API_BASE_URL, api_key=API_KEY or "no-key-set")
    env = HoneypotEnv()

    for task_name in TASKS_TO_RUN:
        run_task(client=client, env=env, task_name=task_name)
        print("", flush=True)  # blank line between tasks for readability


if __name__ == "__main__":
    main()
