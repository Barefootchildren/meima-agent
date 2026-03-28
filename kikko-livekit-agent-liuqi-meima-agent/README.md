# KiKKO Ramen & Poke — AI Voice Ordering Agent

AI phone agent that answers calls, takes food orders, handles reservations, and processes payments for KiKKO Ramen & Poke (Beaumont, TX). Built on LiveKit Agents SDK with real-time speech-to-speech AI.

## How It Works

```
Customer calls +1 (484) 850-4468
        │
        ▼
  LiveKit SIP Service
        │  creates a room per caller
        ▼
  KiKKO Voice Agent (AI)
  ├── Greets customer
  ├── Takes order (knows full menu, prices, required choices)
  ├── Handles poke bowl 6-step build
  ├── Places order via miaojieai API
  ├── Notifies owner (Telegram + SMS)
  ├── Tells pickup time (10-30 min)
  └── Hangs up
```

## What the Agent Can Do

| Capability | Details |
|-----------|---------|
| **Take phone orders** | Full menu: ramen, poke bowls, dinner specials, lunch bento, fried rice, bubble tea, etc. |
| **Required choices** | Asks one at a time: gyoza steamed/fried, rice choice, spicy warning, boba add-on, etc. |
| **Poke bowl build** | Walks through: size → base → proteins → mix-ins → sauce → toppings → crunch |
| **Lunch bento time gate** | Only offers Mon-Fri 11AM-3PM, suggests dinner specials outside hours |
| **Place order** | Calls miaojieai API, customer gets payment link |
| **Reservations** | Collects name, date, time, party size |
| **Transfer to manager** | When customer asks for a real person |
| **Background ambience** | Restaurant background sounds + keyboard typing during "thinking" |
| **Auto hang-up** | Says goodbye and ends call after order is placed |

## Tech Stack

