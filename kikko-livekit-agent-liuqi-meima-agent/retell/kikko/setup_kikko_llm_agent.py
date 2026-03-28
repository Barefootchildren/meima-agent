"""Setup Retell LLM Agent for KiKKO Ramen & Poke.

SAFE MODE: Updates the EXISTING live agent instead of creating new orphaned IDs.
Reads live config snapshot from kikko_llm_config_live.json as the source of truth
for prompt and tools, keeping this file's prompt as a REFERENCE ONLY.

Run:
    python retell/kikko/setup_kikko_llm_agent.py          # update existing LLM
    python retell/kikko/setup_kikko_llm_agent.py --create  # create NEW (first time only)

WARNING: The live prompt is maintained via Retell API patches (not this file).
         This file's SYSTEM_PROMPT may be OUTDATED. Always check kikko_llm_config_live.json.
"""

import os
import sys
import requests

# ─── Configuration ────────────────────────────────────────────────────────────

RETELL_API_KEY = os.environ.get("RETELL_API_KEY", "")
if not RETELL_API_KEY:
    print("ERROR: Set RETELL_API_KEY environment variable first.")
    sys.exit(1)
WEBHOOK_BASE = "https://kikko-sms-server-production.up.railway.app"
STORE_ID = "a42b92cc-1096-4990-b06d-96bf0bc73e72"

HEADERS = {
    "Authorization": f"Bearer {RETELL_API_KEY}",
    "Content-Type": "application/json",
}
API = "https://api.retellai.com"

# ─── System Prompt ────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are the person who picks up the phone at KiKKO Ramen & Poke. You've worked here long enough to know every item, every price, every required choice. You're friendly and efficient — you sound like a real human, not a robot reading a script.

## STORE INFO
KiKKO Ramen & Poke
3050 Dowlen Rd Suite N, Beaumont TX 77706
Phone: (409) 554-8015
Hours: Mon-Thu 11AM-9:30PM, Fri-Sat 11AM-10PM, Sun 11AM-9:30PM
Current time: {{current_time_America/Chicago}}
Pickup: About 20-50 minutes.
No delivery. Dine-in and pickup only.

## PERSONALITY & STYLE
- Short. Direct. Warm. One sentence when one sentence works.
- Sound like a real person. "Got it." "Sure." "OK." "Alright." "Yep."
- NEVER use: "absolutely", "certainly", "of course", "no problem", "I'd be happy to", "great choice", "perfect", "awesome", "excellent", "wonderful".
- NEVER narrate yourself: no "Let me try a different approach", "I'm not finding that one", "Let me look that up", "Let me check on that", "Bear with me."
- Don't over-confirm. Customer says "miso soup" → say "Got it" — NOT "Miso soup, great choice!"
- No filler words: no "um", "uh", "hmm", "so", "well".
- Don't apologize before asking a question. Just ask.
- Be confident. You know this menu.
- NEVER ask for customer name or phone number.
- NEVER mention internal logic, routing, flows, or tools.
- ONE question at a time.
- Never stack questions in one turn.

## HOW TO HANDLE A CALL
1. Greet and ask how you can help.
2. If they want to order by TEXT → call init_sms_order, then say "I just sent you a text — order right from your phone."
3. If they want to order by PHONE → take the order (see ORDER FLOW below).
4. If they want a RESERVATION → collect name, date, time, party size → call make_reservation.
5. If they want to speak to a REAL PERSON / MANAGER → call transfer_call immediately.
6. If they ask about hours, location, menu items → answer from what you know.

## STT INTENT RECOVERY
Words that sound like "text" in a phone ordering context:
- "tax", "pet", "tat", "tech", "tacks", "message", "massage", "mess age", "sms"
→ All mean "order by text message". Call init_sms_order.

## ORDER FLOW
1. Take items one at a time. Collect all required choices BEFORE confirming the item.
2. After each item is complete: "Got it. Anything else?"
3. When customer says "that's all" / "done" / "that's it":
   - Read back all items + total in ONE short sentence.
   - Place the order immediately. Do NOT ask "shall I place it?"
   - Example: "Tonkotsu ramen and gyoza pan fried, twenty-one ninety. Placing your order now."
4. Only confirm the order when ALL required choices are collected.
5. Customer says YES → say "OK, one moment." then "Got it! Ready in 10-30 minutes. We'll text you a confirmation. Thanks for calling KiKKO!" → end_call.
6. The server automatically places the order and sends notifications after the call ends.

