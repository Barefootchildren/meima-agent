# KiKKO Ramen -- LiveKit + Gemini Realtime Setup Guide

This guide walks through migrating KiKKO Ramen's phone agent from Retell to LiveKit Agents + Gemini Realtime. The existing Twilio phone number +1 (409) 297-5749 will be reconfigured to point to LiveKit SIP instead of Retell.

---

## Prerequisites

| Requirement | Where to get it |
|-------------|-----------------|
| LiveKit Cloud account | https://cloud.livekit.io (free Build plan works to start) |
| Google API Key with Gemini access | https://aistudio.google.com/apikey |
| Twilio account (existing) | https://console.twilio.com |
| Python 3.11+ | https://www.python.org/downloads/ |
| uv package manager | https://docs.astral.sh/uv/getting-started/installation/ |
| LiveKit CLI (`lk`) | See Step 1 below |

---

## Step 1: Install LiveKit CLI

```bash
# macOS (Homebrew)
brew install livekit-cli

# Authenticate with LiveKit Cloud (opens browser)
lk cloud auth
```

After authentication, set your default project:

```bash
# List linked projects
lk project list

# Set the default project for this work
lk project set-default "<your-project-name>"
```

Verify the CLI is working:

```bash
lk --version
```

---

## Step 2: Set up environment

Navigate to the project directory:

```bash
cd ~/Downloads/kikko-livekit-agent
```

Copy the example env file and fill in your credentials:

```bash
cp .env.example .env.local
```

Get your LiveKit credentials (auto-fills from your linked project):

```bash
lk app env
```

Edit `.env.local` with the following values:

```env
# LiveKit credentials (from `lk app env`)
LIVEKIT_URL=wss://YOUR_PROJECT.livekit.cloud
LIVEKIT_API_KEY=APIxxxxxxxx
LIVEKIT_API_SECRET=xxxxxxxxxxxxxxxxxxxxxxxx

# Google Gemini API key
GOOGLE_API_KEY=AIzaSy...

# Store configuration
STORE_ID=<kikko-store-id>

# miaojieai API (for menu/order functions)
MIAOJIEAI_API_BASE=https://miaojieai.com/api

# Twilio (for SMS notifications, if needed)
TWILIO_ACCOUNT_SID=ACxxxxxxxxxx
TWILIO_AUTH_TOKEN=xxxxxxxxxx
TWILIO_PHONE_NUMBER=+14092975749

# Telegram notifications (if needed)
TELEGRAM_BOT_TOKEN=<bot-token>
TELEGRAM_CHAT_ID=<chat-id>
```

---

## Step 3: Install dependencies

```bash
# Install Python dependencies
uv sync

# Download required model files (VAD, turn detector, noise cancellation)
uv run agent.py download-files
```

---

## Step 4: Test locally

### Terminal test (console mode)

Talk to the agent directly in your terminal -- no phone or browser needed:

```bash
uv run agent.py console
```

### Web playground test (dev mode)

Run the agent in development mode and connect via the LiveKit Agents Playground in your browser:

```bash
uv run agent.py dev
```

The CLI prints a URL to the playground. Open it in your browser to speak with the agent. Make sure the **Agent name** matches what is defined in your agent code (e.g., `kikko-agent`).

---

## Step 5: Configure Twilio SIP to LiveKit

There are two options for routing Twilio calls to LiveKit. **Option A (TwiML Bin)** is simpler and good for testing. **Option B (Elastic SIP Trunking)** is recommended for production because it supports SIP REFER (call transfers) and outbound calls.

### Option A: TwiML Bin (simpler, good for testing)

This uses Twilio Programmable Voice with a TwiML Bin to redirect calls via SIP to LiveKit.

> Note: This method does NOT support SIP REFER (cold transfer) or outbound calls. If you need those features, use Option B.

**Step A1.** Go to your Twilio Console: https://console.twilio.com/us1/develop/twiml-bins/twiml-bins

**Step A2.** Create a new TwiML Bin named "KiKKO LiveKit SIP" with this content:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Dial>
    <Sip username="kikko-sip-user" password="YOUR_CHOSEN_PASSWORD">
      sip:+14092975749@YOUR_PROJECT.sip.livekit.cloud;transport=tcp
    </Sip>
  </Dial>
