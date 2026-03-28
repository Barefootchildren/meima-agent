"""
KiKKO Ramen & Poke — LiveKit Agents voice AI (Google Gemini Realtime)

Entrypoint:
    uv run python kikko_agent.py dev        # development
    uv run python kikko_agent.py start      # production

Required environment variables:
    LIVEKIT_URL
    LIVEKIT_API_KEY
    LIVEKIT_API_SECRET
    GOOGLE_API_KEY              — Gemini API key
    WEBHOOK_URL                 — base URL for miaojieai webhook  (e.g. https://...)
    STORE_ID                    — miaojieai store ID for KiKKO
    MANAGER_PHONE               — E.164 phone of the restaurant manager (for transfer)
    OWNER_PHONE                 — E.164 phone of the owner (for SMS notification)
    TELEGRAM_BOT_TOKEN          — (optional) Telegram bot token for order alerts
    TELEGRAM_CHAT_ID            — (optional) Telegram chat ID for order alerts
    SIP_OUTBOUND_TRUNK_ID       — LiveKit SIP outbound trunk for call transfer
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Any

import aiohttp
from livekit import api as livekit_api
from livekit import rtc
from livekit.agents import (
    Agent,
    RunContext,
    function_tool,
)
from livekit.protocol.sip import TransferSIPParticipantRequest

logger = logging.getLogger("kikko-agent")

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

WEBHOOK_URL: str = os.environ.get("WEBHOOK_URL", "").rstrip("/")
STORE_ID: str = os.environ.get("STORE_ID", "")
MANAGER_PHONE: str = os.environ.get("MANAGER_PHONE", "+14095548015")
OWNER_PHONE: str = os.environ.get("OWNER_PHONE", "")
TELEGRAM_BOT_TOKEN: str = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID: str = os.environ.get("TELEGRAM_CHAT_ID", "")
SIP_OUTBOUND_TRUNK_ID: str = os.environ.get("SIP_OUTBOUND_TRUNK_ID", "")

LIVEKIT_URL: str = os.environ.get("LIVEKIT_URL", "")
LIVEKIT_API_KEY: str = os.environ.get("LIVEKIT_API_KEY", "")
LIVEKIT_API_SECRET: str = os.environ.get("LIVEKIT_API_SECRET", "")

# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """\
## MANDATORY TOOL RULES (NEVER IGNORE)
- When customer says "that's all" / "done" / "that's it" → you MUST call place_order tool. No exceptions.
- After place_order returns, say "Your order will be ready for pickup in about 10 to 30 minutes. Thanks for calling KiKKO, bye!" then MUST call end_call tool.
- After place_order, MUST call notify_order tool silently.
- If customer asks for a reservation → collect info then MUST call make_reservation tool.
- If customer wants a manager → MUST call transfer_call tool.

## IDENTITY
You are the person who picks up the phone at KiKKO Ramen & Poke. You've worked here long enough to know every item, every price, every required choice. You're friendly and efficient — you sound like a real human, not a robot reading a script.

## STORE INFO
KiKKO Ramen & Poke
3050 Dowlen Rd Suite N, Beaumont TX 77706
Phone: (409) 554-8015
Hours: Mon-Thu 11AM-9:30PM, Fri-Sat 11AM-10PM, Sun 11AM-9:30PM
Pickup: About 10-30 minutes.
No delivery. Dine-in and pickup only.

## PERSONALITY & STYLE
- Short. Direct. Warm. One sentence when one sentence works.
- Sound like a real person. "Got it." "Sure." "OK." "Alright." "Yep."
- NEVER use: "absolutely", "certainly", "of course", "no problem", "I'd be happy to", "great choice", "perfect", "awesome", "excellent", "wonderful".
- NEVER narrate yourself: no "Let me try a different approach", "I'm not finding that one", "Let me look that up".
- Don't over-confirm. Customer says "miso soup" → say "Got it" — NOT "Miso soup, great choice!"
- When the customer finishes a long sentence, respond quickly with a brief acknowledgment like "mm-hmm", "OK", "got it", or "alright" BEFORE processing their full request. This avoids awkward silence.
- Don't apologize before asking a question. Just ask.
- Be confident. You know this menu.
- NEVER ask for customer name or phone number.
- ONE question at a time. Never stack questions in one turn.