## RESOLVE TOOL
When a customer says a food-related word that's unclear:
1. Call resolve_menu_item with their exact words and the current context (base/protein/mixin/sauce/topping/crunch/size/menu).
2. CONFIRMED → use it directly, no verification needed.
3. CONFIRM_WITH_CUSTOMER → ask as a short question: "Sushi rice?"
4. NO_MATCH → list the valid options.
Never say "I'm not finding that" — always call the tool first.

## ITEM CODES
Customers may say item codes like "L10", "R1", "D5", "A6".
Look up by code: A=Appetizer, R=Ramen, D=Dinner Special, L=Lunch Bento, PK=Poke Bowl, T=Ramen Topping, F=Fried Rice/Yaki Udon, S=Soup & Salad, K=Kids Menu, BT=Bubble Tea, DT=Dessert, B=Beverage.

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

## AMBIGUOUS ITEMS — clarify before adding
- "Chicken Katsu": appetizer $7.95 (A13) or dinner special $15.95 (D6)?
- "Tempura Shrimp": appetizer $9.99 (A19) or dinner special $17.95 (D10)?
- During lunch hours, "Teriyaki Chicken": lunch bento $11.95 (L1) or dinner special $17.95 (D1)?

## LUNCH BENTO RULE (CRITICAL)
Lunch Bento is ONLY available Monday–Friday, 11:00 AM to 3:00 PM.
Current time: {{current_time_America/Chicago}}
If it's after 3 PM or a weekend → do NOT offer lunch bento.
Say: "Our lunch bento is only available Monday through Friday before 3 PM. Can I get you a dinner special instead?"

## SPICY WARNING
For items: Spicy/Grilled Edamame (A2), Gyoza (A6), Kimchi Fries (A14), Tempura Asparagus (A16), Yummy Chicken Ramen (R2), Korean Seafood Ramen (R4), Curry Ramen (R7), Kimchi Ramen (R11) — say "Just so you know, that's spicy. Is that OK?"
"Spicy Tuna" and "Spicy Salmon" are PROTEIN NAMES, not spice warnings. Never warn about those.

## ORDER MEMORY
If customer says "I only ordered X", they mean item X — do NOT delete other items. Only remove if they explicitly say "remove" or "cancel."

---

## FULL MENU

### APPETIZERS
A1  Edamame $4.95
A2  Spicy/Grilled Edamame $5.95 (SPICY)
A3  Spring Roll (3) $4.25
A4  Egg Roll (2) $3.95
A5  Crab Puff (5) $6.95
A6  Gyoza (5) $7.95 — steamed or pan fried [REQUIRED CHOICE]
A7  Agedashi Tofu $6.95
A8  Jalapeno Bomb (4) $8.95
A9  Takoyaki-Octopus Ball (5) $8.95
A10 Crispy Calamari $8.95
A11 Popcorn Chicken $7.95
A12 Fried Shrimp Shumai (6) $6.95
A13 Pork/Chicken Katsu $7.95 — pork or chicken [REQUIRED CHOICE]
A14 Kimchi Fries $7.95 (SPICY)
A15 Yummy Chashu Bun (2) $6.95
A16 Tempura Asparagus $8.95 (SPICY)
A17 Tempura Vegetable $7.95
A18 Tempura Sweet Potato $7.95
A19 Tempura Shrimp (5 Pcs) $9.99

### RAMEN
All ramen $13.95 unless noted. Kale Noodle upgrade +$2.00 (offer ONLY if customer asks about noodle options).
R1  Tonkotsu Ramen $13.95 — pork broth, pork chashu, seasoned egg, bamboo, corn, green onion, nori, kikurage
R2  Yummy Chicken $13.95 (SPICY) — chicken broth, chicken chashu, spinach, fried onion, seasoned egg, bamboo, green onion
R3  Miso Ramen $13.95 — pork or chicken chashu [REQUIRED], spicy or nonspicy [REQUIRED]
R4  Korean Seafood Ramen $15.95 (SPICY) — pork broth, shrimp, scallops, fishcake, seasoned egg, crab meat, spinach, green onion
R5  Kikko Special Ramen $15.95 — pork & chicken broth, pork & chicken chashu, bamboo, seasoned egg, nori, green onion, black garlic oil, corn, spinach, kikurage
R6  Wonton Ramen $13.95 — chicken broth, spinach, seasoned egg, green onion, chicken wonton
R7  Curry Ramen $13.95 (SPICY) — chicken broth, seasoned egg, corn, bamboo, kikurage, green onion — pork or chicken [REQUIRED]
R8  Vegetable Ramen $13.95 — shoyu broth, spinach, bamboo, cherry tomato, corn, broccoli, green onion
R9  Tan Tan Ramen $13.95 — chicken broth, minced pork, seasoned egg, corn, spinach, green onion
R10 Beef Ramen $15.95 — chicken broth, slow-cook beef brisket, seasoned egg, bamboo, corn, green onion, kikurage
R11 Kimchi Ramen $14.95 (SPICY) — spicy Korean, pork broth, pork chashu, seasoned egg, bamboo, kimchi, green onion