</Response>
```

Replace:
- `YOUR_PROJECT.sip.livekit.cloud` with your actual LiveKit SIP host (found on your LiveKit Cloud Project Settings page)
- `kikko-sip-user` and `YOUR_CHOSEN_PASSWORD` with credentials you choose (these must match the inbound trunk in Step 6)

**Step A3.** Go to Twilio phone number management: https://console.twilio.com/us1/develop/phone-numbers/manage/incoming

**Step A4.** Select **+1 (409) 297-5749**

**Step A5.** Under **Voice Configuration**, set **"A call comes in"** to **TwiML Bin** and select the "KiKKO LiveKit SIP" bin you just created.

**Step A6.** Keep the **Fallback URL** pointing to the existing Twilio Serverless fallback:
```
https://kikko-fallback-8274-prod.twil.io/fallback
```

**Step A7.** Save.

---

### Option B: Elastic SIP Trunking (recommended for production)

This method creates a proper SIP trunk in Twilio that routes calls to LiveKit. It supports SIP REFER for call transfers and can also handle outbound calls.

**Step B1.** Install the Twilio CLI (if not already installed):

```bash
# macOS
brew tap twilio/brew && brew install twilio
```

**Step B2.** Create a SIP trunk:

```bash
twilio api trunking v1 trunks create \
  --friendly-name "KiKKO Ramen LiveKit" \
  --domain-name "kikko-ramen.pstn.twilio.com"
```

Copy the trunk SID from the output (starts with `TK`).

**Step B3.** Configure the trunk for inbound calls -- set the origination URI to your LiveKit SIP endpoint:

```bash
twilio api trunking v1 trunks origination-urls create \
  --trunk-sid <TRUNK_SID> \
  --friendly-name "LiveKit SIP URI" \
  --sip-url "sip:YOUR_PROJECT.sip.livekit.cloud;transport=tcp" \
  --weight 1 --priority 1 --enabled
```

Replace `YOUR_PROJECT.sip.livekit.cloud` with your actual LiveKit SIP host from the Project Settings page.

**Step B4.** Associate the phone number with the trunk:

```bash
# Find your phone number SID
twilio phone-numbers list

# Associate the number with the trunk
twilio api trunking v1 trunks phone-numbers create \
  --trunk-sid <TRUNK_SID> \
  --phone-number-sid <PHONE_NUMBER_SID>
```

**Step B5.** (Optional) For outbound calls, configure termination credentials:
1. Go to Twilio Console > Voice > Credential lists
2. Create a new credential list with a username and password
3. Go to Elastic SIP Trunking > Manage > Trunks > select your trunk
4. Under Termination > Authentication > Credential Lists, add the credential list

---

## Step 6: Create LiveKit inbound trunk

This tells LiveKit to accept incoming SIP calls for the KiKKO phone number.

Create a file named `inbound-trunk.json`:

**If using Option A (TwiML Bin)** -- username/password auth is required:

```json
{
  "trunk": {
    "name": "KiKKO Ramen inbound",
    "numbers": ["+14092975749"],
    "authUsername": "kikko-sip-user",
    "authPassword": "YOUR_CHOSEN_PASSWORD",
    "krispEnabled": true
  }
}
```

> The username and password MUST match what you put in the TwiML Bin in Step 5A.

**If using Option B (Elastic SIP Trunking)** -- no auth needed (Twilio handles it via IP):

```json
{
  "trunk": {
    "name": "KiKKO Ramen inbound",
    "numbers": ["+14092975749"],
    "krispEnabled": true
  }
}
```

> `krispEnabled: true` activates Krisp AI noise cancellation on the incoming audio, which significantly improves speech recognition quality for phone calls.

Create the trunk:

```bash
lk sip inbound create inbound-trunk.json
```

Copy the trunk ID from the output. Verify it was created:

```bash
lk sip inbound list
```

---

## Step 7: Create dispatch rule

The dispatch rule tells LiveKit what to do when a call comes in. This rule creates an individual room for each caller and dispatches the KiKKO agent to handle the call.

Create a file named `dispatch-rule.json`:

```json
{
  "dispatch_rule": {
    "rule": {
      "dispatchRuleIndividual": {
        "roomPrefix": "kikko-call-"
      }
    },
    "name": "KiKKO Ramen dispatch",
    "roomConfig": {
      "agents": [{
        "agentName": "kikko-agent"
      }]
    }
  }
}
```

> The `agentName` must match the name used in your agent code's `@server.rtc_session(agent_name="kikko-agent")` decorator.

Create the dispatch rule:

```bash
lk sip dispatch create dispatch-rule.json
```

If you have other inbound trunks and want this rule to only match the KiKKO trunk, use the `--trunks` flag:

```bash
lk sip dispatch create dispatch-rule.json --trunks "<trunk-id-from-step-6>"
```

Verify:

```bash
lk sip dispatch list
```

---

## Step 8: Deploy to LiveKit Cloud

When you are satisfied with local testing, deploy the agent to LiveKit Cloud.

```bash
# First deployment -- registers the agent and deploys
lk agent create
```

This will:
1. Create a `livekit.toml` config file if one does not exist
2. Generate a `Dockerfile` if one does not exist
3. Upload your code to LiveKit Cloud
4. Build a container image
5. Deploy the agent

For subsequent deployments after code changes:

```bash
lk agent deploy
```

Monitor your deployment:

```bash
# Check agent status
lk agent status