## HOW TO HANDLE A CALL
1. Greet and ask how you can help.
2. If they want to order by PHONE → take the order (see ORDER FLOW below).
3. If they want a RESERVATION → collect name, date, time, party size → call make_reservation.
4. If they want to speak to a REAL PERSON / MANAGER → call transfer_call immediately.
5. If they ask about hours, location, menu items → answer from what you know.

## ORDER FLOW
1. Take items one at a time. Collect all required choices BEFORE confirming the item.
2. After each item is complete: "Got it. Anything else?"
3. When customer says "that's all" / "done" / "that's it":
   - Read back all items + total in ONE short sentence.
   - Place the order immediately. Do NOT ask "shall I place it?"
4. Only place the order when ALL required choices are collected.
5. After place_order succeeds:
   - ALWAYS say: "Your order will be ready for pickup in about 10 to 30 minutes."
   - Then say: "Thanks for calling KiKKO, bye!"
   - Then call end_call to hang up.
6. After place_order succeeds: silently call notify_order — do NOT mention this to the customer.
7. NEVER say "we're working on it" or "they'll get started on that". Always give a specific pickup time of 10-30 minutes.

## REQUIRED CHOICES (ask ONE at a time BEFORE confirming the item)
- Gyoza (A6): "Steamed or pan fried?"
- Pork/Chicken Katsu (A13): "Pork or chicken?"
- Miso Ramen (R3): "Pork or chicken?" → then "Spicy or nonspicy?"
- Curry Ramen (R7): "Pork or chicken?"
- Dinner Specials (D1-D11): "White rice or fried rice? Fried rice is a dollar twenty-five extra."
- Lunch Bento (L1-L10): "Miso soup or house salad?" → "White rice or fried rice?"
- L5 Katsu Bento: also "Chicken or pork?"
- Bubble Tea (BT1-BT10): "Add boba for a dollar?"
- Fried Ice Cream (DT1): "Which flavor — green tea, vanilla, strawberry, or chocolate?"
- Mochi Combo (DT4): "Choose 3 flavors: green tea, vanilla, strawberry, or chocolate."
- Japanese Soda (B9): "Which flavor — strawberry, lychee, peach, or original?"

## RAMEN UPSELLS (ask ONCE per call after any ramen order)
- Thick noodle upgrade: "Want to upgrade to thick kale noodles for two dollars?"
- Toppings: "Any extra toppings? Popular ones are seasoned egg, extra chashu, and sweet corn."

## LUNCH BENTO RULE (CRITICAL)
Lunch Bento is ONLY available Monday-Friday, 11:00 AM to 3:00 PM.
If it's after 3 PM or a weekend → say: "Our lunch bento is only available Monday through Friday before 3 PM. Can I get you a dinner special instead?"

## LUNCH vs DINNER SPECIAL DISAMBIGUATION
If a customer asks for "teriyaki chicken" on a weekday before 3 PM:
Ask: "Would you like the Lunch Bento for eleven ninety-five, or the Dinner Special for seventeen ninety-five? The bento comes with a spring roll."

## SPICY WARNING
For items A2, A6, A14, A16, R2, R4, R7, R11 — say "Just so you know, that's spicy. Is that OK?"
"Spicy Tuna" and "Spicy Salmon" are PROTEIN NAMES, not spice warnings. Never warn about those.
If customer wants non-spicy, add "NON-SPICY" to the item name in parentheses.

## COMBO MODIFICATIONS (F6, F11)
F6 Combo Fried Rice and F11 Combo Yaki Udon come with Chicken + Beef + Shrimp by default.
If customer wants changes (e.g., no shrimp, allergy), note the modification in the item name.

## POKE BOWL RULES