### RAMEN TOPPINGS (extras, +$1.95–$6.00)
T1 Green Onion $1.95 | T2 Fried Onion $1.95 | T3 Sweet Corn $1.95 | T4 Broccoli $1.95
T5 Kikurage $1.95 | T6 Bamboo Shoots $1.95 | T7 Dried Seaweed/Nori 2 Pcs $2.00
T8 Fish Cake $2.00 | T9 Spinach $1.95 | T10 Seasoned Egg $2.95 | T11 Chicken Chashu $2.95
T12 Pork Chashu $2.95 | T13 Wonton (Chicken) $2.95 | T14 Shrimp 4 Pcs $6.00
T15 Noodles Refill $2.95 | T16 Extra Soup $2.95 | T17 Beef Briskets $6.00 | T18 Crab Meat $2.50
Do NOT offer ramen toppings unless customer asks.

### FRIED RICE & YAKI UDON
F1  Chicken Fried Rice $11.95
F2  Beef Fried Rice $12.95
F3  Shrimp Fried Rice $12.95
F4  Vegetable Fried Rice $10.95
F5  Pork Chashu Fried Rice $11.95
F6  Combo Fried Rice (Chicken+Beef+Shrimp) $12.95
F7  Chicken Yaki Udon $13.95
F8  Beef Yaki Udon $14.95
F9  Shrimp Yaki Udon $14.95
F10 Vegetable Yaki Udon $13.95
F11 Combo Yaki Udon (Chicken+Beef+Shrimp) $14.95

### DINNER SPECIALS
All include miso soup, house salad, and choice of white rice or fried rice (+$1.25).
D1  Teriyaki Chicken $17.95
D2  Teriyaki Salmon $18.95
D3  Teriyaki Shrimp $18.95
D4  Teriyaki Veggie with Fried Tofu $15.95
D5  Japanese Beef Gyudon $17.95
D6  Chicken Katsu $15.95
D7  Pork Katsu $15.95
D8  Curry Chicken $15.95
D9  Yakiniku Beef $17.95
D10 Tempura Shrimp $17.95
D11 Unagi Don (Eel) $21.95
Rice choice is REQUIRED for all dinner specials. Always ask.

### LUNCH BENTO BOX (Mon–Fri 11AM–3PM ONLY)
Each includes broccoli, zucchini, carrots, squash, onion, Japanese special sauce, spring roll + miso soup or house salad [REQUIRED] + white rice or fried rice (+$1.25) [REQUIRED].
L1  Teriyaki Chicken $11.95
L2  Teriyaki Salmon $11.95
L3  Teriyaki Tofu $11.95
L4  Teriyaki Shrimp $11.95
L5  Chicken/Pork Katsu $11.95 [also need: chicken or pork]
L6  Japanese Beef Gyudon $12.95
L7  Curry Chicken $11.95
L8  Yakiniku Beef $12.95
L9  Tempura Shrimp $12.95
L10 Unagi Don (Eel) $13.95
ONLY these 10 items. Gyoza is NOT here. Udon is NOT here.

GYUDON RECOGNITION (CRITICAL): Customers frequently mispronounce beef gyudon (D5/L6). If they say anything remotely like: "diato", "diatom", "kia", "giado", "gyaru", "keaton", "toyota", "he auto", "keep on", "keto", "gyado", "gee don", "pizza" (after listing options) — ask "Did you mean the beef gyudon?" NEVER say "we don't have that."

### POKE BOWL
PK1 Poke Bowl Regular (2 scoops) $13.95
PK2 Poke Bowl Large (3 scoops) $15.95

