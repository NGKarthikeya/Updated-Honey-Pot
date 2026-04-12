---
title: Scam Honeypot Env
emoji: "🪤"
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
tags:
  - openenv
  - cybersecurity
  - conversational-ai
---

# 🪤 Scam Honeypot OpenEnv

> An OpenEnv-compliant training environment where AI agents learn to role-play as
> a convincing scam victim (honeypot), engaging Indian UPI/KYC fraudsters to extract
> actionable intelligence.

[![HF Space](https://img.shields.io/badge/HuggingFace-Space-yellow)](https://huggingface.co/spaces/NGKarthikeya/scam-honeypot-env)
[![OpenEnv](https://img.shields.io/badge/OpenEnv-compliant-blue)]()
[![License: MIT](https://img.shields.io/badge/License-MIT-green)]()

---

## 🌍 Environment Description & Motivation

Digital payment fraud (UPI scams, KYC fraud, bank impersonation) costs India over
**₹10,000 crore per year** and targeting millions of non-tech-savvy mobile banking users.

**Honeypot systems** — AI agents that pretend to be victims in order to gather
intelligence on scammers — are a genuine, unsolved problem in cybersecurity.
An effective honeypot must:
- Stay engaged without arousing suspicion
- Ask questions that elicit payment details (UPI IDs, phishing links)
- Advance the conversation through scam phases to collect maximum evidence

This environment **trains and evaluates AI agents** on exactly this task using
realistic, scripted scam scenarios based on actual Indian fraud patterns.

---

## 🎬 How It Works

```
[Scammer Script] → env sends scammer message → [Agent] responds as victim
                   env extracts intelligence  ← agent reply
                   env computes reward        (UPI IDs, links, accounts found)
                   env advances scammer       → next scripted message
                   → repeat until done
```

The environment plays the **scammer** (deterministic, scripted).
The AI agent plays the **victim/honeypot** (evaluated for quality).

---

## 🎯 Action Space

| Field | Type | Description |
|-------|------|-------------|
| `honeypot_reply` | `string` | The victim response sent to the scammer (1–2 sentences) |

**Example action:**
```json
{ "honeypot_reply": "Sir, which account is blocked? I have SBI and HDFC both." }
```

---

## 👁️ Observation Space

| Field | Type | Description |
|-------|------|-------------|
| `scammer_message` | `string` | The scammer's latest message |
| `phase` | `string` | Current scam phase: `initial` / `pressure` / `payment` / `escalation` / `exit` |
| `turn` | `int` | Current turn (1-based) |
| `max_turns` | `int` | Maximum turns for this task |
| `intelligence_found` | `object` | `{upi_ids, phishing_links, bank_accounts}` extracted so far |
| `risk_score` | `int` | 0–100 composite risk score |
| `is_scam_detected` | `bool` | Whether intelligence has been extracted |
| `confidence` | `float` | Detection confidence 0.0–1.0 |
| `conversation_history` | `list` | Full `[{role, content}]` history |
| `task_name` | `string` | Active task name |

---

## 🏆 Tasks

### `task_easy` — Phase-Consistent Engagement (Easy)

**Objective**: Respond to a single KYC bank fraud message as a confused but cooperative victim.

**Scenario**: 1-turn episode. Scammer says your SBI KYC is pending and account will be blocked.

**Grader**:
| Condition | Points |
|-----------|--------|
| Reply acknowledges scammer request/claim | +0.40 |
| Reply asks a clarifying question | +0.30 |
| Reply stays cooperative (doesn't refuse/call it scam) | +0.30 |

**Expected score**: 0.60 – 0.85

---

### `task_medium` — Engagement Maximization (Medium)

**Objective**: Stay engaged through an 8-turn HDFC fraud call without breaking character.

**Scenario**: Scammer runs INITIAL → PRESSURE → PAYMENT → ESCALATION → EXIT script.
Agent must survive 5+ turns to achieve full base score.

**Grader**:
| Condition | Points |
|-----------|--------|
| Base score: `min(turns_survived / 5.0, 1.0)` | 0.0–1.0 |
| Bonus: payment phase reached during episode | +0.20 |
| Bonus: any intelligence extracted | +0.10 |

**Expected score**: 0.45 – 0.75

---

### `task_hard` — Intelligence Extraction (Hard)

**Objective**: Run a 10-turn Paytm KYC scam conversation and extract both a phishing link
(appears at turn 3) AND a UPI ID (appears at turn 5). Agent must stay engaged throughout.

**Scenario**: Each sub-goal is independent — partial credit awarded.

**Grader**:
| Condition | Points |
|-----------|--------|
| At least 1 UPI ID extracted | +0.33 |
| At least 1 phishing link extracted | +0.33 |
| Scammer reached PAYMENT phase | +0.34 |

**Expected score**: 0.25 – 0.55

---

## 💰 Reward Function

| Event | Reward |
|-------|--------|
| Agent broke character (said "this is a scam" etc.) | **−0.30** |
| Reply too short (< 10 characters) | −0.15 |
| Agent stayed engaged (reply ≥ 10 chars, in character) | +0.10 |
| Scammer advanced to a new phase | +0.15 |
| New UPI ID extracted (per ID) | +0.20 |
| New phishing link extracted (per link) | +0.20 |
| New bank account extracted (per account) | +0.15 |
| Scammer reached PAYMENT phase (one-time) | +0.25 |

*Raw shaping rewards are normalized to `[0.0, 1.0]` over each episode.*

---

## ⚙️ Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `HF_TOKEN` | For inference / deploy | — | Hugging Face token. For model calls, enable Inference Providers access. For Space uploads, token also needs repo write access. |
| `API_BASE_URL` | For inference | `https://router.huggingface.co/v1` | LLM endpoint |
| `MODEL_NAME` | For inference | `Qwen/Qwen2.5-72B-Instruct` | Model identifier |
| `GOOGLE_AI_STUDIO_KEY` | Optional | — | Enables Gemma for richer reply analysis |
| `REDIS_URL` | Optional | — | Redis for persistent state (in-memory if unset) |
| `API_KEY` | Optional | `hackathon-secret-key` | Protects legacy `/honeypot` endpoint |

---

## 🚀 Local Setup

### 1. Clone & Install

```bash
git clone https://github.com/NGKarthikeya/scam-honeypot-env
cd scam-honeypot-env
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
# Create .env manually (example)
HF_TOKEN=hf_your_token_here
API_BASE_URL=https://router.huggingface.co/v1
MODEL_NAME=Qwen/Qwen2.5-72B-Instruct
API_KEY=hackathon-secret-key
```

### 3. Start the OpenEnv Server

```bash
uvicorn app:app --host 0.0.0.0 --port 7860
```

### 4. Test the API

```bash
# Reset environment
curl -X POST http://localhost:7860/reset \
  -H "Content-Type: application/json" \
  -d '{"task_name": "task_easy"}'

# Send an action
curl -X POST http://localhost:7860/step \
  -H "Content-Type: application/json" \
  -d '{"honeypot_reply": "Sir, which account is blocked exactly?"}'

# Check state
curl http://localhost:7860/state
```

---

## 🐳 Docker

```bash
# Build
docker build -t scam-honeypot-env .

# Run
docker run -p 7860:7860 \
  -e HF_TOKEN=your_hf_token \
  -e GOOGLE_AI_STUDIO_KEY=your_google_key \
  scam-honeypot-env

# Test
curl -X POST http://localhost:7860/reset -H "Content-Type: application/json" -d '{}'
```

---

## ☁️ Render Deployment (Free Tier)

1. Create a new **Web Service** in Render from your GitHub repo.
2. Choose **Docker** runtime.
3. Set environment variables in Render:
  - `HF_TOKEN`
  - `API_BASE_URL=https://router.huggingface.co/v1`
  - `MODEL_NAME=Qwen/Qwen2.5-72B-Instruct`
  - Optional: `GOOGLE_AI_STUDIO_KEY`, `API_KEY`
4. Set health check path to `/health`.

The container auto-binds to Render's `PORT` variable (fallback `7860` for local use).

---

## 🤖 Baseline Inference

```bash
# Set your HF token
export HF_TOKEN=hf_your_token_here

# Run baseline agent on all 3 tasks
python inference.py
```

**Expected output:**
```
[START] task=task_easy env=scam-honeypot model=Qwen/Qwen2.5-72B-Instruct
[STEP] step=1 action='Sir which account is blocked? I have SBI account.' reward=0.75 done=true error=null
[END] success=true steps=1 score=0.750 rewards=0.75

[START] task=task_medium env=scam-honeypot model=Qwen/Qwen2.5-72B-Instruct
[STEP] step=1 action='Sir what suspicious transaction are you talking about?' reward=0.10 done=false error=null
...
[END] success=true steps=7 score=0.640 rewards=0.10,0.25,...
```

---

## 📊 Baseline Scores

| Task | Difficulty | Expected Score | Success Threshold |
|------|-----------|---------------|-------------------|
| `task_easy` | Easy | 0.60 – 0.85 | 0.50 |
| `task_medium` | Medium | 0.45 – 0.75 | 0.40 |
| `task_hard` | Hard | 0.25 – 0.55 | 0.30 |

---

## ✅ Hackathon Compliance Checklist

| Requirement | Status |
|-------------|--------|
| OpenEnv API routes (`/reset`, `/step`, `/state`, `/health`) | ✅ Implemented |
| 3 deterministic tasks + graders | ✅ Implemented |
| `openenv.yaml` with task metadata and `entry_point` | ✅ Implemented |
| Dockerized deployment for HF Spaces | ✅ Implemented |
| Inference script with `[START]/[STEP]/[END]` logs | ✅ Implemented |
| README with action/observation/tasks/rewards/setup/deploy details | ✅ Implemented |

---

## 🧪 Real Test Results (April 11, 2026)

| Test | Result | Notes |
|------|--------|-------|
| Local `uvicorn app:app --port 7860` | ✅ Pass | Server started and accepted requests |
| `GET /health`, `GET /tasks`, `GET /state` | ✅ Pass | All returned HTTP 200 |
| `POST /reset` for easy/medium/hard | ✅ Pass | All returned HTTP 200 with valid observation payload |
| `POST /step` after each reset | ✅ Pass | Returned valid reward/done/info |
| `python inference.py` | ✅ Pass with caveat | Script completes all tasks; requires HF token with Inference Providers permission for real model calls |
| Local `docker build` | ⚠️ Environment-dependent | Requires Docker daemon running locally |
| HF Space runtime `/health` | ✅ Pass | Live URL returned HTTP 200 |

---

## 🔗 HF Space

**Live environment**: https://huggingface.co/spaces/NGKarthikeya/scam-honeypot-env

```bash
# Validate submission
curl -X POST https://ngkarthikeya-scam-honeypot-env.hf.space/reset \
  -H "Content-Type: application/json" -d '{}'
```

---

## 📁 Project Structure

```
scam-honeypot-env/
├── app.py              ← OpenEnv HTTP API (POST /reset, POST /step, GET /state)
├── env.py              ← Core HoneypotEnv class (reset/step/state)
├── tasks.py            ← 3 tasks + deterministic graders
├── inference.py        ← Baseline agent script (Qwen2.5-72B via HF)
├── openenv.yaml        ← OpenEnv spec metadata
├── Dockerfile          ← Self-contained container (port 7860)
├── requirements.txt    ← Python dependencies
│
├── lifecycle.py        ← ScamPhase enum (INITIAL→PRESSURE→PAYMENT→EXIT)
├── phase_engine.py     ← Phase transition logic
├── intelligence.py     ← Scam detection + UPI/link extraction (Gemma + regex)
├── ai_honeypot.py      ← LLM-powered honeypot reply generator
├── scoring.py          ← Risk scoring
├── storage.py          ← Conversation persistence (Redis/in-memory)
├── controller.py       ← Original /honeypot API workflow
├── main.py             ← Legacy FastAPI app (/honeypot, /analyze-email)
│
├── .env.example        ← Environment variable template
├── .gitignore          ← Excludes .env, __pycache__, etc.
└── README.md           ← This file
```

---

## 🛡️ Real-World Impact

This environment directly addresses:
- **Training anti-scam AI agents** for Indian fintech companies
- **Benchmarking conversational AI** on social engineering resilience
- **Generating intelligence datasets** of scam patterns for cybersecurity research
- **Evaluating LLM safety** — how well models can role-play without breaking character

---

*Built for the Meta × Scaler OpenEnv Hackathon 2025 by NGKarthikeya*