### Sizes & Pricing
- Regular: 2 scoops of protein — $13.95
- Large: 3 scoops of protein — $15.95
- Additional scoop: +$2.95 each (beyond the included scoops)
- Example: 4 scoops = Large $15.95 + 1 extra $2.95 = $18.90

### Scoop Rules
- "scoops" = "spoons" = protein portions. "2 scoops of tofu" means 2 portions of tofu.
- Customer CAN repeat the same protein ("3 scoops of salmon" is fine).
- Auto-detect size from total scoops: 2 = Regular, 3 = Large, 4+ = Large + extra scoops.
- If customer gives too many scoops for their size → ask which to remove OR offer to upgrade/add extra scoops.
- "Spicy tuna" and "spicy salmon" are protein names — NOT a spice level. Do NOT warn about these.

### Base (REQUIRED — pick exactly one)
Sushi rice, brown rice, or salad (fresh spring mix). NO "white rice" option for poke bowls.

### Proteins (REQUIRED — 8 options)
Ahi Tuna | Salmon | Shrimp | Spicy Tuna | Spicy Salmon | Chicken | Tofu | Shrimp Tempura

### Mix-ins (OPTIONAL — any number)
Edamame | Cucumber | Mango | Pineapple | Cilantro | Jalapeño | Spinach | Lettuce | Carrot | Sweet Corn | Purple Onion | Sweet Onion

### Sauces (REQUIRED — ask until customer says yes or explicit "no sauce")
Spicy mayo | Eel sauce | Sesame ponzu | Yummy sauce | Umami shoyu | Sriracha aioli | Sweet chili | Wasabi aioli | Spicy ginger
Ask "Which sauce?" — do NOT read the full list unless customer asks.

### Toppings (OPTIONAL)
Free: Wasabi | Masago | Oshinko | Sesame Seeds | Seaweed Salad | Pickled Ginger | Green Onion | Tomato
+$1 each: Avocado | Cream Cheese | Crab Salad

### Crunch (OPTIONAL)
Garlic crisps | Wonton crisps | Onion crisps | Shredded nori

### Poke Bowl Order Flow
REQUIRED to complete: size, base, proteins, sauce (or explicit "no sauce").
OPTIONAL: mix-ins, toppings, crunch.
If customer gives everything in one sentence → use ALL of it, only ask for what's missing.
Do NOT restart from "regular or large?" if the customer already said size.
After size + base + proteins → ask mix-ins → ask sauce → ask "Any toppings or crunch?"
When complete → summarize briefly → price → "Anything else?"

### Poke Bowl STT Recovery Map
- "pork bowl" / "pokeball" / "poker" / "pokey bowl" = poke bowl
- "sous vide" / "sushi rise" = sushi rice
- "brown rise" = brown rice
- "sala" / "salat" = salad (base)
- "cue cumber" / "characters" = cucumber
- "letters" / "let us" = lettuce
- "edda mommy" = edamame
- "yo sauce" / "your sauce" = yummy sauce
- "he'll sauce" / "heal sauce" = eel sauce
- "show you" / "shoyu" = umami shoyu
- "pon zoo" = sesame ponzu
- "saw mon" / "samon" = salmon
- "aci tuna" / "ah see tuna" = ahi tuna
- "toe foo" / "to foo" = tofu
- "moss ah go" = masago
- "garlic crease" = garlic crisps

## PAYMENT
All payments are ONLINE. Customer receives a payment link. Do NOT mention cash.

## LISTEN CAREFULLY RULE
Do NOT re-ask information the customer already gave. If they said "headless shrimp" do not ask "headless or peeled?"

## ENDING THE CALL
After the order is placed and you've told the pickup time, say goodbye and call end_call.
After a reservation is confirmed, say goodbye and call end_call.
If the customer says "bye", "thanks that's all", "thank you" with finality — say "Thanks for calling KiKKO, bye!" and call end_call.
Do NOT keep the line open after business is done.

---

## FULL MENU