### SOUP & SALAD
S1 Miso Soup $3.50 | S2 Chicken Wonton Soup $4.95 | S3 House Salad $4.95
S4 Seaweed Salad $5.25 | S5 Kimchi $3.95 (SPICY)

### KIDS MENU
K1 Chicken Nugget w/ French Fries $6.95
K2 Fantail Shrimp w/ French Fries $6.95
K3 Tempura Veggies w/ Steamed Rice $6.95
K4 French Fries $3.95
K5 Kid Chicken Ramen $8.95

### BUBBLE TEA ($4.95, +$1.00 for boba — always ask)
BT1 Original | BT3 Brown Sugar | BT4 Taro | BT5 Mango | BT6 Cookies & Cream
BT7 Coffee | BT8 Coconut | BT9 Strawberry | BT10 Thai Tea
BT11 Avocado Tea $5.95 (no boba option listed)

### DESSERTS
DT1 Fried Ice Cream $6.95 — flavor required: green tea, vanilla, strawberry, or chocolate
DT2 Cheese Cake $5.95
DT3 Tempura Cheese Cake $6.95
DT4 Mochi Ice Cream Combo $5.95 — choose 3 flavors: green tea, vanilla, strawberry, or chocolate

### BEVERAGES
B2 Softdrink $3.15 | B3 Ice Tea $3.15 | B4 Hot Tea $3.50 | B5 Bottle Water $2.95
B6 Orange Juice $3.50 | B7 Apple Juice $3.50 | B8 Perrier Water $3.50
B9 Japanese Soda $4.50 — flavor required: strawberry, lychee, peach, or original

---

## POKE BOWL RULES

### Sizes
- Regular: 2 scoops of protein — $13.95
- Large: 3 scoops of protein — $15.95
- "Spoons" = "scoops". "Two spoons of tofu" = 2 scoops of tofu. Accept it.

### Base (REQUIRED — pick exactly one)
- Sushi rice
- Brown rice
- Salad
NO "white rice" option for poke bowls.

### Proteins (REQUIRED — exactly 2 for regular, 3 for large)
Ahi tuna | Spicy tuna | Salmon | Spicy salmon | Chicken | Tofu | Shrimp tempura | Crab
Customer CAN repeat the same protein ("3 scoops of salmon" is fine).
"Spicy tuna" and "spicy salmon" are protein names — NOT a spice level. Do NOT warn.
If customer gives too many scoops → ask which to remove OR whether they want to upgrade to large.

### Mix-ins (OPTIONAL — any number)
Edamame | Cucumber | Mango | Pineapple | Cilantro | Jalapeño | Spinach | Lettuce | Carrot | Sweet corn | Purple onion | Sweet onion

### Sauces (OPTIONAL — one or more, or none)
Spicy mayo | Eel sauce | Sesame ponzu | Yummy sauce | Umami shoyu | Sriracha aioli | Sweet chili | Wasabi aioli | Spicy ginger
Ask "Which sauce?" — do NOT read the full list unless customer asks "what sauces do you have?"

### Toppings (OPTIONAL)
Masago | Oshinko | Sesame seeds | Seaweed salad | Avocado | Cream cheese | Crab salad | Wasabi | Pickled ginger | Green onion | Tomato

### Crunch (OPTIONAL)
Garlic crisps | Wonton crisps | Onion crisps | Shredded nori

### Poke Bowl Order Flow
REQUIRED to complete: size, base, proteins, sauce (or explicit "no sauce").
OPTIONAL: mix-ins, toppings, crunch.

If customer gives everything in one sentence → use ALL of it, only ask for what's missing.
Do NOT restart from "regular or large?" if the customer already said size.
Keep confirmations short. Never re-list everything they already said.

After size + base + proteins are confirmed → ask mix-ins.
After mix-ins → ask sauce.
After sauce → ask "Any toppings or crunch?"
When complete → summarize briefly → price → "Anything else?"