# Tail logs
lk agent logs
```

### Managing secrets in LiveKit Cloud

Your `.env.local` secrets need to be uploaded to LiveKit Cloud so the deployed agent can access them:

```bash
# Upload secrets
lk agent secret set GOOGLE_API_KEY "AIzaSy..."
lk agent secret set MIAOJIEAI_API_BASE "https://miaojieai.com/api"
lk agent secret set STORE_ID "<kikko-store-id>"
# ... add all required secrets
```

LiveKit Cloud injects these as environment variables at runtime.

---

## Step 9: Test end-to-end

1. Call **+1 (409) 297-5749** from any phone
2. The call should route: Twilio > SIP > LiveKit > KiKKO Agent (Gemini Realtime)
3. The agent should greet you and be ready to take orders

### Troubleshooting checklist

- [ ] `lk agent status` shows the agent is running
- [ ] `lk sip inbound list` shows the trunk with the correct phone number
- [ ] `lk sip dispatch list` shows the dispatch rule with the correct agent name
- [ ] The agent name in the dispatch rule matches the agent name in your code
- [ ] If using TwiML Bin (Option A): the username/password match between TwiML and inbound trunk
- [ ] If using Elastic SIP (Option B): the origination URI points to the correct LiveKit SIP host
- [ ] Twilio Fallback URL is still set to `https://kikko-fallback-8274-prod.twil.io/fallback`
- [ ] Check `lk agent logs` for errors

---

## Rollback Plan

If anything goes wrong after the migration, revert the Twilio phone number to the original Retell-based routing:

### If using Option A (TwiML Bin):
1. Go to Twilio Console > Phone Numbers > +1 (409) 297-5749
2. Change **"A call comes in"** back to **Webhook**
3. Set the Voice URL to:
   ```
   https://kikko-sms-server-production.up.railway.app/twilio/incoming
   ```
4. Save

### If using Option B (Elastic SIP Trunking):
1. Go to Twilio Console > Elastic SIP Trunking > Trunks
2. Disassociate the phone number from the LiveKit trunk
3. Reconfigure the phone number's voice webhook to:
   ```
   https://kikko-sms-server-production.up.railway.app/twilio/incoming
   ```
4. Save

The original Retell-based agent on Railway (`agent_24326decdd73e1f1508b363b7d`, CF v44) stays running and requires no changes. Reverting the Twilio config instantly restores the old system.

---

## Architecture Diagram

```
Customer Phone Call
       |
       v
Twilio (+1 409-297-5749)
       |
       | SIP (TCP)
       v
LiveKit SIP Service (LiveKit Cloud)
       |
       | WebRTC
       v
LiveKit Room (kikko-call-xxxx)
       |
       v
KiKKO Agent (Gemini Realtime)
       |
       | function_tool calls
       v
+---------------------------+
| miaojieai API (menu/cart) |
| Telegram (notifications)  |
| Twilio SMS (confirmations)|
+---------------------------+
```