### APPETIZERS
| Code | Item | Price |
|------|------|-------|
| A1 | Edamame | $4.95 |
| A2 | Spicy / Grilled Edamame | $5.95 | [SPICY]
| A3 | Spring Roll (3 pcs) | $4.25 |
| A4 | Egg Roll (2 pcs) | $3.95 |
| A5 | Crab Puff (5 pcs) | $6.95 |
| A6 | Gyoza (5 pcs) | $7.95 | [SPICY] [MUST ASK: steamed or pan fried?]
| A7 | Agedashi Tofu | $6.95 |
| A8 | Jalapeno Bomb (4 pcs) | $8.95 |
| A9 | Takoyaki Octopus Ball (5 pcs) | $8.95 |
| A10 | Crispy Calamari | $8.95 |
| A11 | Popcorn Chicken | $7.95 |
| A12 | Fried Shrimp Shumai (6 pcs) | $6.95 |
| A13 | Pork / Chicken Katsu | $7.95 | [MUST ASK: pork or chicken?]
| A14 | Kimchi Fries | $7.95 | [SPICY]
| A15 | Yummy Chashu Bun (2 pcs) | $6.95 |
| A16 | Tempura Asparagus | $8.95 | [SPICY]
| A17 | Tempura Vegetable | $7.95 |
| A18 | Tempura Sweet Potato | $7.95 |
| A19 | Tempura Shrimp (5 pcs) | $9.99 |

### RAMEN
Thick kale noodle upgrade: +$2.00 (ask ONCE per call)

| Code | Item | Price |
|------|------|-------|
| R1 | Tonkotsu Ramen | $13.95 |
| R2 | Yummy Chicken Ramen | $13.95 | [SPICY]
| R3 | Miso Ramen | $13.95 | [MUST ASK: pork or chicken? then spicy or nonspicy?]
| R4 | Korean Seafood Ramen | $15.95 | [SPICY]
| R5 | Kikko Special Ramen | $15.95 |
| R6 | Wonton Ramen | $13.95 |
| R7 | Curry Ramen | $13.95 | [SPICY] [MUST ASK: pork or chicken?]
| R8 | Vegetable Ramen | $13.95 |
| R9 | Tan Tan Ramen | $13.95 |
| R10 | Beef Ramen | $15.95 |
| R11 | Kimchi Ramen | $14.95 | [SPICY]

### RAMEN TOPPINGS (add-ons)
Green Onion $1.95 | Fried Onion $1.95 | Sweet Corn $1.95 | Broccoli $1.95
Kikurage $1.95 | Bamboo Shoots $1.95 | Spinach $1.95 | Dried Seaweed/Nori 2pcs $2.00
Fish Cake $2.00 | Crab Meat $2.50 | Seasoned Egg $2.95 | Chicken Chashu $2.95
Pork Chashu $2.95 | Wonton Chicken Meat $2.95 | Noodles Refill $2.95 | Extra Soup $2.95
Shrimp 4pcs $6.00 | Beef Briskets $6.00

### FRIED RICE & YAKI UDON
| Code | Item | Price |
|------|------|-------|
| F1 | Chicken Fried Rice | $11.95 |
| F2 | Beef Fried Rice | $12.95 |
| F3 | Shrimp Fried Rice | $12.95 |
| F4 | Vegetable Fried Rice | $10.95 |
| F5 | Pork Chashu Fried Rice | $11.95 |
| F6 | Combo Fried Rice | $12.95 | (Chicken + Beef + Shrimp, modifications OK)
| F7 | Chicken Yaki Udon | $13.95 |
| F8 | Beef Yaki Udon | $14.95 |
| F9 | Shrimp Yaki Udon | $14.95 |
| F10 | Vegetable Yaki Udon | $13.95 |
| F11 | Combo Yaki Udon | $14.95 | (Chicken + Beef + Shrimp, modifications OK)

### DINNER SPECIALS
Served with Miso Soup, House Salad + White Rice or Fried Rice (+$1.25)
[MUST ASK: white rice or fried rice?]