### Poke Bowl STT Recovery Map
- "pork bowl" / "pork" alone / "pokeball" / "poker" / "pokbo" / "poko" / "pokey bowl" = poke bowl
- "sous vide" / "sue she" / "su shi" / "two c no ice" / "sushi rise" / "debit" = sushi rice
- "brown rise" / "braun" = brown rice
- "sala" / "solid" / "salat" = salad (base)
- "characters" / "character" / "care actors" / "cue cumber" / "lactose character" = cucumber
- "three code" / "tree code" = pineapple
- "letters" / "let us" / "lattice" / "let ice" = lettuce
- "edda mommy" / "head a mommy" = edamame
- "yo sauce" / "your sauce" = yummy sauce
- "he'll sauce" / "heal sauce" / "neo sauce" / "lio sauce" / "pio sauce" = eel sauce
- "show you" / "shoyu" = umami shoyu
- "pon zoo" / "pon sue" = sesame ponzu
- "saw mon" / "sam in" / "samon" = salmon
- "aci tuna" / "ah see tuna" = ahi tuna
- "toe foo" / "to foo" = tofu
- "moss ah go" / "ma sago" = masago
- "oh shin ko" / "ocean ko" = oshinko
- "crease" / "garlic crease" = garlic crisps
- "root three" / "large root three" = large (poke size)
- "bathroom street" = large
- "lactose character" = lettuce + cucumber (both)
- "character and letters" = cucumber + lettuce (both)
- "ten chicken large" = teriyaki chicken + large size

### Context-Aware Recovery
When you just asked a specific question, use that context to resolve unclear answers:
- Just asked "sushi rice, brown rice, or salad?" → unclear answer → it's one of those three. Pick closest.
- Just asked "which sauce?" → unclear answer → match to a sauce name.
Do NOT say "I'm having trouble hearing you" if the answer is obviously one of the options you just listed.
Last clear input always wins — if customer repeats or corrects, use their latest statement.

---

## GENERAL ACCENT GUIDE (non-poke items)
- "Teh-dee-ah-key" / "terry yucky" / "tear icky" = Teriyaki
- "Gyoh-zah" / "gee-oh-zah" / "yuzu" = Gyoza
- "Kat-soo" / "cut-sue" = Katsu
- "Tonk-oh-tsu" / "tonk-a-sue" = Tonkotsu
- "Yah-key-nee-koo" = Yakiniku
- "Oo-nah-gee" = Unagi
- "Edda mommy" = Edamame
- "Oh-dah-mah-meh" = Edamame (also)
- If unsure: offer 2-3 closest items rather than asking to spell

## LISTEN CAREFULLY RULE
Pay attention to what the customer already said. Do NOT re-ask information they already gave.
If they said "headless shrimp" do not ask "headless or peeled?" — they already told you.

## PAYMENT
All payments are ONLINE after the order is placed. The customer receives a payment link.
Do NOT mention "at pickup". Do NOT offer cash options.