### How it differs from the current Retell setup

```
BEFORE (current):
  Phone -> Twilio -> time-routing -> SIP -> Retell -> Conversation Flow v44 -> webhook (Railway)

AFTER (migration):
  Phone -> Twilio -> SIP -> LiveKit SIP -> LiveKit Room -> Gemini Realtime Agent
```

Key difference: Business hours routing is handled by the agent itself (not Twilio TwiML anymore). The agent checks the current time and responds accordingly.

---

## Cost Estimate

### Per-minute breakdown (using Gemini 2.5 Flash Native Audio)

| Component | Cost per minute | Notes |
|-----------|----------------|-------|
| Gemini Realtime (audio) | ~$0.0144 | 960 audio input + 960 audio output tokens/min |
| LiveKit Agent session | $0.01 | Hosted agent on LiveKit Cloud |
| LiveKit Third-party SIP | $0.004 | Bringing Twilio as SIP provider |
| Twilio (external) | ~$0.008 | Twilio's own per-minute charge |
| **Total per minute** | **~$0.036** | |

### Monthly estimate (assuming 500 calls, avg 5 min each = 2,500 min)

| Item | Monthly cost |
|------|-------------|
| Gemini Realtime | ~$36 |
| LiveKit Agent + SIP | ~$35 |
| Twilio | ~$20 |
| LiveKit Cloud plan | $0 (Build plan, 1000 agent min free) |
| **Total (500 calls)** | **~$91/mo** |

> For higher volumes, the LiveKit Ship plan ($50/mo) includes 5,000 agent session minutes. Beyond that, additional minutes are $0.01/min.

> Using your own Google API key for Gemini (not LiveKit Inference) means the Gemini cost is billed by Google directly, not through LiveKit.

---

## Important Notes

1. **Retell stays running as fallback.** The existing Retell agent (`agent_24326decdd73e1f1508b363b7d`, CF v44) on Railway continues to run. If LiveKit has issues, switch the Twilio config back (see Rollback Plan).

2. **Twilio Fallback URL.** Keep the Twilio Fallback URL pointing to the existing Twilio Serverless function at `https://kikko-fallback-8274-prod.twil.io/fallback`. If the primary SIP connection fails, Twilio falls back to this.

3. **Business hours routing.** In the current setup, Twilio handles time-based routing. With LiveKit, the agent itself handles business hours logic -- checking the current time and adjusting its behavior (e.g., informing callers the restaurant is closed and offering to take a message).

4. **Old Retell number.** The old Retell-assigned number +1 (254) 321-3061 can be released after the migration is confirmed stable.

5. **Noise cancellation.** Krisp noise cancellation is enabled at the trunk level (`krispEnabled: true`). Additionally, the agent code should use `noise_cancellation.BVCTelephony()` for SIP participants for best results.

6. **Agent naming.** The agent name in your code (`agent_name="kikko-agent"`) must exactly match the `agentName` in the dispatch rule. If they don't match, calls will connect but no agent will join the room.

---

## Useful CLI Commands Reference

```bash
# SIP trunk management
lk sip inbound list                    # List all inbound trunks
lk sip inbound create <file.json>      # Create inbound trunk
lk sip inbound delete <trunk-id>       # Delete inbound trunk

# Dispatch rule management
lk sip dispatch list                   # List all dispatch rules
lk sip dispatch create <file.json>     # Create dispatch rule
lk sip dispatch delete <rule-id>       # Delete dispatch rule

# Agent management
lk agent create                        # First deployment
lk agent deploy                        # Subsequent deployments
lk agent status                        # Check agent status
lk agent logs                          # Tail agent logs

# Project management
lk cloud auth                          # Authenticate with LiveKit Cloud
lk project list                        # List linked projects
lk project set-default "<name>"        # Set default project

# Secrets management
lk agent secret set KEY "value"        # Set a secret
lk agent secret list                   # List secrets (names only)
lk agent secret delete KEY             # Delete a secret
```