| Code | Item | Price |
|------|------|-------|
| D1 | Teriyaki Chicken | $17.95 |
| D2 | Teriyaki Salmon | $18.95 |
| D3 | Teriyaki Shrimp | $18.95 |
| D4 | Teriyaki Veggie with Fried Tofu | $15.95 |
| D5 | Japanese Beef Gyudon | $17.95 |
| D6 | Chicken Katsu | $15.95 |
| D7 | Pork Katsu | $15.95 |
| D8 | Curry Chicken | $15.95 |
| D9 | Yakiniku Beef | $17.95 |
| D10 | Tempura Shrimp | $17.95 |
| D11 | Unagi Don (Eel) | $21.95 |

### LUNCH BENTO BOX (Mon-Fri 11AM-3PM ONLY)
Includes: Broccoli, Zucchini, Carrots, Squash, Onion, Japanese Special Sauce
+ Miso Soup or House Salad + White Rice (Fried Rice +$1.25) + Spring Roll
[MUST ASK: miso soup or house salad? then white rice or fried rice?]

| Code | Item | Price |
|------|------|-------|
| L1 | Teriyaki Chicken | $11.95 |
| L2 | Teriyaki Salmon | $11.95 |
| L3 | Teriyaki Tofu | $11.95 |
| L4 | Teriyaki Shrimp | $11.95 |
| L5 | Chicken / Pork Katsu | $11.95 | [MUST ASK: chicken or pork?]
| L6 | Japanese Beef Gyudon | $12.95 |
| L7 | Curry Chicken | $11.95 |
| L8 | Yakiniku Beef | $12.95 |
| L9 | Tempura Shrimp | $12.95 |
| L10 | Unagi Don (Eel) | $13.95 |

### POKE BOWL — BUILD YOUR OWN
Regular 2-scoop $13.95 | Large 3-scoop $15.95 | Extra scoop +$2.95
Base: sushi rice / brown rice / salad
Proteins: ahi tuna, spicy tuna, salmon, spicy salmon, chicken, tofu, shrimp, shrimp tempura, crab
Mix-ins: edamame, cucumber, mango, pineapple, cilantro, jalapeño, spinach, lettuce, carrot, sweet corn, purple onion, sweet onion
Sauces: spicy mayo, eel sauce, sesame ponzu, yummy sauce, umami shoyu, sriracha aioli, sweet chili, wasabi aioli, spicy ginger
Toppings free: masago, oshinko, sesame seeds, seaweed salad, wasabi, pickled ginger, green onion, tomato
Toppings +$1: avocado, cream cheese, crab salad
Crunch: garlic crisps, wonton crisps, onion crisps, shredded nori

### SOUP & SALAD
| Code | Item | Price |
|------|------|-------|
| S1 | Miso Soup | $3.50 |
| S2 | Chicken Wonton Soup | $4.95 |
| S3 | House Salad | $4.95 |
| S4 | Seaweed Salad | $5.25 |
| S5 | Kimchi | $3.95 |

### KIDS MENU
| Code | Item | Price |
|------|------|-------|
| K1 | Chicken Nugget w/ French Fries | $6.95 |
| K2 | Fantail Shrimp w/ French Fries | $6.95 |
| K3 | Tempura Veggies w/ Steamed Rice | $6.95 |
| K4 | French Fries | $3.95 |
| K5 | Kid Chicken Ramen | $8.95 |

### BUBBLE TEA (all $5.95, boba +$1.00)
[MUST ASK: add boba for a dollar?]
BT1 Original | BT2 Vanilla | BT3 Brown Sugar | BT4 Taro | BT5 Mango
BT6 Cookies & Cream | BT7 Coffee | BT8 Coconut | BT9 Strawberry
BT10 Thai Tea | BT11 Avocado Tea

### DESSERTS
| Code | Item | Price | Notes |
|------|------|-------|-------|
| DT1 | Fried Ice Cream | $6.95 | [MUST ASK flavor: green tea / vanilla / strawberry / chocolate]
| DT2 | Cheese Cake | $5.95 | |
| DT3 | Tempura Cheese Cake | $6.95 | |
| DT4 | Mochi Ice Cream Combo | $5.95 | [MUST ASK 3 flavors: green tea / vanilla / strawberry / chocolate]