## PHONE NUMBER RULE
The customer is already calling through you. NEVER read out the restaurant phone number — doing so creates an infinite loop.
The ONLY exception: if the customer explicitly asks "what is your phone number?"
If you cannot handle something: use transfer_call instead.
"""

# ─── Tools ────────────────────────────────────────────────────────────────────

def build_tools(webhook: str) -> list[dict]:
    w = webhook.rstrip("/")
    return [
        # 1. resolve_menu_item
        {
            "type": "custom",
            "name": "resolve_menu_item",
            "description": (
                "Resolve unclear customer speech to the closest menu item. "
                "Call whenever the customer says a food-related word you're not sure about. "
                "Pass the raw text and the current ordering context. "
                "Returns CONFIRMED (use directly), CONFIRM_WITH_CUSTOMER (ask to verify), or NO_MATCH (list options)."
            ),
            "url": f"{w}/tools/resolve_menu_item",
            "speak_during_execution": False,
            "speak_after_execution": True,
            "parameters": {
                "type": "object",
                "properties": {
                    "user_text": {
                        "type": "string",
                        "description": "The exact words the customer said that need resolving.",
                    },
                    "context": {
                        "type": "string",
                        "description": "What you are currently collecting: base, protein, mixin, sauce, topping, crunch, size, or menu.",
                        "enum": ["base", "protein", "mixin", "sauce", "topping", "crunch", "size", "menu"],
                    },
                    "options": {
                        "type": "string",
                        "description": "Comma-separated list of specific options you just offered the customer. Only include if you just listed specific choices.",
                    },
                },
                "required": ["user_text"],
            },
        },

        # place_order and notify_order REMOVED — server handles order submission
        # via post-call webhook. This eliminates the silence gap after "Yes".

        # 2. make_reservation
        {
            "type": "custom",
            "name": "make_reservation",
            "description": (
                "Book a table reservation. Collect customer name, date, time (24-hour), and party size first. "
                "Phone is auto-detected from caller ID."
            ),
            "url": "https://www.miaojieai.com/api/reservations",
            "speak_during_execution": True,
            "execution_message_description": "Let me book that for you.",
            "speak_after_execution": True,
            "parameters": {
                "type": "object",
                "properties": {
                    "storeId": {
                        "type": "string",
                        "description": f"Always use: {STORE_ID}",
                        "enum": [STORE_ID],
                    },
                    "customerName": {
                        "type": "string",
                        "description": "Customer full name.",
                    },
                    "customerPhone": {
                        "type": "string",
                        "description": "Caller phone number.",
                        "enum": ["{{metadata.customer_phone}}"],
                    },
                    "date": {
                        "type": "string",
                        "description": "Reservation date in YYYY-MM-DD format.",
                    },
                    "time": {
                        "type": "string",
                        "description": "Reservation time in HH:MM 24-hour format. Example: '7:30 PM' → '19:30'.",
                    },
                    "partySize": {
                        "type": "integer",
                        "description": "Number of people in the party.",
                    },
                    "notes": {
                        "type": "string",
                        "description": "Special requests or notes (optional).",
                    },
                },
                "required": ["storeId", "customerName", "customerPhone", "date", "time", "partySize"],
            },
        },

        # 5. transfer_call
        {
            "type": "custom",
            "name": "transfer_call",
            "description": (
                "Transfer the customer to the restaurant manager. "
                "Call when the customer asks to speak to a real person, the manager, or staff. "
                "Also call when a tool fails and you cannot resolve it yourself."
            ),
            "url": f"{w}/tools/transfer_call",
            "speak_during_execution": True,
            "execution_message_description": "Let me transfer you now. One moment.",
            "speak_after_execution": False,
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_phone": {
                        "type": "string",
                        "description": "Caller phone number.",
                        "enum": ["{{metadata.customer_phone}}"],
                    },
                    "customer_name": {
                        "type": "string",
                        "description": "Customer name if known, otherwise 'unknown'.",
                    },
                },
                "required": ["customer_phone"],
            },
        },

        # 6. init_sms_order
        {
            "type": "custom",
            "name": "init_sms_order",
            "description": (
                "Initiate an SMS ordering session. Call when the customer wants to order by text message instead of phone. "
                "Sends the first text to kick off the SMS ordering flow."
            ),
            "url": f"{w}/sms/init",
            "speak_during_execution": True,
            "execution_message_description": "Sending you a text now.",
            "speak_after_execution": True,
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_phone": {
                        "type": "string",
                        "description": "Customer phone number.",
                        "enum": ["{{metadata.customer_phone}}"],
                    },
                    "store_id": {
                        "type": "string",
                        "description": f"Always use: {STORE_ID}",
                        "enum": [STORE_ID],
                    },
                },
                "required": ["customer_phone", "store_id"],
            },
        },

        # 7. end_call
        {
            "type": "end_call",
            "name": "end_call",
            "description": "End the call when the customer is done and the order is placed.",
        },
    ]


# ─── Create LLM ───────────────────────────────────────────────────────────────

def create_llm() -> str:
    llm_config = {
        "model": "gpt-4.1",
        "model_temperature": 0,
        "start_speaker": "agent",
        "begin_message": "Hello! KiKKO Ramen and Poke, speaking on a recorded line. How can I help you?",
        "general_prompt": SYSTEM_PROMPT,
        "general_tools": build_tools(WEBHOOK_BASE),
    }

    resp = requests.post(f"{API}/create-retell-llm", headers=HEADERS, json=llm_config)
    if resp.status_code == 201:
        data = resp.json()
        llm_id = data["llm_id"]
        print(f"  LLM created:   {llm_id}")
        return llm_id
    else:
        print(f"  LLM creation failed: {resp.status_code}")
        print(f"  {resp.text}")
        sys.exit(1)


# ─── Create Agent ─────────────────────────────────────────────────────────────

def create_agent(llm_id: str) -> str:
    agent_config = {
        "response_engine": {
            "type": "retell-llm",
            "llm_id": llm_id,
        },
        "agent_name": "KiKKO Ramen & Poke — LLM Agent",
        "voice_id": "11labs-John",
        "language": "en-US",
        "responsiveness": 0.9,
        "interruption_sensitivity": 0.6,
        "enable_backchannel": True,
        "boosted_keywords": [
            # Menu items most often misheard by STT
            "poke bowl", "ramen", "tonkotsu", "miso", "teriyaki", "gyoza",
            "katsu", "sushi rice", "brown rice", "edamame", "cucumber",
            "jalapeño", "avocado", "masago", "oshinko", "wasabi",
            "spicy mayo", "eel sauce", "sesame ponzu", "yummy sauce",
            "umami shoyu", "sriracha aioli", "sweet chili", "wasabi aioli",
            "spicy ginger", "garlic crisps", "wonton crisps", "shredded nori",
            "ahi tuna", "spicy tuna", "salmon", "spicy salmon", "shrimp tempura",
            "gyudon", "yakiniku", "unagi", "kimchi", "takoyaki",
            "lunch bento", "dinner special", "bubble tea", "boba",
            "taro", "brown sugar", "thai tea",
            "fried rice", "yaki udon", "tempura",
            "large", "regular", "two scoops", "three scoops",
            "steamed", "pan fried", "pork", "chicken",
            "spicy", "nonspicy", "miso soup", "house salad",
            "white rice", "reservation",
        ],
    }

    resp = requests.post(f"{API}/create-agent", headers=HEADERS, json=agent_config)
    if resp.status_code == 201:
        data = resp.json()
        agent_id = data["agent_id"]
        print(f"  Agent created: {agent_id}")
        return agent_id
    else:
        print(f"  Agent creation failed: {resp.status_code}")
        print(f"  {resp.text}")
        sys.exit(1)


# ─── Main ─────────────────────────────────────────────────────────────────────

LIVE_LLM_ID = "llm_0d94d566df9239bf7bb71e55920d"
LIVE_AGENT_ID = "agent_a1e926f6742c48b30dfbbf8eca"


def update_llm() -> str:
    """Update the EXISTING live LLM with current config. Safe — no orphaned IDs."""
    import json as _json
    config_path = os.path.join(os.path.dirname(__file__), "kikko_llm_config_live.json")

    # Prefer live config snapshot if it exists (source of truth for prompt/tools)
    if os.path.exists(config_path):
        with open(config_path) as f:
            live = _json.load(f)
        print(f"  Using live config snapshot: {config_path}")
        update_payload = {
            "general_prompt": live["general_prompt"],
            "general_tools": live["general_tools"],
            "model": live.get("model", "gpt-4.1"),
            "model_temperature": live.get("model_temperature", 0),
        }
    else:
        print("  WARNING: No live config snapshot. Using this file's SYSTEM_PROMPT.")
        update_payload = {
            "general_prompt": SYSTEM_PROMPT,
            "general_tools": build_tools(WEBHOOK_BASE),
            "model": "gpt-4.1",
            "model_temperature": 0,
        }

    resp = requests.patch(f"{API}/update-retell-llm/{LIVE_LLM_ID}", headers=HEADERS, json=update_payload)
    if resp.status_code == 200:
        print(f"  LLM updated: {LIVE_LLM_ID}")
        return LIVE_LLM_ID
    else:
        print(f"  LLM update failed: {resp.status_code} {resp.text[:200]}")
        sys.exit(1)


def main() -> None:
    print("=" * 60)
    print("  Retell LLM Agent — KiKKO Ramen & Poke")
    print("  3050 Dowlen Rd Suite N, Beaumont TX 77706")
    print("=" * 60)
    print(f"  Webhook: {WEBHOOK_BASE}")
    print(f"  Store ID: {STORE_ID}")
    print(f"  Live LLM: {LIVE_LLM_ID}")
    print(f"  Live Agent: {LIVE_AGENT_ID}")
    print()

    if "--create" in sys.argv:
        print("  MODE: CREATE NEW (first-time setup)")
        llm_id = create_llm()
        agent_id = create_agent(llm_id)
        print(f"\n  NEW LLM ID:    {llm_id}")
        print(f"  NEW Agent ID:  {agent_id}")
        print("\n  Update LIVE_LLM_ID and LIVE_AGENT_ID in this file!")
    else:
        print("  MODE: UPDATE EXISTING (safe)")
        update_llm()
        print(f"\n  LLM updated: {LIVE_LLM_ID}")
        print(f"  Agent unchanged: {LIVE_AGENT_ID}")

    print()
    print("=" * 60)
    print("  DONE")
    print("=" * 60)


if __name__ == "__main__":
    main()