| Component | Technology |
|-----------|-----------|
| **Framework** | [LiveKit Agents SDK](https://docs.livekit.io/agents/) v1.5 (Python) |
| **AI Model** | Amazon Nova Sonic 2.0 (target) / Google Gemini Realtime (current, has bugs) |
| **Telephony** | LiveKit SIP + LiveKit Phone Numbers |
| **Noise cancellation** | LiveKit BVCTelephony (for phone) / BVC (for web) |
| **Order backend** | miaojieai.com API (existing) |
| **Notifications** | Telegram Bot + SMS via webhook |
| **Deployment** | LiveKit Cloud |

---

## Getting Started

### Prerequisites

- Python 3.11+
- [uv](https://docs.astral.sh/uv/getting-started/installation/) package manager
- [LiveKit CLI](https://docs.livekit.io/home/cli/) — `brew install livekit-cli`
- LiveKit Cloud account — [cloud.livekit.io](https://cloud.livekit.io)
- AWS credentials with Bedrock Nova Sonic access (us-east-1)

### Setup

```bash
git clone https://github.com/jade0615/kikko-livekit-agent.git
cd kikko-livekit-agent

# Create .env.local from template
cp .env.example .env.local
# Edit .env.local — fill in all API keys (see Environment Variables below)

# Install dependencies
uv sync

# Download model files (VAD, noise cancellation)
uv run python agent.py download-files
```

### Run

```bash
# Terminal test (no phone needed)
uv run python agent.py console

# Dev mode (connects to LiveKit Cloud, accepts phone calls)
uv run python agent.py dev

# Production mode (full logging)
uv run python agent.py start
```

### Test by phone

Call **+1 (484) 850-4468** while agent is running in `dev` or `start` mode.

---

## Environment Variables

Create `.env.local` with:

```bash
# ── LiveKit Cloud ──
LIVEKIT_URL=wss://miaojie-d2bze6kt.livekit.cloud
LIVEKIT_API_KEY=
LIVEKIT_API_SECRET=

# ── AI Model (choose one) ──
# Option A: Amazon Nova Sonic (recommended)
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=
# Option B: Google Gemini (has intermittent bugs)
GOOGLE_API_KEY=

# ── KiKKO Backend ──
WEBHOOK_URL=https://kikko-sms-server-production.up.railway.app
STORE_ID=

# ── Notifications ──
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=

# ── Restaurant ──
TRANSFER_NUMBER=+14095548015
BOSS_PHONE=
OWNER_PHONE=
```

---

## Project Structure

```
kikko-livekit-agent/
├── agent.py            # Entry point: AgentServer, model config, background audio
├── kikko_agent.py      # KiKKOAgent: system prompt + 6 function tools
├── menu_data.py        # Full menu (115 items), fuzzy search, business hours, poke bowl options
├── pyproject.toml      # Dependencies
├── .env.example        # Environment variable template
├── SETUP_GUIDE.md      # Detailed Twilio SIP → LiveKit migration guide
└── README.md           # This file
```

### agent.py
- Creates `AgentSession` with AI model (Nova Sonic or Gemini)
- Detects SIP vs WebRTC for correct noise cancellation
- Sets up `BackgroundAudioPlayer` (restaurant ambience + typing sounds)
- Sends initial greeting

### kikko_agent.py
- `KiKKOAgent(Agent)` class with full system prompt (~14K chars)
- 6 function tools decorated with `@function_tool()`:
  - `search_menu(query)` — fuzzy match menu items
  - `place_order(items, total)` — POST to miaojieai API
  - `notify_order(order_summary, total)` — Telegram + SMS to owner
  - `make_reservation(name, date, time, party_size)` — booking API
  - `transfer_call()` — connect to restaurant manager
  - `end_call()` — hang up after business is done

### menu_data.py
- Complete menu: 115 items across 12 categories
- `CHOICE_REQUIREMENTS` — what to ask for each item (rice, protein, spice, etc.)
- `POKE_BOWL_OPTIONS` — bases, proteins, mix-ins, sauces, toppings, crunch
- `find_item(query)` — 4-tier fuzzy search (code → name → substring → SequenceMatcher)
- `is_open()` / `is_lunch_bento_available()` — timezone-aware (America/Chicago)

---

## TODO (Priority Order)

### P0 — Must fix before production
- [ ] **Switch to Amazon Nova Sonic** — Gemini has intermittent `1008 Operation not implemented` bug after function tool calls ([known Google issue](https://discuss.ai.google.dev/t/gemini-live-api-websocket-error-1008/114644))
- [ ] **Verify background audio works on phone** — OFFICE_AMBIENCE + KEYBOARD_TYPING configured but unverified
- [ ] **Verify end_call actually hangs up** — currently returns "CALL_ENDED" string, needs to disconnect SIP

### P1 — Important
- [ ] **STT accuracy for menu terms** — "eel sauce", "gyudon", etc. Test with Nova Sonic
- [ ] **Filler words during thinking** — Agent should say "mm-hmm", "OK" before long pauses
- [ ] **Pickup time from API** — Currently hardcoded "10-30 min", should use actual API response
- [ ] **End-to-end order test** — Place a real order, verify it shows in miaojieai backend + print

### P2 — Nice to have
- [ ] Voice selection / custom voice (ElevenLabs clone via half-cascade)
- [ ] Restaurant-specific background audio (instead of generic office ambience)
- [ ] Call recording and transcript logging
- [ ] Deploy to LiveKit Cloud (`lk agent create`)

---

## Switching to Nova Sonic

**Step 1:** Add AWS dependency
```bash
uv add "livekit-plugins-aws[realtime]"
```

**Step 2:** In `agent.py`, replace model:
```python
# Before (Gemini - buggy)
from livekit.plugins import google
session = AgentSession(
    llm=google.realtime.RealtimeModel(voice="Puck", temperature=0.8),
)

# After (Nova Sonic)
from livekit.plugins import aws
session = AgentSession(
    llm=aws.realtime.RealtimeModel.with_nova_sonic_2(
        voice="tiffany",           # warm female voice
        turn_detection="MEDIUM",   # balanced turn-taking
    ),
)
```

**Step 3:** Add AWS credentials to `.env.local`:
```bash
AWS_ACCESS_KEY_ID=AKIA...
AWS_SECRET_ACCESS_KEY=...
```

**Step 4:** Enable Nova Sonic in AWS Bedrock Console:
- Go to Amazon Bedrock → Model access → Enable "Amazon Nova Sonic"
- Region: us-east-1

---

## LiveKit CLI Reference

```bash
# Auth
lk cloud auth

# Phone numbers
lk number list
lk number search --country-code US --area-code 484

# SIP dispatch rules
lk sip dispatch list

# Active calls
lk room list

# Deploy
lk agent create
```

---

## KiKKO Store Info

| | |
|-|-|
| **Name** | KiKKO Ramen & Poke |
| **Address** | 3050 Dowlen Rd Suite N, Beaumont, TX 77706 |
| **Phone** | (409) 554-8015 |
| **Hours** | Mon-Thu 11AM-9:30PM, Fri-Sat 11AM-10PM, Sun 11AM-9:30PM |
| **Pickup** | 10-30 minutes |
| **Payment** | Online only (payment link sent to customer) |

---

## Cost Estimates

| Model | Per Call (5 min) | 500 calls/month |
|-------|-----------------|-----------------|
| Amazon Nova Sonic 2.0 | ~$0.10 | ~$50 |
| Google Gemini Realtime | ~$0.04 | ~$20 (unstable) |
| OpenAI Realtime | ~$0.48 | ~$240 |
| OpenAI Realtime Mini | ~$0.30 | ~$150 |

---

Built by Open Media Inc. / MiaoJieAI