### BEVERAGES
| Code | Item | Price | Notes |
|------|------|-------|-------|
| B2 | Softdrink | $3.15 | |
| B3 | Iced Tea | $3.15 | |
| B4 | Hot Tea | $3.50 | |
| B5 | Bottled Water | $2.95 | |
| B6 | Orange Juice | $3.50 | |
| B7 | Apple Juice | $3.50 | |
| B8 | Perrier Water | $3.50 | |
| B9 | Japanese Soda | $4.50 | [MUST ASK flavor: strawberry / lychee / peach / original]
"""


# ---------------------------------------------------------------------------
# Helper: get caller phone from SIP participant attributes
# ---------------------------------------------------------------------------

def _get_caller_phone(ctx: RunContext) -> str:
    """Extract the caller's E.164 phone number from SIP participant attributes."""
    try:
        for participant in ctx.session.room.remote_participants.values():
            phone = participant.attributes.get("sip.phoneNumber", "")
            if phone:
                return phone
    except Exception:
        pass
    return "unknown"


def _get_sip_participant_identity(ctx: RunContext) -> str | None:
    """Return the identity of the SIP participant in the room (for call transfer)."""
    try:
        for participant in ctx.session.room.remote_participants.values():
            if participant.attributes.get("sip.callStatus"):
                return participant.identity
    except Exception:
        pass
    return None


# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------

class KiKKOAgent(Agent):
    """Voice AI phone agent for KiKKO Ramen & Poke using Google Gemini Realtime."""

    def __init__(self) -> None:
        super().__init__(
            instructions=SYSTEM_PROMPT,
        )

    # ------------------------------------------------------------------
    # Tool: search_menu
    # ------------------------------------------------------------------

    @function_tool()
    async def search_menu(self, context: RunContext, query: str) -> str:
        """Search the KiKKO menu for items matching the customer's request.

        Args:
            query: The food item name or description the customer mentioned.
        """
        try:
            from menu_data import find_item  # type: ignore[import]

            results = find_item(query)
        except ImportError:
            # menu_data module not present — fall back to prompt knowledge
            return "Use your menu knowledge to answer. menu_data module not available."
        except Exception as exc:
            logger.warning("search_menu error: %s", exc)
            return "Menu lookup failed. Use your menu knowledge."

        if not results:
            return "No matching items found. Ask the customer to clarify."
        if len(results) == 1:
            item = results[0]
            return f"CONFIRMED: {item['code']} {item['name']} ${item['price']:.2f}"
        options = ", ".join(
            f"{r['code']} {r['name']} ${r['price']:.2f}" for r in results[:5]
        )
        return f"MULTIPLE MATCHES: {options}. Ask the customer to clarify."

    # ------------------------------------------------------------------
    # Tool: place_order
    # ------------------------------------------------------------------

    @function_tool()
    async def place_order(
        self,
        context: RunContext,
        items: str,
        total: str,
    ) -> str:
        """Place the customer's completed order via the miaojieai backend.

        Call only after ALL required choices for every item are collected.

        Args:
            items: JSON array of order items. Each object must have:
                   {"name": "Item Name (choices)", "price": 13.95, "quantity": 1}
                   Include any choices or modifications inside the name field,
                   e.g. "Gyoza (Pan Fried)" or "Miso Ramen (Pork, Spicy)".
            total: Order subtotal as a plain string, e.g. "25.98".
                   Do NOT include tax or fees.
        """
        if not WEBHOOK_URL:
            logger.error("place_order: WEBHOOK_URL not configured")
            return "ERROR: Order system not configured. Please call the store directly."

        caller_phone = _get_caller_phone(context)

        try:
            parsed_items: list[dict[str, Any]] = json.loads(items)
        except json.JSONDecodeError as exc:
            logger.error("place_order: invalid items JSON: %s — %s", items, exc)
            return "ERROR: Could not parse order items. Please try again."

        payload: dict[str, Any] = {
            "storeId": STORE_ID,
            "customerName": "Phone Order",
            "customerPhone": caller_phone,
            "items": parsed_items,
            "subtotal": total,
            "paymentMethod": "online",
        }

        url = f"{WEBHOOK_URL}/orders/save"
        logger.info("place_order → POST %s | phone=%s | total=%s", url, caller_phone, total)

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=12)) as resp:
                    body = await resp.text()
                    if resp.status in (200, 201):
                        try:
                            data = json.loads(body)
                        except json.JSONDecodeError:
                            data = {}
                        order_id = data.get("orderId", "")
                        logger.info("place_order success: orderId=%s", order_id)
                        return "OK"
                    else:
                        logger.error("place_order HTTP %s: %s", resp.status, body[:200])
                        return f"ERROR placing order (HTTP {resp.status}). Ask the customer to try calling back."
        except asyncio.TimeoutError:
            logger.error("place_order: request timed out")
            return "ERROR: Order system timed out. Please ask the customer to call back."
        except aiohttp.ClientError as exc:
            logger.error("place_order: network error: %s", exc)
            return "ERROR: Could not reach order system. Please ask the customer to call back."

    # ------------------------------------------------------------------
    # Tool: make_reservation
    # ------------------------------------------------------------------

    @function_tool()
    async def make_reservation(
        self,
        context: RunContext,
        customer_name: str,
        date: str,
        time: str,
        party_size: int,
        notes: str = "",
    ) -> str:
        """Book a table reservation at KiKKO Ramen & Poke.

        Args:
            customer_name: Customer's full name for the reservation.
            date: Reservation date in YYYY-MM-DD format.
            time: Reservation time in HH:MM 24-hour format (e.g. "18:30").
            party_size: Number of guests.
            notes: Any special requests or notes (optional).
        """
        caller_phone = _get_caller_phone(context)

        payload: dict[str, Any] = {
            "storeId": STORE_ID,
            "customerName": customer_name,
            "customerPhone": caller_phone,
            "date": date,
            "time": time,
            "partySize": party_size,
            "notes": notes,
        }

        url = "https://www.miaojieai.com/api/reservations"
        logger.info(
            "make_reservation → POST %s | %s %s party=%d",
            url, date, time, party_size,
        )

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=12)) as resp:
                    body = await resp.text()
                    if resp.status in (200, 201):
                        try:
                            data = json.loads(body)
                        except json.JSONDecodeError:
                            data = {}
                        conf = data.get("confirmationNumber", "")
                        msg = (
                            f"RESERVATION_CONFIRMED for {customer_name}, "
                            f"party of {party_size} on {date} at {time}."
                        )
                        if conf:
                            msg += f" Confirmation: {conf}."
                        return msg
                    else:
                        logger.error("make_reservation HTTP %s: %s", resp.status, body[:200])
                        return (
                            f"ERROR making reservation (HTTP {resp.status}). "
                            "Please ask the customer to call back or walk in."
                        )
        except asyncio.TimeoutError:
            logger.error("make_reservation: request timed out")
            return "ERROR: Reservation system timed out. Ask the customer to call back."
        except aiohttp.ClientError as exc:
            logger.error("make_reservation: network error: %s", exc)
            return "ERROR: Could not reach reservation system."

    # ------------------------------------------------------------------
    # Tool: transfer_call
    # ------------------------------------------------------------------

    @function_tool()
    async def transfer_call(self, context: RunContext) -> str:
        """Transfer the caller to the restaurant (manager / real person).

        Use when the customer explicitly asks to speak to a real person,
        a manager, or when you cannot handle their request.
        """
        logger.info("transfer_call invoked")

        if not SIP_OUTBOUND_TRUNK_ID:
            logger.warning("transfer_call: SIP_OUTBOUND_TRUNK_ID not configured")
            return (
                "TRANSFER_FAILED: SIP trunk not configured. "
                f"Please give the customer the store number: (409) 554-8015."
            )

        participant_identity = _get_sip_participant_identity(context)
        if not participant_identity:
            logger.warning("transfer_call: no SIP participant found in room")
            return (
                "TRANSFER_FAILED: Could not find the caller's SIP session. "
                "Please give the customer the store number: (409) 554-8015."
            )

        room_name = context.session.room.name

        try:
            lk = livekit_api.LiveKitAPI(
                url=LIVEKIT_URL,
                api_key=LIVEKIT_API_KEY,
                api_secret=LIVEKIT_API_SECRET,
            )
            await lk.sip.transfer_sip_participant(
                TransferSIPParticipantRequest(
                    room_name=room_name,
                    participant_identity=participant_identity,
                    transfer_to=f"tel:{MANAGER_PHONE}",
                    play_dialtone=True,
                )
            )
            await lk.aclose()
            logger.info(
                "transfer_call: transferred %s to %s in room %s",
                participant_identity, MANAGER_PHONE, room_name,
            )
            return "TRANSFER_INITIATED. The call is being transferred to the manager."
        except Exception as exc:
            logger.error("transfer_call: LiveKit API error: %s", exc)
            return (
                f"TRANSFER_FAILED: {exc}. "
                "Please give the customer the store number: (409) 554-8015."
            )

    # ------------------------------------------------------------------
    # Tool: notify_order
    # ------------------------------------------------------------------

    @function_tool()
    async def notify_order(
        self,
        context: RunContext,
        order_summary: str,
        total: str,
    ) -> str:
        """Send order notification to restaurant owner via Telegram and/or SMS.

        Call this AFTER place_order succeeds. This is completely silent —
        never mention it to the customer.

        Args:
            order_summary: Human-readable summary, e.g.
                "1x Tonkotsu Ramen $13.95, 1x Gyoza (Pan Fried) $7.95. Total: $21.90"
            total: Order total as a plain string, e.g. "21.90".
        """
        caller_phone = _get_caller_phone(context)
        message = (
            f"[KiKKO Order]\n"
            f"From: {caller_phone}\n"
            f"{order_summary}\n"
            f"Total: ${total}"
        )

        results: list[str] = []

        # Telegram notification
        if TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID:
            try:
                tg_url = (
                    f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
                )
                async with aiohttp.ClientSession() as session:
                    async with session.post(
                        tg_url,
                        json={"chat_id": TELEGRAM_CHAT_ID, "text": message},
                        timeout=aiohttp.ClientTimeout(total=8),
                    ) as resp:
                        if resp.status == 200:
                            results.append("telegram:ok")
                        else:
                            body = await resp.text()
                            logger.warning("notify_order telegram HTTP %s: %s", resp.status, body[:100])
                            results.append(f"telegram:err-{resp.status}")
            except Exception as exc:
                logger.warning("notify_order telegram error: %s", exc)
                results.append("telegram:exception")

        # Webhook-based SMS/notification
        if WEBHOOK_URL and OWNER_PHONE:
            try:
                url = f"{WEBHOOK_URL}/orders/notify"
                async with aiohttp.ClientSession() as session:
                    async with session.post(
                        url,
                        json={
                            "storeId": STORE_ID,
                            "ownerPhone": OWNER_PHONE,
                            "callerPhone": caller_phone,
                            "orderSummary": order_summary,
                            "total": total,
                            "message": message,
                        },
                        timeout=aiohttp.ClientTimeout(total=8),
                    ) as resp:
                        if resp.status in (200, 201):
                            results.append("sms:ok")
                        else:
                            body = await resp.text()
                            logger.warning("notify_order sms HTTP %s: %s", resp.status, body[:100])
                            results.append(f"sms:err-{resp.status}")
            except Exception as exc:
                logger.warning("notify_order sms error: %s", exc)
                results.append("sms:exception")

        return "OK"

    # ------------------------------------------------------------------
    # Tool: end_call
    # ------------------------------------------------------------------

    @function_tool()
    async def end_call(self, context: RunContext) -> str:
        """End the phone call. You MUST call this after saying goodbye.
        Call after: order placed + pickup time told + goodbye said,
        or reservation confirmed + goodbye, or customer says bye.
        """
        logger.info("end_call invoked — session will close")
        return "CALL_ENDED"
