"""
Meima Restaurant SMS/Text/Voice order server.
"""

import os
import re
import json
import logging
import asyncio
from datetime import datetime, timezone, timedelta
from uuid import uuid4

import pytz
import redis
import aiohttp
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
import anthropic

try:
    from .meima_menu import (
        MENU,
        RAMEN_CODES,
        CHOICE_REQUIREMENTS,
        find_item,
        get_choices_for_item,
        is_ramen,
        format_popular_menu,
    )
    from .meima_vocab import (
        resolve_menu_text, CONTEXT_VOCAB,
        MENU_ITEMS,
    )
except ImportError:  # pragma: no cover
    from meima_menu import (
        MENU,
        RAMEN_CODES,
        CHOICE_REQUIREMENTS,
        find_item,
        get_choices_for_item,
        is_ramen,
        format_popular_menu,
    )
    from meima_vocab import (
        resolve_menu_text, CONTEXT_VOCAB,
        MENU_ITEMS,
    )

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("meima_server")

# ─── Configuration ───────────────────────────────────────────────────────────

API_BASE = os.getenv("API_BASE_URL", "https://www.miaojieai.com")
API_EMAIL = os.getenv("API_EMAIL", "")
API_PASSWORD = os.getenv("API_PASSWORD", "")
STORE_ID = os.getenv("STORE_ID", "")
SERVER_PUBLIC_URL = os.getenv("SERVER_PUBLIC_URL", "")

TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "")
TWILIO_FROM_NUMBER = os.getenv("TWILIO_FROM_NUMBER", "")

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
BOSS_PHONE = os.getenv("BOSS_PHONE", "")
TRANSFER_NUMBER = os.getenv("TRANSFER_NUMBER", "")
RETELL_PHONE_NUMBER = os.getenv("RETELL_PHONE_NUMBER", "")

# Printing: "local" = Redis queue + print agent, "feie" = FeiE cloud API
PRINT_MODE = os.getenv("PRINT_MODE", "local")  # "local" or "feie"
PRINT_JOBS_PREFIX = "meima:printjob:"
FEIE_USER = os.getenv("FEIE_USER", "")
FEIE_UKEY = os.getenv("FEIE_UKEY", "")
FEIE_SN = os.getenv("FEIE_SN", "")

STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET", "")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# Retell agent IDs
RETELL_API_KEY = os.getenv("RETELL_API_KEY", "")
RETELL_AGENT_ID = os.getenv("RETELL_AGENT_ID", "")
RETELL_CLOSED_AGENT_ID = os.getenv("RETELL_CLOSED_AGENT_ID", "")
TWILIO_MEIMA_NUMBER = os.getenv("TWILIO_MEIMA_NUMBER", "")

TZ = pytz.timezone("America/New_York")
BUSINESS_HOURS = {
    1: (11, 0, 21, 30),
    2: (11, 0, 21, 30),
    3: (11, 0, 21, 30),
    4: (11, 0, 22, 30),
    5: (11, 0, 22, 30),
    6: (12, 0, 21, 30),
}
SESSION_TTL_SECONDS = 7200
MAX_MESSAGES_PER_SESSION = 40
TAX_RATE = 0.06625

RESTAURANT_NAME = "Meima Restaurant"
RESTAURANT_SHORT_NAME = "Meima"
RESTAURANT_ADDRESS = "Colonial Village Shopping Center, 9 Lincoln Highway 27, Edison, NJ 08820"
RESTAURANT_ADDRESS_SHORT = "9 Lincoln Highway 27, Edison, NJ 08820"
RESTAURANT_PHONE = "(732) 906-2223"
RESTAURANT_ALT_PHONE = "(732) 548-0323"
RESTAURANT_PHONE_SPOKEN = "7 3 2, 9 0 6, 2 2 2 3"
RESTAURANT_WEBSITE = "www.meemahnj.com"

SMS_WELCOME_MESSAGE = (
    "Hi, this is Meima Restaurant. "
    "We are pickup only. "
    "Text me what you'd like to order and I'll help with choices and prices."
)
SMS_OUTSIDE_HOURS_MESSAGE = (
    "Meima Restaurant is closed right now. "
    "Hours: Mon closed; Tue-Thu 11:00 AM-9:30 PM; Fri-Sat 11:00 AM-10:30 PM; Sun 12:00 PM-9:30 PM. "
    f"For help call {RESTAURANT_PHONE}."
)
SMS_ORDER_CONFIRMED_TEMPLATE = (
    "Your Meima order #{order_id} is confirmed. "
    "We'll text details after the order is submitted."
)
SMS_BOSS_NOTIFICATION_TEMPLATE = "MEIMA ORDER #{order_id}"

claude_client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY) if ANTHROPIC_API_KEY else None

# ─── Redis State ─────────────────────────────────────────────────────────────

_REDIS_PREFIX = "meima:sms:"
_redis_client: redis.Redis | None = None
REDIS_URL = os.getenv("REDIS_URL", "")
if REDIS_URL:
    try:
        _redis_client = redis.from_url(REDIS_URL, decode_responses=True)
        _redis_client.ping()
        logger.info("Redis connected")
    except Exception as e:
        logger.warning(f"Redis unavailable: {e}")
        _redis_client = None

_sessions: dict[str, dict] = {}


def _get_session(phone: str) -> dict | None:
    key = f"{_REDIS_PREFIX}{phone}"
    if _redis_client:
        try:
            data = _redis_client.get(key)
            if data:
                session = json.loads(data)
                _sessions[phone] = session
                return session
        except Exception:
            pass
    return _sessions.get(phone)


def _save_session(phone: str, session: dict):
    session["updated_at"] = datetime.now(timezone.utc).isoformat()
    _sessions[phone] = session
    if _redis_client:
        try:
            _redis_client.setex(f"{_REDIS_PREFIX}{phone}", SESSION_TTL_SECONDS, json.dumps(session, default=str))
        except Exception:
            pass


def _delete_session(phone: str):
    _sessions.pop(phone, None)
    if _redis_client:
        try:
            _redis_client.delete(f"{_REDIS_PREFIX}{phone}")
        except Exception:
            pass


def _new_session(phone: str) -> dict:
    return {
        "customer_phone": phone,
        "store_id": STORE_ID,
        "cart": [],
        "conversation_history": [],
        "order_id": None,
        "payment_url": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "message_count": 0,
    }


# ─── Business Hours ──────────────────────────────────────────────────────────

_WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _is_open_at(now: datetime) -> bool:
    hours = BUSINESS_HOURS.get(now.weekday())
    if not hours:
        return False
    oh, om, ch, cm = hours
    opens_at = now.replace(hour=oh, minute=om, second=0, microsecond=0)
    closes_at = now.replace(hour=ch, minute=cm, second=0, microsecond=0)
    return opens_at <= now < closes_at


def _is_open() -> bool:
    return _is_open_at(datetime.now(TZ))


def _business_hours_for_day(day_index: int) -> str:
    hours = BUSINESS_HOURS.get(day_index)
    if not hours:
        return "Closed"
    oh, om, ch, cm = hours
    open_dt = datetime(2000, 1, 1, oh, om)
    close_dt = datetime(2000, 1, 1, ch, cm)
    return f"{open_dt.strftime('%I:%M %p').lstrip('0')} - {close_dt.strftime('%I:%M %p').lstrip('0')}"


def _next_open_text(now: datetime) -> str:
    for offset in range(0, 8):
        day_index = (now.weekday() + offset) % 7
        hours = BUSINESS_HOURS.get(day_index)
        if not hours:
            continue
        oh, om, _, _ = hours
        open_dt = now + timedelta(days=offset)
        open_dt = open_dt.replace(hour=oh, minute=om, second=0, microsecond=0)
        if open_dt > now:
            if offset == 0:
                return f"today at {open_dt.strftime('%I:%M %p').lstrip('0')}"
            if offset == 1:
                return f"tomorrow at {open_dt.strftime('%I:%M %p').lstrip('0')}"
            return f"{_WEEKDAY_NAMES[day_index]} at {open_dt.strftime('%I:%M %p').lstrip('0')}"
    return "during regular business hours"


# Twilio SMS ──────────────────────────────────────────────────────────────

def _hours_status(now: datetime | None = None) -> dict:
    now = now or datetime.now(TZ)
    day_index = now.weekday()
    return {
        "is_open": _is_open_at(now),
        "day": _WEEKDAY_NAMES[day_index],
        "time": now.strftime("%I:%M %p"),
        "hours_today": _business_hours_for_day(day_index),
        "next_open": _next_open_text(now),
    }


_MENU_BY_CODE = {item["code"].upper(): item for item in MENU}


def _clean_choice_label(text: str) -> str:
    return re.sub(r"\s*\(\+\$[\d.]+\)", "", text).strip()


def _resolve_menu_item(base_name: str, entry_code: str = "") -> dict | None:
    if entry_code:
        hit = _MENU_BY_CODE.get(str(entry_code).upper())
        if hit:
            return hit

    matches = find_item(base_name)
    if matches:
        return matches[0]

    resolved = resolve_menu_text(base_name, context="menu")
    resolved_matches = resolved.get("matches", [])
    if resolved_matches:
        best = max(resolved_matches, key=lambda m: m["confidence"])
        if best["confidence"] >= 0.55:
            suggestion_matches = find_item(best["item"])
            if suggestion_matches:
                return suggestion_matches[0]
    return None


def _describe_selected_addons(item_code: str, choices_text: str) -> list[str]:
    if not choices_text:
        return []

    choices_lower = choices_text.lower()
    addon_parts: list[str] = []
    for req in CHOICE_REQUIREMENTS.get(item_code, []):
        impact = req.get("price_impact", 0)
        if isinstance(impact, dict):
            for option, amount in impact.items():
                option_clean = _clean_choice_label(option).lower()
                if option_clean and option_clean in choices_lower and float(amount or 0) > 0:
                    addon_parts.append(f"+${float(amount):.2f} {_clean_choice_label(option)}")
                    break
        elif isinstance(impact, (int, float)) and impact > 0:
            for option in req.get("options", []):
                option_clean = _clean_choice_label(option).lower()
                if option_clean and option_clean in choices_lower:
                    addon_parts.append(f"+${float(impact):.2f} {_clean_choice_label(option)}")
                    break
    return addon_parts


async def _send_sms(to_number: str, body: str):
    if not TWILIO_ACCOUNT_SID or not TWILIO_AUTH_TOKEN or not to_number:
        return
    to_clean = to_number.strip()
    if not to_clean.startswith("+"):
        to_clean = f"+1{to_clean}" if len(to_clean) == 10 else f"+{to_clean}"
    url = f"https://api.twilio.com/2010-04-01/Accounts/{TWILIO_ACCOUNT_SID}/Messages.json"
    auth = aiohttp.BasicAuth(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, auth=auth, data={"From": TWILIO_FROM_NUMBER, "To": to_clean, "Body": body}) as resp:
                if resp.status in (200, 201):
                    r = await resp.json()
                    logger.info(f"SMS sent to ***{to_clean[-4:]}: SID={r.get('sid')}")
                else:
                    logger.error(f"SMS failed: {resp.status} - {await resp.text()}")
    except Exception as e:
        logger.error(f"SMS error: {e}")


# ─── API Helpers ─────────────────────────────────────────────────────────────


async def _api_get_session() -> aiohttp.ClientSession:
    """Create a new authenticated session with its own cookie jar.
    Each call gets an isolated session to prevent concurrent calls from
    sharing or corrupting auth state."""
    cookie_jar = aiohttp.CookieJar()
    session = aiohttp.ClientSession(cookie_jar=cookie_jar)
    try:
        async with session.post(f"{API_BASE}/api/auth/login", json={"email": API_EMAIL, "password": API_PASSWORD}) as resp:
            if resp.status == 200:
                logger.info("API login successful (per-call session)")
            else:
                logger.error(f"API login failed: {resp.status}")
    except Exception as e:
        logger.error(f"API login error: {e}")
    return session


async def _api_post(path: str, payload: dict) -> tuple[int, dict]:
    session = await _api_get_session()
    try:
        async with session.post(f"{API_BASE}{path}", json=payload) as resp:
            try:
                result = await resp.json()
            except Exception:
                result = {"error": await resp.text()}
            return resp.status, result
    finally:
        await session.close()


# ─── Claude Tools Definition ────────────────────────────────────────────────

CLAUDE_TOOLS = [
    {
        "name": "search_menu",
        "description": "Search the restaurant menu by name, category, or keyword. Returns matching items with prices.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search term, e.g. 'tonkotsu', 'ramen', 'chicken', 'appetizer'"}
            },
            "required": ["query"]
        }
    },
    {
        "name": "get_full_menu",
        "description": "Get the popular items from each category. Use when customer says 'menu' or 'what do you have'.",
        "input_schema": {"type": "object", "properties": {}}
    },
    {
        "name": "add_to_cart",
        "description": "Add an item to the customer's order. Include any choices (pork/chicken, spicy/nonspicy, rice type, etc.) in the notes.",
        "input_schema": {
            "type": "object",
            "properties": {
                "item_name": {"type": "string", "description": "Menu item name, e.g. 'Tonkotsu Ramen'"},
                "quantity": {"type": "integer", "description": "Number of this item", "default": 1},
                "notes": {"type": "string", "description": "Choices and modifications, e.g. 'Pork, Spicy, Thick Noodles' or 'Fried Rice (+$1.25)' or 'Pan Fried'"},
                "unit_price": {"type": "number", "description": "Price per item including any add-ons"}
            },
            "required": ["item_name", "quantity", "unit_price"]
        }
    },
    {
        "name": "remove_from_cart",
        "description": "Remove an item from the customer's order.",
        "input_schema": {
            "type": "object",
            "properties": {
                "item_name": {"type": "string", "description": "Name of item to remove"}
            },
            "required": ["item_name"]
        }
    },
    {
        "name": "view_cart",
        "description": "Show the current order summary with all items and subtotal.",
        "input_schema": {"type": "object", "properties": {}}
    },
    {
        "name": "place_order",
        "description": "Place the final order. Only call this after the customer has confirmed their order and you have all items.",
        "input_schema": {
            "type": "object",
            "properties": {
                "pickup_time": {"type": "string", "description": "When customer wants to pick up, e.g. 'ASAP' or '6:30 PM'"}
            },
            "required": ["pickup_time"]
        }
    },
]

CLAUDE_SYSTEM_PROMPT = f"""You are Mia, a friendly SMS ordering assistant for {RESTAURANT_NAME} ({RESTAURANT_ADDRESS}).

RULES:
- Keep replies short. Aim for under 160 characters when possible.
- We are pickup only.
- Use the search_menu tool to look up items and prices. Never guess prices.
- Use add_to_cart only after all required choices are clear.
- Ask required choices one at a time. Follow the MUST ASK notes from the menu tools.
- Lunch Specials are only available Tuesday through Saturday, 11:30 AM to 3:30 PM, except holidays.
- If the customer asks for a seasonal whole fish item, say the price is seasonal and suggest calling the restaurant.
- Do not ask for the customer's name. Use the phone number as the order identity.
- When the customer is done, use view_cart, confirm the order, then use place_order.
- For ASAP pickup, say about 15-30 minutes unless the store says otherwise.
- Store hours: Monday closed; Tuesday-Thursday 11:00 AM-9:30 PM; Friday-Saturday 11:00 AM-10:30 PM; Sunday 12:00 PM-9:30 PM.

Current time: {datetime.now(TZ).strftime('%A %I:%M %p')}
"""


# ─── Claude Tool Handlers ───────────────────────────────────────────────────

def _handle_tool_call(tool_name: str, tool_input: dict, session: dict) -> str:
    """Execute a tool call and return the result as a string."""

    if tool_name == "search_menu":
        query = tool_input.get("query", "")
        results = find_item(query)
        if not results:
            # Try category search
            results = [item for item in MENU if query.lower() in item.get("category", "").lower()]
        if not results:
            return f"No items found for '{query}'. Try a different search term."
        lines = []
        for item in results[:8]:
            choices = get_choices_for_item(item["code"])
            choice_note = f" — MUST ASK: {', '.join(c['prompt'] for c in choices)}" if choices else ""
            spicy = " 🌶" if item.get("spicy") else ""
            price_label = "Seasonal price - call restaurant" if item.get("seasonal") else f"${item['price']:.2f}"
            lines.append(f"{item['code']} {item['name']} {price_label}{spicy}{choice_note}")
        return "\n".join(lines)

    elif tool_name == "get_full_menu":
        return format_popular_menu()

    elif tool_name == "add_to_cart":
        item_name = tool_input.get("item_name", "")
        qty = tool_input.get("quantity", 1)
        notes = tool_input.get("notes", "")
        price = tool_input.get("unit_price", 0)

        # POKE BOWL PROTEIN CHECK — enforce 2 for regular, 3 for large
        name_lower = item_name.lower()
        notes_lower = notes.lower()
        if "poke" in name_lower and "regular" in (name_lower + " " + notes_lower):
            # Count proteins in notes
            poke_proteins = ["ahi tuna", "salmon", "shrimp", "spicy tuna", "spicy salmon", "chicken", "tofu", "shrimp tempura", "crab"]
            protein_count = sum(1 for p in poke_proteins if p in notes_lower)
            if protein_count > 2:
                return f"ERROR: Regular Poke Bowl only allows 2 proteins, but you selected {protein_count}. Please choose only 2, or upgrade to Large ($15.95) for 3 proteins."
        if "poke" in name_lower and "large" in (name_lower + " " + notes_lower):
            poke_proteins = ["ahi tuna", "salmon", "shrimp", "spicy tuna", "spicy salmon", "chicken", "tofu", "shrimp tempura", "crab"]
            protein_count = sum(1 for p in poke_proteins if p in notes_lower)
            if protein_count > 3:
                return f"ERROR: Large Poke Bowl only allows 3 proteins, but you selected {protein_count}. Please choose only 3."

        display_name = f"{item_name} ({notes})" if notes else item_name
        cart_item = {"name": display_name, "quantity": qty, "price": price, "notes": notes}
        session["cart"].append(cart_item)
        subtotal = sum(i["price"] * i["quantity"] for i in session["cart"])
        return f"Added: {qty}x {display_name} ${price:.2f}. Subtotal: ${subtotal:.2f}"

    elif tool_name == "remove_from_cart":
        item_name = tool_input.get("item_name", "").lower()
        for i, cart_item in enumerate(session["cart"]):
            if item_name in cart_item["name"].lower():
                removed = session["cart"].pop(i)
                subtotal = sum(i["price"] * i["quantity"] for i in session["cart"])
                return f"Removed: {removed['name']}. Subtotal: ${subtotal:.2f}"
        return f"'{item_name}' not found in your order."

    elif tool_name == "view_cart":
        if not session["cart"]:
            return "Your cart is empty."
        lines = []
        for item in session["cart"]:
            lines.append(f"{item['quantity']}x {item['name']} ${item['price'] * item['quantity']:.2f}")
        subtotal = sum(i["price"] * i["quantity"] for i in session["cart"])
        lines.append(f"Subtotal: ${subtotal:.2f}")
        return "\n".join(lines)

    elif tool_name == "place_order":
        if not session["cart"]:
            return "Cart is empty. Cannot place order."
        pickup_time = tool_input.get("pickup_time", "ASAP")
        # Will be handled by the caller
        return f"ORDER_READY|{pickup_time}"

    return "Unknown tool."


# ─── Claude Conversation ────────────────────────────────────────────────────

def _process_message_with_claude(session: dict, user_message: str) -> str:
    """Send message to Claude, handle tool calls, return final reply."""
    if not claude_client:
        return "Sorry, our ordering system is temporarily unavailable. Please call (732) 906-2223."

    # Build conversation history
    messages = session.get("conversation_history", [])
    messages.append({"role": "user", "content": user_message})

    # Keep only last 20 messages to avoid context overflow
    if len(messages) > 20:
        messages = messages[-20:]

    max_iterations = 5

    for _ in range(max_iterations):
        try:
            response = claude_client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=300,
                system=CLAUDE_SYSTEM_PROMPT,
                tools=CLAUDE_TOOLS,
                messages=messages,
            )
        except Exception as e:
            logger.error(f"Claude API error: {e}")
            return "Sorry, there was an error. Please try again or call (732) 906-2223."

        # Convert response.content to serializable dicts
        content_dicts = []
        for block in response.content:
            if block.type == "text":
                content_dicts.append({"type": "text", "text": block.text})
            elif block.type == "tool_use":
                content_dicts.append({"type": "tool_use", "id": block.id, "name": block.name, "input": block.input})

        if response.stop_reason == "tool_use":
            tool_results = []
            for block in response.content:
                if block.type == "tool_use":
                    result = _handle_tool_call(block.name, block.input, session)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result,
                    })
                    logger.info(f"Tool: {block.name}({json.dumps(block.input)[:80]}) → {result[:80]}")

                    if block.name == "place_order" and result.startswith("ORDER_READY|"):
                        session["_pending_order"] = result.split("|")[1]

            messages.append({"role": "assistant", "content": content_dicts})
            messages.append({"role": "user", "content": tool_results})
            continue

        # Text response
        text_reply = ""
        for block in response.content:
            if hasattr(block, "text"):
                text_reply += block.text

        messages.append({"role": "assistant", "content": content_dicts})
        session["conversation_history"] = messages

        return text_reply.strip()

    return "Sorry, I had trouble processing that. Could you try again?"


# ─── SMS Handler ─────────────────────────────────────────────────────────────

async def _handle_sms_message(phone: str, message: str) -> str:
    """Process incoming SMS and return reply."""
    session = _get_session(phone)

    if not session:
        if not _is_open():
            return SMS_OUTSIDE_HOURS_MESSAGE
        session = _new_session(phone)
        _save_session(phone, session)
        return SMS_WELCOME_MESSAGE

    session["message_count"] += 1
    if session["message_count"] > MAX_MESSAGES_PER_SESSION:
        _delete_session(phone)
        return "Session limit reached. Please call (732) 906-2223 to order."

    # Let Claude handle the conversation
    reply = _process_message_with_claude(session, message)

    # Check if order needs to be placed
    if session.get("_pending_order"):
        pickup_time = session.pop("_pending_order")
        order_result = await _place_order_api(session, pickup_time)
        if order_result:
            reply += f"\n\n{order_result}"

    _save_session(phone, session)
    return reply


async def _place_order_api(session: dict, pickup_time: str) -> str:
    """Actually place the order via miaojieai API."""
    phone = session["customer_phone"]
    phone_last4 = phone[-4:] if len(phone) >= 4 else "0000"
    order_items = [{"name": i["name"], "price": i["price"], "quantity": i["quantity"]} for i in session["cart"]]
    total = sum(i["price"] * i["quantity"] for i in session["cart"])

    payload = {
        "storeId": STORE_ID,
        "customerName": f"SMS #{phone_last4}",
        "customerPhone": phone,
        "items": order_items,
        "total": f"{total:.2f}",
        "paymentMethod": "online",
        "notes": f"SMS Order - Pickup: {pickup_time}",
        "currency": "USD",
    }

    status_code, result = await _api_post("/api/orders", payload)
    if status_code in (200, 201):
        order_obj = result.get("order", result)
        raw_id = order_obj.get("id", order_obj.get("orderId", ""))
        order_id = raw_id[:8].upper() if len(raw_id) > 8 else raw_id
        payment_url = result.get("payment_url", order_obj.get("paymentUrl", ""))
        session["order_id"] = order_id

        # Notify boss + print receipt
        await _notify_boss_order(session, order_id, total)
        phone_last4 = phone[-4:] if len(phone) >= 4 else ""
        await _print_receipt(order_items, total, "ASAP", phone_last4)

        if payment_url:
            return f"Order #{order_id} placed! Pay here:\n{payment_url}\n\nPickup at 9 Lincoln Highway 27, Edison, NJ 08820."
        else:
            return f"Order #{order_id} confirmed! Total: ${total:.2f}. Pay at pickup.\n\nReady in 10-30 min at 9 Lincoln Highway 27."
    else:
        logger.error(f"Order API failed: {status_code} - {result}")
        return "Sorry, there was an issue placing your order. Please call (732) 906-2223."


async def _notify_boss_order(session: dict, order_id: str, total: float):
    now = datetime.now(TZ).strftime("%I:%M %p")
    phone = session.get("customer_phone", "")

    # Telegram — structured format
    tg_lines = [f"<b>NEW SMS ORDER — Meima</b>", f"Time: {now}"]
    if phone:
        tg_lines.append(f"Phone: {phone}")
    tg_lines.append("")
    for item in session["cart"]:
        tg_lines.append(f"{item['quantity']}x {item['name']}  ${item['price'] * item['quantity']:.2f}")
        notes = item.get("notes", "")
        if notes:
            tg_lines.append(f"     - {notes}")
    tg_lines.append("")
    tg_lines.append(f"<b>Total: ${total:.2f}</b>")
    tg_lines.append("Pickup: ASAP (10-30 min)")
    await _alert("\n".join(tg_lines))

    # Boss SMS
    items_str = ", ".join(f"{i['quantity']}x {i['name']}" for i in session["cart"][:5])
    sms_body = f"Meima ORDER: {items_str}. Total: ${total:.2f}"
    if len(sms_body) > 160:
        sms_body = sms_body[:157] + "..."
    await _send_sms(BOSS_PHONE, sms_body)


# ─── FastAPI App ─────────────────────────────────────────────────────────────

app = FastAPI(title="Meima Restaurant Server")


@app.get("/health")
async def health():
    return {"status": "ok", "store": RESTAURANT_NAME, "redis": _redis_client is not None, "claude": claude_client is not None}


@app.post("/sms/init")
async def sms_init(request: Request):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON"}, status_code=400)

    # Log full request body for debugging
    logger.info(f"sms/init: body={json.dumps(body)[:300]}")

    phone = body.get("customer_phone", "").strip()
    call_id = body.get("call_id", "")

    # Retell register-phone-call mode doesn't resolve template variables —
    # detect {{...}} and fall back to Redis-stored caller number
    if not phone or "{{" in phone:
        resolved = None
        if _redis_client:
            # Prefer call_id-based lookup (Retell includes call_id in tool call body)
            if call_id:
                resolved = _redis_client.get(f"meima:caller:{call_id}") or ""
                logger.info(f"sms/init: resolved from call_id {call_id[:12]}: ***{resolved[-4:] if resolved else '?'}")
            # Fallback to latest caller
            if not resolved:
                resolved = _redis_client.get("meima:latest_caller") or ""
                logger.info(f"sms/init: resolved from latest_caller: ***{resolved[-4:] if resolved else '?'}")
        phone = resolved or ""
    if not phone:
        logger.error(f"sms/init: no phone resolved. call_id={call_id}, redis={_redis_client is not None}")
        return JSONResponse({"error": "customer_phone required"}, status_code=400)
    if not phone.startswith("+"):
        phone = f"+1{phone}" if len(phone) == 10 else f"+{phone}"

    if not _is_open():
        await _send_sms(phone, SMS_OUTSIDE_HOURS_MESSAGE)
        return {"status": "closed"}

    session = _new_session(phone)
    _save_session(phone, session)
    await _send_sms(phone, SMS_WELCOME_MESSAGE)

    # Register with dispatcher
    dispatcher_url = os.getenv("SMS_DISPATCHER_URL", "https://sms-dispatcher-production.up.railway.app")
    try:
        async with aiohttp.ClientSession() as sess:
            await sess.post(f"{dispatcher_url}/sms/register", json={
                "phone": phone,
                "server_url": SERVER_PUBLIC_URL or "",
                "store_id": STORE_ID,
                "store_name": RESTAURANT_NAME,
            }, timeout=aiohttp.ClientTimeout(total=5))
        logger.info(f"Route registered for ***{phone[-4:]}")
    except Exception as e:
        logger.warning(f"Dispatcher registration failed: {e}")

    logger.info(f"SMS session started for ***{phone[-4:]}")
    return {"status": "ok", "session_id": session.get("session_id", "")}


@app.post("/sms/incoming")
async def sms_incoming(request: Request):
    try:
        form = await request.form()
    except Exception:
        return Response(content='<?xml version="1.0"?><Response></Response>', media_type="application/xml")

    from_number = str(form.get("From", "")).strip()
    body = str(form.get("Body", "")).strip()
    if not from_number or not body:
        return Response(content='<?xml version="1.0"?><Response></Response>', media_type="application/xml")

    logger.info(f"SMS from ***{from_number[-4:]}: {body[:60]}")

    # Send immediate acknowledgment so customer knows we're processing
    await _send_sms(from_number, "Got it, one moment... ⏳")

    reply = await _handle_sms_message(from_number, body)
    await _send_sms(from_number, reply)
    return Response(content='<?xml version="1.0"?><Response></Response>', media_type="application/xml")


# ─── Telegram ────────────────────────────────────────────────────────────────

async def _send_telegram(message: str):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        async with aiohttp.ClientSession() as session:
            await session.post(url, json={"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "HTML"})
    except Exception as e:
        logger.error(f"Telegram failed: {e}")


async def _alert(message: str):
    if TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID:
        await _send_telegram(message)
    else:
        logger.info(f"ALERT: {message}")


# ─── Local Print Queue (Redis-backed) ───────────────────────────────────────

async def _print_receipt(items: list, total: float, pickup_time: str = "ASAP", phone_last4: str = "", customer_phone: str = "", order_id: str = ""):
    """Queue order receipt as a print job in Redis. The local print agent polls and prints via ESC/POS."""
    now = datetime.now(TZ)

    # Daily order number (from Redis or fallback)
    day_key = f"meima:order_count:{now.strftime('%Y%m%d')}"
    order_num = 1
    if _redis_client:
        try:
            order_num = _redis_client.incr(day_key)
            _redis_client.expire(day_key, 86400)
        except Exception:
            pass

    tax_rate = TAX_RATE
    subtotal = round(total, 2)
    tax = round(subtotal * tax_rate, 2)
    bill_total = round(subtotal + tax, 2)

    # Format phone for display
    clean_phone = ""
    if customer_phone:
        cp = customer_phone
        if len(cp) == 12 and cp.startswith("+1"):
            clean_phone = f"({cp[2:5]}){cp[5:8]}-{cp[8:]}"
        elif len(cp) == 11 and cp.startswith("1"):
            clean_phone = f"({cp[1:4]}){cp[4:7]}-{cp[7:]}"
        else:
            clean_phone = cp

    # Build structured print job (print agent handles ESC/POS formatting)
    job_id = f"pj_{uuid4().hex[:12]}"
    job = {
        "job_id": job_id,
        "created_at": now.isoformat(),
        "order_num": f"{order_num:04d}",
        "items": [
            {
                "name": _split_item_name(item.get("name", "?") if isinstance(item, dict) else str(item))[0],
                "quantity": int(item.get("quantity", 1) or 1) if isinstance(item, dict) else 1,
                "price": float(item.get("price", 0) or 0) if isinstance(item, dict) else 0,
                "notes": (item.get("notes", "") or "") if isinstance(item, dict) else "",
                "extras": _split_item_name(item.get("name", "?") if isinstance(item, dict) else str(item))[1],
            }
            for item in items
        ],
        "subtotal": subtotal,
        "tax": tax,
        "total": bill_total,
        "customer_phone": clean_phone,
        "pickup_time": pickup_time or "ASAP",
        "type": "Call In",
        "order_type": "Pick Up",
        "order_id": order_id or "",
        "customer_name": "",
        "payment_status": "UNPAID",
    }

    # Dual print: FeiE (总单/客户单) + Redis queue (厨房单)
    # FeiE cloud printer — fire and forget (China API, high latency from US)
    if FEIE_USER and FEIE_UKEY and FEIE_SN:
        asyncio.create_task(_print_feie(job, order_num, bill_total))

    # Local printer — kitchen ticket via Redis queue
    if _redis_client:
        try:
            key = f"{PRINT_JOBS_PREFIX}{job_id}"
            _redis_client.setex(key, 3600, json.dumps(job))
            logger.info(f"Kitchen print queued: {job_id} | order #{order_num:04d} | total=${bill_total:.2f}")
        except Exception as e:
            logger.error(f"Failed to queue kitchen print: {e}")


async def _print_feie(job: dict, order_num: int, bill_total: float):
    """Send receipt to FeiE cloud printer. Fallback/alternative to local printing."""
    import hashlib
    if not FEIE_USER or not FEIE_UKEY or not FEIE_SN:
        logger.warning("FeiE credentials not set, skipping cloud print")
        return

    stime = str(int(datetime.now(timezone.utc).timestamp()))
    sig = hashlib.sha1((FEIE_USER + FEIE_UKEY + stime).encode()).hexdigest()

    # Build FeiE receipt — 58mm paper, ~32 chars/line, NO bold
    W = 32  # chars per line for 58mm
    now_display = datetime.now(TZ).strftime("%b %d,%Y %I:%M:%S %p")
    order_id_raw = job.get("order_id", "")
    short_id = order_id_raw[:6].upper() if order_id_raw else f"K{job['order_num']}"
    customer_phone = job.get("customer_phone", "")
    customer_name = job.get("customer_name", "")
    payment_status = job.get("payment_status", "UNPAID")

    def lr(left, right):
        """Left-right align within W chars."""
        gap = W - len(left) - len(right)
        return left + (" " * max(gap, 1)) + right

    lines = []
    # Header
    lines.append("<C>Meima Restaurant</C>")
    lines.append("<C>Colonial Village Shopping Center</C>")
    lines.append("<C>9 Lincoln Highway 27, Edison, NJ 08820</C>")
    lines.append(f"<C>{RESTAURANT_PHONE}</C>")
    lines.append("<C>--------------------------------</C>")

    # Order info
    lines.append(lr("TAKE OUT", f"#{job['order_num']}"))
    lines.append(lr("Call In", f"Order: {short_id}"))
    lines.append(f"<C>{now_display}</C>")
    lines.append("<C>--------------------------------</C>")

    # Customer
    if customer_phone:
        display = customer_name if customer_name else ""
        if display and customer_phone:
            lines.append(f"{display} {customer_phone}")
        else:
            lines.append(customer_phone)
        lines.append("<C>--------------------------------</C>")

    # Items
    for item in job.get("items", []):
        qty = int(item.get("quantity", 1) or 1)
        name = item.get("name", "?") or "?"
        extras = item.get("extras", []) or []
        price = float(item.get("price", 0) or 0) * qty
        price_str = f"${price:.2f}"

        # Qty + name left, price right
        item_label = f"{qty}   {name}"
        if len(item_label) + len(price_str) + 1 <= W:
            lines.append(lr(item_label, price_str))
        else:
            # Name too long — wrap
            lines.append(f"{qty}   {name}")
            lines.append(lr("", price_str))

        # Choices indented
        for extra in extras:
            lines.append(f"      {extra}")

        # Notes indented
        notes = item.get("notes", "")
        if notes:
            for note in notes.split(","):
                note = note.strip()
                if note and note.upper() not in [e.upper() for e in extras]:
                    lines.append(f"      {note}")

    lines.append("<C>--------------------------------</C>")

    # Totals
    lines.append(lr("Subtotal", f"${float(job.get('subtotal', 0) or 0):.2f}"))
    lines.append(lr("Tax", f"${float(job.get('tax', 0) or 0):.2f}"))
    lines.append(lr("Bill Total", f"${float(job.get('total', 0) or 0):.2f}"))
    lines.append(f"<C>------{payment_status}------</C>")
    lines.append("<BR><BR><BR>")
    content = "<BR>".join(lines)

    # Retry up to 2 times with increasing timeout (FeiE API is in China, high latency from US)
    for attempt in range(2):
        timeout_secs = 30 + attempt * 15  # 30s first, 45s retry
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post("http://api.feieyun.cn/Api/Open/", data={
                    "user": FEIE_USER, "stime": stime, "sig": sig,
                    "apiname": "Open_printMsg", "sn": FEIE_SN,
                    "content": content, "times": "1",
                }, timeout=aiohttp.ClientTimeout(total=timeout_secs)) as resp:
                    result = await resp.json(content_type=None)
                    if result.get("ret") == 0:
                        logger.info(f"FeiE print sent: {result.get('data')}")
                        return  # success
                    else:
                        logger.error(f"FeiE print failed (attempt {attempt+1}): {result}")
        except (TimeoutError, asyncio.TimeoutError) as e:
            logger.warning(f"FeiE print timeout (attempt {attempt+1}, {timeout_secs}s)")
            if attempt == 0:
                await asyncio.sleep(2)  # brief pause before retry
                continue
        except Exception as e:
            import traceback
            logger.error(f"FeiE print error (attempt {attempt+1}): {e}\n{traceback.format_exc()}")
            break  # non-timeout errors don't retry


# ─── Print Job Endpoints ─────────────────────────────────────────────────────

@app.get("/print-jobs/pending")
async def get_pending_print_jobs():
    """Return all pending print jobs. Polled by the local print agent."""
    if not _redis_client:
        return JSONResponse(content={"jobs": []})
    try:
        keys = _redis_client.keys(f"{PRINT_JOBS_PREFIX}*")
        jobs = []
        for key in keys:
            raw = _redis_client.get(key)
            if raw:
                try:
                    jobs.append(json.loads(raw))
                except Exception:
                    pass
        # Return oldest first (sorted by created_at)
        jobs.sort(key=lambda j: j.get("created_at", ""))
        return JSONResponse(content={"jobs": jobs})
    except Exception as e:
        logger.error(f"Error fetching print jobs: {e}")
        return JSONResponse(content={"jobs": []})


@app.post("/print-jobs/{job_id}/done")
async def mark_print_job_done(job_id: str):
    """Mark a print job as completed (deletes it from Redis)."""
    if not _redis_client:
        return JSONResponse(content={"result": "ok", "note": "redis unavailable"})
    try:
        key = f"{PRINT_JOBS_PREFIX}{job_id}"
        deleted = _redis_client.delete(key)
        if deleted:
            logger.info(f"Print job completed: {job_id}")
            return JSONResponse(content={"result": "ok", "job_id": job_id})
        else:
            return JSONResponse(content={"result": "not_found", "job_id": job_id}, status_code=404)
    except Exception as e:
        logger.error(f"Error completing print job {job_id}: {e}")
        return JSONResponse(content={"result": "error"}, status_code=500)


# ─── Send SMS (called by Retell Conversation Flow tools) ────────────────────

@app.post("/send-sms")
async def send_sms_endpoint(request: Request):
    """Retell calls this to send SMS. Replaces miaojieai.com/api/retell/send-sms."""
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(content={"success": True})

    to = body.get("to", "")
    message = body.get("message", "")
    from_num = body.get("from", "")

    if not to or not message:
        return JSONResponse(content={"success": False, "error": "missing to or message"})

    # Clean phone number
    if "{{" in to:
        return JSONResponse(content={"success": True, "note": "skipped - template variable"})

    await _send_sms(to, message)
    return JSONResponse(content={"success": True})


# ─── Order Notification ─────────────────────────────────────────────────────

@app.post("/notify/order")
async def notify_order(request: Request):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(content={"result": "ok"})
    args = body.get("arguments", body.get("args", body))
    customer_phone = args.get("customer_phone", "")
    # Clean up phone - remove template variables
    if not customer_phone or "{{" in customer_phone or not customer_phone.replace("+", "").replace("-", "").replace(" ", "").isdigit():
        customer_phone = ""
    now = datetime.now(TZ).strftime("%I:%M %p")

    # --- Parse items: prefer structured JSON array, fall back to text ---
    import re
    parsed_items = []
    total_parsed = 0

    # Option 1: structured items array (from tool call)
    items_raw = args.get("items")
    if items_raw:
        if isinstance(items_raw, str):
            try:
                items_raw = json.loads(items_raw)
            except Exception:
                items_raw = None
        if isinstance(items_raw, list):
            for item in items_raw:
                parsed_items.append({
                    "name": item.get("name", "?"),
                    "quantity": item.get("quantity", 1),
                    "price": float(item.get("price", 0)),
                })
                total_parsed += float(item.get("price", 0)) * item.get("quantity", 1)

    # Option 2: text summary with "1x Item $Price" format
    if not parsed_items:
        order_summary = args.get("order_summary", "New order")
        order_summary = order_summary.replace("{{user_number}}", "").replace("Order #:", "").strip()
        item_matches = re.findall(r'(\d+)\s*x\s+([^$,]+?)\s*\$?(\d+\.\d{2})', order_summary)
        if item_matches:
            for qty_s, name, price_s in item_matches:
                parsed_items.append({"name": name.strip(), "quantity": int(qty_s), "price": float(price_s)})
                total_parsed += float(price_s) * int(qty_s)

    # Option 3: comma-separated item names (no prices) — split into separate items
    if not parsed_items:
        order_summary = args.get("order_summary", "New order")
        order_summary = order_summary.replace("{{user_number}}", "").strip()
        total_match = re.search(r'Total:\s*\$?(\d+\.\d{2})', order_summary)
        if total_match:
            total_parsed = float(total_match.group(1))
        raw_items = order_summary.split(". Total")[0].strip()
        for item_name in raw_items.split(","):
            item_name = item_name.strip().rstrip(".")
            if item_name:
                parsed_items.append({"name": item_name, "quantity": 1, "price": 0})

    # Override total if provided directly
    total_override = args.get("total")
    if total_override:
        try:
            total_parsed = float(str(total_override).replace("$", ""))
        except Exception:
            pass
    if not total_parsed:
        total_match = re.search(r'Total:\s*\$?(\d+\.\d{2})', args.get("order_summary", ""))
        if total_match:
            total_parsed = float(total_match.group(1))

    # Telegram notification — clean structured format
    tg_lines = [f"<b>🍜 NEW ORDER — Meima</b>", f"Time: {now}"]
    if customer_phone:
        cp = customer_phone
        if len(cp) >= 10:
            digits = cp.replace("+", "").replace("-", "").replace(" ", "")
            if digits.startswith("1") and len(digits) == 11:
                digits = digits[1:]
            if len(digits) == 10:
                cp = f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"
        tg_lines.append(f"Phone: {cp}")
    tg_lines.append("")
    for item in parsed_items:
        price_str = f"  ${item['price'] * item['quantity']:.2f}" if item['price'] > 0 else ""
        tg_lines.append(f"  {item['quantity']}x {item['name']}{price_str}")
    tg_lines.append("")
    if total_parsed > 0:
        tg_lines.append(f"<b>Total: ${total_parsed:.2f}</b>")
    tg_lines.append("Pickup: ASAP (10-30 min)")
    await _alert("\n".join(tg_lines))

    # Boss SMS — no truncation, Twilio supports long SMS via segment concatenation
    sms_lines = ["Meima ORDER:"]
    for i in parsed_items:
        sms_lines.append(f"- {i['quantity']}x {i['name']}")
    if total_parsed > 0:
        sms_lines.append(f"Total: ${total_parsed:.2f}")
    sms_lines.append("Pickup: ASAP")
    await _send_sms(BOSS_PHONE, "\n".join(sms_lines))

    # Print receipt
    phone_last4 = customer_phone[-4:] if customer_phone and len(customer_phone) >= 4 else ""
    await _print_receipt(parsed_items, total_parsed, "ASAP", phone_last4, customer_phone)

    # Mark as printed so post-call webhook won't print again
    if _redis_client and customer_phone:
        phone_clean = customer_phone.replace("+", "").replace("-", "").replace(" ", "")
        _redis_client.setex(f"meima:already_printed:{phone_clean}", 300, "1")

    return JSONResponse(content={"result": "Notification sent."})


# ─── Conference Transfer ────────────────────────────────────────────────────

from xml.sax.saxutils import escape as xml_escape


@app.get("/twiml/conference-wait")
@app.post("/twiml/conference-wait")
async def twiml_conference_wait(request: Request):
    return Response(
        content='<Response><Say>Please hold while we connect you.</Say><Play loop="0">http://com.twilio.sounds.music.s3.amazonaws.com/MARKOVICHAMP-B8dc.mp3</Play></Response>',
        media_type="application/xml",
    )


@app.post("/tools/transfer_call")
async def tool_transfer_call(request: Request):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(content={"result": "Transfer failed."}, status_code=400)

    args = body.get("arguments", body.get("args", body))
    customer_phone = args.get("customer_phone", "")
    customer_name = args.get("customer_name", "unknown")
    transfer_to = TRANSFER_NUMBER or BOSS_PHONE

    if not TWILIO_ACCOUNT_SID or not TWILIO_AUTH_TOKEN:
        return JSONResponse(content={"result": "Transfer failed."})

    auth = aiohttp.BasicAuth(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
    base = f"https://api.twilio.com/2010-04-01/Accounts/{TWILIO_ACCOUNT_SID}"
    conf_name = f"meima-transfer-{int(datetime.now(timezone.utc).timestamp())}"

    await _alert(f"<b>TRANSFER — Meima</b>\nCustomer: {customer_name}\nPhone: {customer_phone}\nTo: {transfer_to}")

    try:
        async with aiohttp.ClientSession() as sess:
            # Search by TWILIO_MEIMA_NUMBER first (primary), then fall back to RETELL_PHONE_NUMBER (old number)
            search_numbers = [n for n in [TWILIO_MEIMA_NUMBER, TWILIO_FROM_NUMBER, RETELL_PHONE_NUMBER] if n]
            all_active_calls: list = []
            for search_number in search_numbers:
                search_url = f"{base}/Calls.json?To={search_number.replace('+','%2B')}&Status=in-progress&PageSize=5"
                async with sess.get(search_url, auth=auth) as resp:
                    calls_data = await resp.json()
                all_active_calls.extend(calls_data.get("calls", []))

            active_calls = all_active_calls
            customer_call_sid = None
            for c in active_calls:
                if c.get("from", "").replace("+", "") == customer_phone.replace("+", ""):
                    customer_call_sid = c.get("sid")
                    break
            if not customer_call_sid and active_calls:
                customer_call_sid = active_calls[0].get("sid")

            if not customer_call_sid:
                boss_twiml = f'<Response><Say>Customer transfer from Meima.</Say><Dial callerId="{TWILIO_FROM_NUMBER}"><Number>{customer_phone}</Number></Dial></Response>'
                async with sess.post(f"{base}/Calls.json", auth=auth, data={"To": transfer_to, "From": TWILIO_FROM_NUMBER, "Twiml": boss_twiml}) as resp:
                    pass
                return JSONResponse(content={"result": "Transfer initiated. Tell the customer: Our staff will call you right back."})

            webhook_host = os.getenv("RAILWAY_PUBLIC_DOMAIN", "")
            if webhook_host and not webhook_host.startswith("http"):
                webhook_host = f"https://{webhook_host}"
            wait_url = f"{webhook_host}/twiml/conference-wait" if webhook_host else ""
            rec_callback = f"{webhook_host}/conference-recording" if webhook_host else ""
            rec_attrs = f' record="record-from-start" recordingStatusCallback="{rec_callback}" recordingStatusCallbackEvent="completed"' if rec_callback else ""

            conf_twiml = f'<Response><Dial><Conference endConferenceOnExit="true" waitUrl="{wait_url}" waitMethod="GET"{rec_attrs}>{conf_name}</Conference></Dial></Response>'
            async with sess.post(f"{base}/Calls/{customer_call_sid}.json", auth=auth, data={"Twiml": conf_twiml}) as resp:
                if resp.status not in (200, 201):
                    return JSONResponse(content={"result": "Transfer failed."})

            boss_twiml = f'<Response><Say>Incoming customer call from {xml_escape(customer_name)} at Meima.</Say><Dial><Conference endConferenceOnExit="true" waitUrl="">{conf_name}</Conference></Dial></Response>'
            async with sess.post(f"{base}/Calls.json", auth=auth, data={"To": transfer_to, "From": TWILIO_FROM_NUMBER, "Twiml": boss_twiml}) as resp:
                if resp.status in (200, 201):
                    if _redis_client:
                        try:
                            _redis_client.setex(f"meima:conf:{conf_name}", 86400, json.dumps({"customer_name": customer_name, "customer_phone": customer_phone}))
                        except Exception:
                            pass
                    return JSONResponse(content={"result": "Transfer successful. Tell the customer: I'm transferring you now, please hold."})
                return JSONResponse(content={"result": "Transfer failed."})
    except Exception as e:
        logger.error(f"Transfer error: {e}")
        return JSONResponse(content={"result": "Transfer failed."})


@app.post("/conference-recording")
async def conference_recording_callback(request: Request):
    try:
        form = await request.form()
        data = dict(form)
    except Exception:
        return Response(status_code=200)
    recording_url = data.get("RecordingUrl", "")
    conf_sid = data.get("ConferenceSid", "")
    duration = data.get("RecordingDuration", "0")
    if recording_url:
        mp3_url = f"{recording_url}.mp3"
        call_meta = {}
        if _redis_client and conf_sid:
            try:
                auth = aiohttp.BasicAuth(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
                async with aiohttp.ClientSession() as sess:
                    async with sess.get(f"https://api.twilio.com/2010-04-01/Accounts/{TWILIO_ACCOUNT_SID}/Conferences/{conf_sid}.json", auth=auth) as resp:
                        if resp.status == 200:
                            friendly = (await resp.json()).get("friendly_name", "")
                            raw = _redis_client.get(f"meima:conf:{friendly}")
                            if raw:
                                call_meta = json.loads(raw)
            except Exception:
                pass
        await _alert(f"<b>TRANSFER RECORDING — Meima</b>\nCustomer: {call_meta.get('customer_name','?')}\nDuration: {duration}s\nListen: {mp3_url}")
    return Response(status_code=200)


@app.post("/stripe/webhook")
async def stripe_webhook(request: Request):
    try:
        body = await request.json()
    except Exception:
        return {"status": "ok"}
    if body.get("type") == "checkout.session.completed":
        metadata = body.get("data", {}).get("object", {}).get("metadata", {})
        phone = metadata.get("customer_phone", "")
        order_id = metadata.get("order_id", "")
        if phone:
            session = _get_session(phone)
            if session:
                _delete_session(phone)
                confirm = SMS_ORDER_CONFIRMED_TEMPLATE.format(order_id=order_id or "")
                await _send_sms(phone, confirm)
    return {"status": "ok"}


@app.post("/telegram/callback")
async def telegram_callback(request: Request):
    try:
        body = await request.json()
    except Exception:
        return {"ok": True}
    cq = body.get("callback_query")
    if cq and TELEGRAM_BOT_TOKEN:
        try:
            async with aiohttp.ClientSession() as sess:
                await sess.post(f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/answerCallbackQuery", json={"callback_query_id": cq.get("id", "")})
        except Exception:
            pass
    return {"ok": True}


@app.on_event("startup")
async def startup_event():
    if not TELEGRAM_BOT_TOKEN:
        return
    wh = os.getenv("RAILWAY_PUBLIC_DOMAIN", "")
    if not wh:
        return
    if not wh.startswith("http"):
        wh = f"https://{wh}"
    try:
        async with aiohttp.ClientSession() as sess:
            async with sess.post(f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/setWebhook", json={"url": f"{wh}/telegram/callback", "allowed_updates": ["callback_query"]}) as resp:
                r = await resp.json()
                logger.info(f"Telegram webhook: {'OK' if r.get('ok') else r}")
    except Exception as e:
        logger.error(f"Telegram webhook error: {e}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8080")))


# ─── Post-Call Webhook (sync conversations + catch missed notifications) ────

# ─── Save Order (called DURING call, stores in Redis, does NOT submit) ───────

@app.post("/orders/save")
async def save_order(request: Request):
    """Save order to Redis during the call. Actual submission happens in post-call webhook."""
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(content={"error": "invalid JSON"}, status_code=400)

    args = body.get("arguments", body.get("args", body))
    call_id = body.get("call_id", body.get("call", {}).get("call_id", "default"))

    # ── Simplified mode: confirm='yes' → use cached validate result ──
    if args.get("confirm") == "yes" and _redis_client:
        # Per-call cache key: try call_id-specific key first, fall back to global
        if call_id and call_id != "default":
            cache_key = f"meima:validated:{call_id}"
        else:
            cache_key = "meima:validated_order"
        cached_raw = _redis_client.get(cache_key)
        # Fallback: if per-call key not found, try the legacy global key
        if not cached_raw and cache_key != "meima:validated_order":
            cache_key = "meima:validated_order"
            cached_raw = _redis_client.get(cache_key)
        if cached_raw:
            order_data = json.loads(cached_raw)
            order_data["saved_at"] = datetime.now(TZ).isoformat()
            logger.info(f"save_order: using cached validate result, {len(order_data.get('items',[]))} items, ${order_data.get('total')}")
        else:
            logger.warning("save_order: confirm=yes but no cached validate result, falling back")
            return Response(content="ERROR: no validated order found. Call validate_order first.", media_type="text/plain")
    else:
        # ── Legacy mode: full items passed by LLM ──
        order_summary = args.get("order_summary", "")
        if order_summary and not args.get("items"):
            parsed_items = _parse_order_summary(order_summary)
            args["items"] = parsed_items
            logger.info(f"save_order: parsed order_summary into {len(parsed_items)} items")

        order_data = {
            "storeId": args.get("storeId", STORE_ID),
            "customerName": args.get("customerName", ""),
            "customerPhone": args.get("customerPhone", ""),
            "items": args.get("items", []),
            "total": args.get("total", "0"),
            "currency": args.get("currency", "USD"),
            "paymentMethod": args.get("paymentMethod", "online"),
            "notes": args.get("notes", ""),
            "saved_at": datetime.now(TZ).isoformat(),
        }

    # Clean phone — strip template vars
    phone = order_data["customerPhone"]
    if "{{" in phone or not phone.replace("+", "").replace("-", "").replace(" ", "").isdigit():
        order_data["customerPhone"] = ""

    # Generate a temporary order ID
    temp_id = str(uuid4())
    order_data["temp_id"] = temp_id

    # Store in Redis keyed by phone AND by call_id for reliable post-call lookup
    if _redis_client:
        phone_clean = order_data["customerPhone"].replace("+", "").replace("-", "").replace(" ", "")
        if phone_clean:
            key = f"meima:pending_order:{phone_clean}"
        else:
            key = f"meima:pending_order:temp:{temp_id}"
        _redis_client.setex(key, 600, json.dumps(order_data))  # TTL 10 minutes
        # Also store by call_id so post-call webhook can find it reliably
        if call_id and call_id != "default":
            call_key = f"meima:pending_order:call:{call_id}"
            _redis_client.setex(call_key, 600, json.dumps(order_data))
            logger.info(f"Order saved to Redis: {key} + {call_key} | items={len(order_data['items'])} | total=${order_data['total']}")
        else:
            logger.info(f"Order saved to Redis: {key} | items={len(order_data['items'])} | total=${order_data['total']}")
    else:
        logger.warning("Redis unavailable, saving order in memory")
        _sessions[f"pending:{temp_id}"] = order_data

    # Return a fake "success" response that looks like the miaojieai API
    # so the AI doesn't get confused
    return JSONResponse(content={
        "order": {
            "id": temp_id,
            "storeId": order_data["storeId"],
            "customerName": order_data["customerName"],
            "customerPhone": order_data["customerPhone"],
            "items": order_data["items"],
            "total": order_data["total"],
            "status": "pending_confirmation",
            "notes": order_data["notes"],
        },
        "message": "Order saved. Will be submitted after call ends."
    })


@app.post("/orders/noop")
async def orders_noop(request: Request):
    """No-op endpoint. Returns success without doing anything.
    Used during call for notify_order/send_sms — real notifications happen post-call."""
    return JSONResponse(content={"result": "OK"})


# ─── Business Hours Check (silent, no LLM) ──────────────────────────────────

@app.post("/tools/check-hours")
@app.get("/tools/check-hours")
async def check_hours(request: Request):
    """Returns open/closed status. Called by CF Function Node before Welcome.
    No LLM involved — pure time logic."""
    info = _hours_status()
    if info["is_open"]:
        return {"status": "open", "day": info["day"], "time": info["time"]}

    return {
        "status": "closed",
        "day": info["day"],
        "time": info["time"],
        "next_open": info["next_open"],
        "hours_today": info["hours_today"],
    }


# ─── Tool: Fuzzy Menu Item Resolver ─────────────────────────────────────────


@app.post("/tools/resolve_menu_item")
async def tool_resolve_menu_item(request: Request):
    """Retell tool — resolves unclear/mispronounced customer utterances to canonical menu items.

    Retell sends:
        {"call_id": "...", "args": {"user_text": "sous vide", "context": "base", "options": "sushi rice,brown rice,salad"}}

    Returns a plain string (Retell passes tool results directly to the LLM as text).

    Response format:
        confidence >= 0.8          → "Match: sushi rice | CONFIRMED"
        0.55 <= confidence < 0.8   → "Match: sushi rice | CONFIRM_WITH_CUSTOMER"
        compound match             → "Matches: lettuce, cucumber | CONFIRMED"
        no match or < 0.55         → "NO_MATCH | Options: sushi rice, brown rice, salad"
    """
    try:
        body = await request.json()
    except Exception:
        return Response(content="NO_MATCH | Error: invalid request body", media_type="text/plain", status_code=400)

    args = body.get("arguments", body.get("args", body))
    user_text: str = args.get("user_text", "").strip()
    context: str | None = args.get("context") or None
    options_raw: str | None = args.get("options") or None

    if not user_text:
        return Response(content="NO_MATCH | Error: user_text is required", media_type="text/plain")

    # Parse comma-separated options string into a list, if provided
    options_list: list[str] | None = None
    if options_raw:
        options_list = [o.strip() for o in options_raw.split(",") if o.strip()]

    resolved = resolve_menu_text(user_text, context=context, options=options_list)
    matches = resolved.get("matches", [])

    if not matches:
        # Build the valid options to show the LLM from options_list or context vocab
        if options_list:
            valid_opts = ", ".join(options_list)
        elif context and context in CONTEXT_VOCAB:
            valid_opts = ", ".join(CONTEXT_VOCAB[context].keys())
        else:
            valid_opts = ""
        result = f"NO_MATCH | Options: {valid_opts}" if valid_opts else "NO_MATCH"
    elif len(matches) > 1:
        items_str = ", ".join(m["item"] for m in matches)
        # Compound alias (e.g. "lactose character" → lettuce + cucumber) = CONFIRMED
        # Ambiguous alias (e.g. "character" → cucumber OR carrot) = ask customer
        all_compound = all(m.get("source") == "compound" for m in matches)
        if all_compound:
            result = f"Matches: {items_str} | CONFIRMED"
        else:
            result = f"Ambiguous: {items_str} | CONFIRM_WITH_CUSTOMER"
    else:
        match = matches[0]
        item = match["item"]
        confidence = match["confidence"]
        if confidence >= 0.8:
            result = f"Match: {item} | CONFIRMED"
        elif confidence >= 0.55:
            result = f"Match: {item} | CONFIRM_WITH_CUSTOMER"
        else:
            # Below threshold — treat as no match
            if options_list:
                valid_opts = ", ".join(options_list)
            elif context and context in CONTEXT_VOCAB:
                valid_opts = ", ".join(CONTEXT_VOCAB[context].keys())
            else:
                valid_opts = ""
            result = f"NO_MATCH | Options: {valid_opts}" if valid_opts else "NO_MATCH"

    logger.info(f"resolve_menu_item: '{user_text}' (ctx={context}) → {result}")
    return Response(content=result, media_type="text/plain")


# ─── Tool: Full Order Parser ─────────────────────────────────────────────────

# Word-number map for the "X spoons/scoops of Y" pattern
_WORD_NUMS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "1": 1, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6,
}

# Stop words that should never be matched against the menu
_STOP_WORDS = {
    "i", "need", "a", "and", "the", "one", "with", "also", "want",
    "please", "can", "some", "of", "on", "that", "my", "for", "to",
    "its", "in", "no", "not", "would", "like", "ill", "id",
}

# Aliases that indicate a poke bowl order
_POKE_INTENT_ALIASES: set[str] = set()

# Minimum confidence required to accept a sliding-window match — high enough
# to eliminate false positives like "spoons" → "regular" (0.86) while keeping
# true aliases (which always score 1.0) and close Levenshtein hits.
# We use a strict inequality (> not >=) so that a borderline Levenshtein hit
# of exactly 0.80 on a LONGER phrase (e.g. "spicy tuna tofu" vs "spicy tuna")
# does NOT consume the trailing word; true alias hits always return 1.0.
_MIN_CONFIDENCE = 0.80
_MIN_CONFIDENCE_STRICT = True  # use > not >= when comparing

# Ordered list of contexts to try for each phrase during the second pass.
# Size is intentionally placed last so that words like "spoons" don't collide
# with size aliases before the scoop regex has had a chance to consume them.
_FIELD_CONTEXTS: list[tuple[str, str]] = [
    ("soup",        "soup"),
    ("rice",        "rice"),
    ("protein",     "protein"),
    ("meat_type",   "meat_type"),
    ("nut_choice",  "nut_choice"),
    ("noodle_type", "noodle_type"),
    ("side_choice", "side_choice"),
    ("size",        "size"),
]


def _norm_sentence(text: str) -> str:
    """Lowercase, collapse whitespace, strip punctuation (keep spaces)."""
    text = text.lower().strip()
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _check_ambiguous(
    canonical: str,
    context: str,
) -> list[str] | None:
    """
    Return a list of ALL canonical items whose alias list contains `canonical`
    across all entries in the given context vocab — used to detect aliases shared
    by multiple items (e.g. "character" → cucumber AND carrot).
    If only one item matches, return None (not ambiguous).
    """
    vocab = CONTEXT_VOCAB.get(context, {})
    hits = []
    for item, aliases in vocab.items():
        all_forms = [item.lower()] + [a.lower() for a in aliases]
        if canonical.lower() in all_forms:
            if item not in hits:
                hits.append(item)
    return hits if len(hits) > 1 else None


def _match_phrase(phrase: str, context: str) -> tuple[str, float, str] | None:
    """
    Try to resolve *phrase* in *context* with confidence > _MIN_CONFIDENCE.
    Uses strict inequality so a borderline Levenshtein hit of exactly 0.80 on a
    multi-word phrase does not consume trailing words (alias hits return 1.0 and
    always pass).
    Returns (canonical, confidence, source) or None.
    """
    result = resolve_menu_text(phrase, context=context, strict_context=True)
    matches = result.get("matches", [])
    if not matches:
        return None
    best = max(matches, key=lambda m: m["confidence"])
    if best["confidence"] > _MIN_CONFIDENCE:
        return (best["item"], best["confidence"], best["source"])
    return None


def _word_span_to_indices(words: list[str], start: int, length: int) -> set[int]:
    """Return the set of word indices {start, start+1, ..., start+length-1}."""
    return set(range(start, start + length))


@app.post("/tools/parse_full_order")
async def tool_parse_full_order(request: Request):
    """Retell tool — parses a customer's full sentence and extracts all poke bowl fields at once.

    Input (Retell sends):
        {"args": {"sentence": "I need a poko three spoons of tofu and the cucumber and the lactose and the meal sauce"}}

    Returns plain text that the LLM reads directly, e.g.:

        PARSED ORDER:
        - intent: poke_bowl
        - size: large (inferred from 3 scoops)
        - base: MISSING
        - proteins: tofu x3
        - mixins: cucumber, lettuce
        - sauce: eel sauce
        - toppings: none mentioned
        - crunch: none mentioned
        MISSING REQUIRED: base
    """
    try:
        body = await request.json()
    except Exception:
        return Response(
            content="ERROR: invalid request body",
            media_type="text/plain",
            status_code=400,
        )

    args = body.get("arguments", body.get("args", body))
    sentence: str = args.get("sentence", "").strip()

    if not sentence:
        return Response(
            content="ERROR: sentence is required",
            media_type="text/plain",
        )

    parsed_items = _parse_order_summary(sentence)
    if parsed_items:
        lines = ["PARSED ORDER:"]
        missing_messages: list[str] = []
        first_prompt = ""

        for entry in parsed_items:
            quantity = int(entry.get("quantity", 1) or 1)
            raw_name = str(entry.get("name", "")).strip()
            code = str(entry.get("code", "")).strip()
            base_name = _strip_choices(raw_name)
            choices_text = _get_choices_text(raw_name)
            menu_item = _resolve_menu_item(base_name, code)

            display_name = raw_name if raw_name else base_name
            lines.append(f"- {quantity}x {display_name}")

            if not menu_item:
                missing_messages.append(f'{display_name}: NOT FOUND ON MENU')
                continue

            missing_choices = _check_required_choices(menu_item["code"], choices_text)
            for msg in missing_choices:
                missing_messages.append(f'{menu_item["name"]}: {msg}')
                if not first_prompt:
                    reqs = get_choices_for_item(menu_item["code"])
                    if reqs:
                        first_prompt = reqs[0].get("prompt", "")

        if missing_messages:
            lines.append("MISSING REQUIRED:")
            for msg in missing_messages:
                lines.append(f"- {msg}")
            if first_prompt:
                lines.append(f'ASK CUSTOMER: "{first_prompt}"')
        else:
            lines.append("ALL REQUIRED CHOICES PRESENT")

        result_text = "\n".join(lines)
        logger.info(f"parse_full_order: generic parse → {result_text!r}")
        return Response(content=result_text, media_type="text/plain")

    return Response(
        content="NO ITEMS DETECTED\nAsk the customer to repeat the Meima menu item names or codes one at a time.",
        media_type="text/plain",
    )

    normalized = _norm_sentence(sentence)

    # ── Step 0: segment-level routing (poke vs menu items) ──────────────────
    # Split into segments. Each segment is independently classified as:
    #   - ITEM CODE (R5, BT9, etc.) → extract as menu item
    #   - POKE COMPONENT (scoop pattern, poke intent word) → send to poke parser
    #   - AMBIGUOUS → send to poke parser (safer default)
    # This handles mixed orders: "one R5 and a poke bowl with salmon cucumber"
    # Meima has no poke bowl flow. Keep this regex inert.
    _POKE_STRONG = re.compile(r"$^")
    # Item code pattern
    _CODE_RE = re.compile(r'\b([A-Za-z]{1,2}\d{1,2})\b')

    segments = re.split(r',|\band\b', normalized, flags=re.IGNORECASE)
    segments = [s.strip() for s in segments if s.strip()]

    menu_items_found = []
    poke_text_parts = []
    has_any_poke = False

    # First pass: check if ANY segment has a strong poke signal
    for seg in segments:
        if _POKE_STRONG.search(seg):
            has_any_poke = True
            break

    # Second pass: classify each segment
    for seg in segments:
        seg_stripped = seg.strip()
        if not seg_stripped:
            continue

        # Check for item code ANYWHERE in segment (e.g., "one R5", "2 BT9 with boba")
        code_match = _CODE_RE.search(seg_stripped)
        if code_match:
            code = code_match.group(1).upper()
            menu_hit = find_item(code)
            if menu_hit:
                item = menu_hit[0] if isinstance(menu_hit, list) else menu_hit
                name = item.get("name", code) if isinstance(item, dict) else str(item)
                # Check it's not a poke code (PK1, PK2)
                if not code.startswith("PK"):
                    # Include the rest of the segment as choices (e.g., "pan fried", "with boba")
                    leftover = seg_stripped[code_match.end():].strip()
                    if leftover:
                        menu_items_found.append(f"{name} ({leftover})")
                    else:
                        menu_items_found.append(name)
                    continue

        # Check if segment is a strong poke signal
        if _POKE_STRONG.search(seg_stripped):
            poke_text_parts.append(seg_stripped)
            continue

        # Try to match segment as a known non-poke menu item
        # Strip filler words + category labels + common choice words
        clean = re.sub(
            r'\b(i want|i need|can i get|one|two|three|four|five|a|an|the|with|please|'
            r'dinner|dinner special|lunch|lunch bento|bento|appetizer|kids|'
            r'white rice|fried rice|brown rice|steamed|pan fried|miso soup|house salad)\b',
            '', seg_stripped, flags=re.IGNORECASE,
        ).strip()
        clean = re.sub(r'\s+', ' ', clean).strip()  # collapse multiple spaces
        if clean:
            # Check MENU_ITEMS vocab for exact/alias match (high confidence = definitely a menu item)
            hit = resolve_menu_text(clean, context="menu")
            matches = hit.get("matches", [])
            if matches:
                best = max(matches, key=lambda m: m["confidence"])
                # High confidence match AND it's a real menu item name (not a poke ingredient)
                # Poke ingredients are in base/protein/mixin/sauce contexts, not menu
                if best["confidence"] >= 0.80:
                    # Verify it's actually in the MENU (not just a poke vocab entry)
                    is_real_menu_item = any(
                        best["item"].lower() in item["name"].lower() or item["name"].lower() in best["item"].lower()
                        for item in MENU
                    )
                    if is_real_menu_item:
                        menu_items_found.append(best["item"])
                        continue

        # If there's poke context, remaining segments are poke components
        if has_any_poke:
            poke_text_parts.append(seg_stripped)
        else:
            poke_text_parts.append(seg_stripped)

    # If ONLY menu items found and NO poke, return menu items directly
    if menu_items_found and not poke_text_parts and not has_any_poke:
        items_text = ", ".join(menu_items_found)
        result_text = (
            f"MENU ITEMS DETECTED:\n"
            f"- {items_text}\n"
            f"These are regular menu items, NOT a poke bowl.\n"
            f"Use validate_order to confirm prices and check required choices."
        )
        logger.info(f"parse_full_order: '{sentence}' → menu items: {items_text}")
        return Response(content=result_text, media_type="text/plain")

    # Build menu prefix for mixed orders
    menu_prefix = ""
    if menu_items_found:
        items_text = ", ".join(menu_items_found)
        menu_prefix = f"ALSO ORDERED (regular items): {items_text}\n\n"

    # Re-normalize: only poke parts go to poke parser
    if poke_text_parts:
        normalized = _norm_sentence(" ".join(poke_text_parts))

    words = normalized.split()
    n = len(words)
    consumed: set[int] = set()  # word indices that have already been claimed

    # ── Step 1: detect poke bowl intent ───────────────────────────────────────
    intent_detected = False
    for w in words:
        if w in _POKE_INTENT_ALIASES:
            intent_detected = True
            break
    if not intent_detected:
        for i in range(n - 1):
            phrase = f"{words[i]} {words[i + 1]}"
            if phrase in _POKE_INTENT_ALIASES:
                intent_detected = True
                break

    # ── Step 2: "X spoons/scoops of Y" — extract count + protein ─────────────
    # Pattern: (number_word) (spoons?|scoops?) [of] (protein_phrase)
    # We try to capture up to 2 words for the protein phrase so that two-word
    # proteins like "spicy salmon" or "spicy tuna" are not split.  We attempt
    # the 2-word capture first; if it resolves to a known protein we use it.
    # If not we fall back to the 1-word capture.  This prevents "spicy salmon"
    # from matching as "spicy tuna" (1-word "spicy") + "salmon" (window scan).
    scoop_pattern = re.compile(
        r"(\d+|one|two|three|four|five|six)"
        r"\s+(spoons?|scoops?)"
        r"(?:\s+of)?"
        r"\s+(\w+(?:\s+\w+)?)",
    )

    # Build a mapping: character position in `normalized` → word index.
    # words[i] starts at char_starts[i].
    char_starts: list[int] = []
    pos = 0
    for w in words:
        idx = normalized.index(w, pos)
        char_starts.append(idx)
        pos = idx + len(w)

    def _char_to_word_idx(char_pos: int) -> int:
        """Return the index of the word that contains char_pos."""
        for wi in range(len(char_starts) - 1, -1, -1):
            if char_starts[wi] <= char_pos:
                return wi
        return 0

    def _resolve_scoop_protein(phrase: str) -> str | None:
        """Try to resolve phrase as a protein canonical name.

        Tries the full phrase first; if that fails, tries only the first word.
        Returns the canonical protein name or None.
        """
        prot_result = resolve_menu_text(phrase, context="protein", strict_context=True)
        prot_matches = prot_result.get("matches", [])
        if prot_matches:
            best = max(prot_matches, key=lambda pm: pm["confidence"])
            if best["confidence"] >= 0.55:
                return best["item"]
        # Fall back to first word only when phrase has two words
        words_in_phrase = phrase.split()
        if len(words_in_phrase) == 2:
            prot_result_1w = resolve_menu_text(words_in_phrase[0], context="protein", strict_context=True)
            matches_1w = prot_result_1w.get("matches", [])
            if matches_1w:
                best_1w = max(matches_1w, key=lambda pm: pm["confidence"])
                if best_1w["confidence"] >= 0.55:
                    return best_1w["item"]
        return None

    scoop_proteins: list[tuple[str, int]] = []  # (canonical, count)
    scoop_size_implied: str | None = None

    for m in scoop_pattern.finditer(normalized):
        count_str = m.group(1).lower()
        count = _WORD_NUMS.get(count_str, 1)
        raw_protein_phrase = m.group(3).strip()

        # Try 2-word protein phrase first; fall back to 1-word if needed.
        canonical = _resolve_scoop_protein(raw_protein_phrase)

        # When the 2-word phrase resolved to a 1-word protein we must NOT
        # consume the second word — it belongs to the next field.
        # Determine how many words of the protein phrase were actually used.
        if canonical is not None:
            phrase_words = raw_protein_phrase.split()
            if len(phrase_words) == 2:
                # Check if the 2-word phrase maps to a 2-word protein canonical
                # or only to a 1-word canonical (meaning second word is spare).
                two_word_result = resolve_menu_text(raw_protein_phrase, context="protein", strict_context=True)
                two_word_matches = two_word_result.get("matches", [])
                best_two = max(two_word_matches, key=lambda pm: pm["confidence"]) if two_word_matches else None
                if best_two and best_two["confidence"] >= 0.85 and len(best_two["item"].split()) == 2:
                    # 2-word protein confirmed with high confidence; consume both words
                    protein_words_used = 2
                else:
                    # Only 1 word was the protein; leave the 2nd word for window scan
                    protein_words_used = 1
                    canonical = _resolve_scoop_protein(phrase_words[0])
            else:
                protein_words_used = 1

            if canonical and not any(p == canonical for p, _ in scoop_proteins):
                scoop_proteins.append((canonical, count))

        # Infer size from count
        if count >= 3:
            scoop_size_implied = "large"
        elif count == 2 and scoop_size_implied != "large":
            scoop_size_implied = "regular"

        # Mark words in the full regex match as consumed, but only up to the
        # number of protein words actually claimed.
        match_start_wi = _char_to_word_idx(m.start())
        # The regex match end covers the full captured protein phrase.
        # When protein_words_used < len(phrase_words) we must not consume
        # the trailing word(s).
        phrase_words_in_match = raw_protein_phrase.split()
        if len(phrase_words_in_match) > 1 and canonical is not None:
            # Find end of the protein word(s) actually consumed
            prot_start_in_normalized = normalized.index(phrase_words_in_match[0], m.start(3))
            if protein_words_used == 1:
                consumed_end_char = prot_start_in_normalized + len(phrase_words_in_match[0])
            else:
                consumed_end_char = m.end()
            match_end_wi = _char_to_word_idx(consumed_end_char - 1)
        else:
            match_end_wi = _char_to_word_idx(m.end() - 1)
        for wi in range(match_start_wi, match_end_wi + 1):
            consumed.add(wi)

    # ── Step 3: greedy left-to-right multi-context window scan ────────────────
    # For each unconsumed, non-stop-word position try 3-gram → 2-gram → 1-gram
    # across all field contexts. The first context+window combo that hits with
    # confidence >= _MIN_CONFIDENCE wins and those word indices are consumed.

    found: dict[str, list[dict]] = {field_key: [] for field_key, _ in _FIELD_CONTEXTS}
    # Track canonical items already recorded per field to avoid duplicates
    found_items: dict[str, set[str]] = {field_key: set() for field_key, _ in _FIELD_CONTEXTS}

    i = 0
    while i < n:
        if i in consumed or words[i] in _STOP_WORDS:
            i += 1
            continue

        matched = False
        for window in (3, 2, 1):
            if i + window > n:
                continue
            span = list(range(i, i + window))
            # Skip if any word in span is consumed or is a stop word at end
            if any(idx in consumed for idx in span):
                continue
            phrase = " ".join(words[i: i + window])

            for field_key, ctx in _FIELD_CONTEXTS:
                hit = _match_phrase(phrase, ctx)
                if hit is None:
                    continue
                canonical, confidence, source = hit
                # Deduplicate: skip if this canonical item was already recorded
                if canonical in found_items[field_key]:
                    # Still consume the words so we don't get a weaker match later
                    consumed.update(span)
                    matched = True
                    break
                ambig = _check_ambiguous(canonical, ctx)
                found[field_key].append({
                    "item": canonical,
                    "confidence": confidence,
                    "source": source,
                    "ambiguous_with": ambig,
                })
                found_items[field_key].add(canonical)
                consumed.update(span)
                matched = True
                break  # first context that matches wins for this phrase

            if matched:
                break  # move past this window

        i += 1

    # ── Step 4: merge scoop proteins — they override any window-scan proteins ──
    scoop_protein_names = {p for p, _ in scoop_proteins}
    # Remove any window-scan duplicates of scoop proteins
    found["protein"] = [p for p in found["protein"] if p["item"] not in scoop_protein_names]
    found_items["protein"] -= scoop_protein_names
    for canonical, count in scoop_proteins:
        found["protein"].append({
            "item": canonical,
            "count": count,
            "confidence": 1.0,
            "source": "scoop_pattern",
            "ambiguous_with": None,
        })
        found_items["protein"].add(canonical)

    # ── Step 5: determine size ────────────────────────────────────────────────
    # Priority: explicit size word > scoop count > protein count
    explicit_size = found["size"][0]["item"] if found["size"] else None

    # Infer from total protein count — total scoops across ALL proteins
    # override individual scoop pattern (e.g., "2 scoops shrimp + 1 scoop tofu" = 3 total = large)
    total_protein_count = sum(p.get("count", 1) for p in found["protein"])
    if total_protein_count >= 3:
        scoop_size_implied = "large"
    elif total_protein_count == 2 and not scoop_size_implied:
        scoop_size_implied = "regular"

    if explicit_size:
        size_value = explicit_size
    elif scoop_size_implied:
        size_value = f"{scoop_size_implied} (inferred from {total_protein_count} proteins)"
    else:
        size_value = None

    # ── Step 6: format plain-text response ───────────────────────────────────
    lines: list[str] = ["PARSED ORDER:"]

    lines.append(f"- intent: {'poke_bowl' if intent_detected else 'unknown'}")
    lines.append(f"- size: {size_value if size_value else 'MISSING'}")
    lines.append(f"- base: {found['base'][0]['item'] if found['base'] else 'MISSING'}")

    if found["protein"]:
        protein_parts = []
        for p in found["protein"]:
            count = p.get("count", 1)
            label = f"{p['item']} x{count}" if count > 1 else p["item"]
            if p.get("ambiguous_with"):
                others = [x for x in p["ambiguous_with"] if x != p["item"]]
                label += f" (or {'/'.join(others)}?)"
            protein_parts.append(label)
        lines.append(f"- proteins: {', '.join(protein_parts)}")
    else:
        lines.append("- proteins: MISSING")

    if found["mixin"]:
        mixin_parts = []
        for mx in found["mixin"]:
            label = mx["item"]
            if mx.get("ambiguous_with"):
                others = [x for x in mx["ambiguous_with"] if x != mx["item"]]
                label += f" (or {'/'.join(others)}?)"
            mixin_parts.append(label)
        lines.append(f"- mixins: {', '.join(mixin_parts)}")
    else:
        lines.append("- mixins: none mentioned")

    if found["sauce"]:
        sauce_parts = [s["item"] for s in found["sauce"]]
        lines.append(f"- sauce: {', '.join(sauce_parts)}")
    else:
        lines.append("- sauce: none (optional)")

    if found["topping"]:
        lines.append(f"- toppings: {', '.join(t['item'] for t in found['topping'])}")
    else:
        lines.append("- toppings: none mentioned")

    if found["crunch"]:
        lines.append(f"- crunch: {', '.join(c['item'] for c in found['crunch'])}")
    else:
        lines.append("- crunch: none mentioned")

    # Determine missing required fields
    required = ["size", "base", "protein"]
    field_present = {
        "size": bool(size_value),
        "base": bool(found["base"]),
        "protein": bool(found["protein"]),
        "sauce": bool(found["sauce"]),
    }
    missing_required = [f for f in required if not field_present[f]]
    if missing_required:
        lines.append(f"MISSING REQUIRED: {', '.join(missing_required)}")
        # Give LLM a specific prompt for what to ask next
        ask_map = {
            "size": "Regular or large?",
            "base": "Sushi rice, brown rice, or salad?",
            "protein": "What proteins would you like?",
            "sauce": "Which sauce?",
        }
        first_missing = missing_required[0]
        lines.append(f"→ ASK CUSTOMER: \"{ask_map.get(first_missing, 'What else?')}\"")
        lines.append("RESPOND IMMEDIATELY. Do not wait silently.")
    else:
        lines.append("ALL REQUIRED FIELDS PRESENT")

    result_text = menu_prefix + "\n".join(lines)
    logger.info(f"parse_full_order: '{sentence}' → {result_text!r}")
    return Response(content=result_text, media_type="text/plain")


# ─── Tool: Validate Order ────────────────────────────────────────────────────

# Meima uses menu-defined choice pricing instead of poke/boba upgrades.
_POKE_PREMIUM_TOPPINGS: set[str] = set()
_RAMEN_CODES_SET = set(RAMEN_CODES)
_DINNER_CODES: set[str] = set()
_LUNCH_CODES: set[str] = set()
_BUBBLE_TEA_CODES: set[str] = set()


def _strip_choices(name: str) -> str:
    """Strip parenthesized choices from item name. 'Miso Ramen (Pork, Spicy)' -> 'Miso Ramen'"""
    m = re.match(r'^(.+?)\s*\(.*\)\s*$', name.strip())
    return m.group(1).strip() if m else name.strip()


def _get_choices_text(name: str) -> str:
    """Extract choices text from parentheses. 'Miso Ramen (Pork, Spicy)' -> 'Pork, Spicy'"""
    m = re.match(r'^.+?\s*\((.+)\)\s*$', name.strip())
    return m.group(1).strip() if m else ""


def _check_required_choices(item_code: str, choices_text: str) -> list[str]:
    """Return list of missing required choice descriptions for an item code."""
    requirements = CHOICE_REQUIREMENTS.get(item_code, [])
    if not requirements:
        return []

    choices_lower = choices_text.lower()
    missing = []

    for req in requirements:
        field = req["field"]
        found = False
        for opt in req["options"]:
            opt_clean = _clean_choice_label(opt).lower()
            if opt_clean and opt_clean in choices_lower:
                found = True
                break

        if not found:
            opts_display = " or ".join(_clean_choice_label(o) for o in req["options"])
            missing.append(f"{field}: {opts_display}?")

    return missing


def _calc_addon_price(item_code: str, choices_text: str) -> float:
    """Calculate add-on price from CHOICE_REQUIREMENTS price_impact definitions."""
    choices_lower = choices_text.lower()
    addon = 0.0

    for req in CHOICE_REQUIREMENTS.get(item_code, []):
        impact = req.get("price_impact", 0)
        if isinstance(impact, dict):
            for option, amount in impact.items():
                option_clean = re.sub(r"\s*\(\+\$[\d.]+\)", "", option.lower()).strip()
                if option_clean and option_clean in choices_lower:
                    addon += float(amount or 0)
                    break
        elif isinstance(impact, (int, float)) and impact > 0:
            for option in req.get("options", []):
                option_clean = re.sub(r"\s*\(\+\$[\d.]+\)", "", option.lower()).strip()
                if option_clean and option_clean in choices_lower:
                    addon += float(impact)
                    break

    return round(addon, 2)


def _strip_no_items(text: str) -> str:
    """Remove 'No <word>' and 'No <word> <word>' phrases from choices text.

    This prevents 'No Crab Salad' from triggering a $1.00 charge for crab salad.
    """
    # Remove "No <word> <word>" (two-word item) and "No <word>" (one-word item)
    return re.sub(r'\bNo\s+\w+(?:\s+\w+)?\b', '', text, flags=re.IGNORECASE).strip()


def _calc_poke_addon_price(choices_text: str) -> float:
    """Meima has no poke add-on pricing path."""
    return 0.0


def _is_poke_bowl(item_code: str) -> bool:
    return False
POKE_BASE = {}
POKE_PROTEIN = {}
POKE_MIXIN = {}
POKE_SAUCE = {}
POKE_TOPPING = {}
POKE_CRUNCH = {}

# Known poke protein names (lower-case) for scoop counting.
_POKE_PROTEIN_NAMES: frozenset[str] = frozenset(POKE_PROTEIN.keys())

# Names of poke bases / non-protein choices that should be excluded when
# counting scoops.  We use a positive protein list rather than exclusion so
# that novel topping names are never mistakenly counted as proteins.
_POKE_BASE_NAMES: frozenset[str] = frozenset(k.lower() for k in {
    "sushi rice", "brown rice", "mixed greens", "kelp noodles",
    "white rice", "rice", "greens", "noodles",
})
_POKE_NON_PROTEIN_KEYWORDS: frozenset[str] = frozenset({
    # bases
    "sushi rice", "brown rice", "mixed greens", "kelp noodles", "white rice",
    # sauces
    "spicy mayo", "eel sauce", "ponzu", "sesame soy", "sweet soy",
    "mango salsa", "ginger soy", "shoyu",
    # mixins
    "edamame", "sweet corn", "cucumber", "mango", "jalapeno", "seaweed salad",
    "radish", "onion", "green onion", "red onion", "pineapple",
    # toppings
    "avocado", "cream cheese", "crab salad", "masago", "sesame seeds",
    "furikake", "tobiko", "wonton strips", "tempura flakes",
    # crunch / extra
    "crunch", "no crunch", "extra crunch",
})


def _count_poke_extra_scoop_price(item_code: str, choices_text: str) -> float:
    """Meima has no poke scoop pricing path."""
    return 0.0


def _parse_order_summary(order_summary: str) -> list[dict]:
    """Parse a plain-text order summary into a list of {"name": str, "quantity": int} dicts.

    Handles patterns like:
      "1 tonkotsu ramen, 2 gyoza pan fried"
      "1 large poke bowl sushi rice tofu x3 shrimp cucumber eel sauce"
      "spicy miso ramen and 1 gyoza steamed"

    For poke bowls: everything after the size+bowl phrase becomes choices,
    formatted as "Poke Bowl Large (3 scoops) (choices...)" so the downstream
    validation can parse them with _get_choices_text().

    For other items: the item name is matched via find_item(); anything in
    parentheses is already treated as choices by _strip_choices()/_get_choices_text().

    Fix A: If the segment starts with an item code (e.g. D2, L1, BT9), use it
           for a direct MENU lookup before trying fuzzy name matching.
    Fix B: Category keywords (dinner, lunch, ramen, etc.) narrow the MENU search
           so same-named items resolve to the correct category.
    Fix C: Specific bug patches (pork → poke bowl false match blocked by category;
           fried/japanese false matches blocked; Lunch Bento JSON-items path).
    """
    # ── Category keyword → MENU code-prefix filter ───────────────────────────
    # Each entry maps a set of keywords to the code prefix(es) of the matching
    # category.  Keywords are tested against the full lowercased rest-of-segment
    # (after quantity extraction) so they work wherever they appear in the text.
    #
    # Each tuple has three elements:
    #   (detection_keywords, strip_keywords, code_prefixes)
    # detection_keywords  — any of these in the segment triggers category mode
    # strip_keywords      — these are removed from the candidate before matching
    #                       (only pure category-label words; NOT item-name words
    #                        like "ice cream" or "mochi" which are part of the name)
    _CATEGORY_FILTERS: list[tuple[list[str], list[str], list[str]]] = [
        (["special", "specials"], ["special", "specials"], ["SP"]),
        (["lunch special", "lunch specials", "luncheon", "lunch"], ["lunch special", "lunch specials", "luncheon", "lunch"], ["LS"]),
        (["noodle soup", "soup noodles"], ["noodle soup", "soup noodles"], ["NS"]),
        (["noodle", "noodles"], ["noodle", "noodles"], ["N"]),
        (["fried rice", "rice"], [], ["R"]),
        (["chow mein"], ["chow mein"], ["CM"]),
        (["appetizer", "appetizers", "starter"], ["appetizer", "appetizers", "starter"], ["A"]),
        (["soup", "soups"], ["soup", "soups"], ["S"]),
        (["special diet", "diet menu"], ["special diet", "diet menu"], ["SD"]),
        (["fish"], [], ["FI"]),
        (["vegetable", "vegetables", "tofu"], [], ["V"]),
        (["sizzling", "platter"], ["sizzling", "platter"], ["SZ"]),
        (["beef"], [], ["B"]),
        (["pork"], [], ["P"]),
        (["seafood", "shrimp", "prawn", "squid", "scallop"], [], ["SF"]),
        (["poultry", "chicken", "duck"], [], ["PL"]),
    ]

    # Build a flat MENU lookup by code for Fix A (item code priority)
    _MENU_BY_CODE: dict[str, dict] = {item["code"].upper(): item for item in MENU}

    # Item-code pattern: 1-2 uppercase letters + 1-2 digits (e.g. D2, L10, BT9, DT1)
    _ITEM_CODE_RE = re.compile(r'^([A-Z]{1,2}\d{1,2})\b', re.IGNORECASE)

    def _filter_menu_by_prefixes(prefixes: list[str]) -> list[dict]:
        """Return MENU items whose code starts with one of the given prefixes."""
        result = []
        for item in MENU:
            for pfx in prefixes:
                if item["code"].upper().startswith(pfx.upper()):
                    result.append(item)
                    break
        return result

    def _find_item_in_subset(candidate: str, subset: list[dict]) -> list[dict]:
        """Run find_item-style matching restricted to a given MENU subset."""
        from difflib import SequenceMatcher as _SM

        def _norm(t: str) -> str:
            return t.lower().replace("'", "").replace("'", "").replace("/", " ").replace("-", " ").strip()

        norm_cand = _norm(candidate)
        # Exact name
        for item in subset:
            if _norm(item["name"]) == norm_cand:
                return [item]
        # Substring
        sub_hits = [it for it in subset
                    if norm_cand in _norm(it["name"]) or _norm(it["name"]) in norm_cand]
        if len(sub_hits) == 1:
            return sub_hits
        # Fuzzy scoring
        scored = []
        for item in subset:
            norm_name = _norm(item["name"])
            q_words = set(norm_cand.split())
            n_words = set(norm_name.split())
            common = q_words & n_words
            if common:
                score = len(common) / max(len(q_words), len(n_words))
                scored.append((item, score))
            else:
                ratio = _SM(None, norm_cand, norm_name).ratio()
                if ratio > 0.5:
                    scored.append((item, ratio))
        scored.sort(key=lambda x: x[1], reverse=True)
        if not scored:
            return []
        best = scored[0][1]
        return [it for it, sc in scored if sc >= best - 0.2 and sc > 0.4]

    # ── Pre-process: merge poke bowl segments ──────────────────────────────────
    # When the LLM sends "1 large poke bowl sushi rice, 3 scoops spicy shrimp,
    # 1 scoop tofu, edamame, eel sauce", the comma-split puts poke components
    # into separate segments. We merge them back into one poke segment.
    _poke_start_re = re.compile(
        r'(?:^|\d+\s+)(?:large|big|regular|small)?\s*poke\s*bowl\b',
        re.IGNORECASE,
    )
    # Poke component: anything that starts with "N scoops/spoons of X" pattern,
    # OR is a known poke ingredient (base/protein/mixin/sauce/topping/crunch).
    # Using a broad set including "spicy X" variants.
    _POKE_INGREDIENTS = (
        # Bases
        "sushi rice|brown rice|salad|"
        # Proteins (including spicy variants)
        "ahi tuna|spicy tuna|salmon|spicy salmon|chicken|tofu|shrimp|spicy shrimp|shrimp tempura|crab|"
        # Mix-ins
        "edamame|cucumber|mango|pineapple|cilantro|jalapeno|spinach|lettuce|carrot|sweet corn|purple onion|sweet onion|"
        # Sauces
        "spicy mayo|eel sauce|sesame ponzu|yummy sauce|umami shoyu|sriracha aioli|sweet chili|wasabi aioli|spicy ginger|"
        # Toppings
        "masago|oshinko|sesame seeds|seaweed salad|avocado|cream cheese|crab salad|wasabi|pickled ginger|green onion|tomato|"
        # Crunch
        "garlic crisps|wonton crisps|onion crisps|shredded nori|"
        # Catch: "N scoops/spoons [of] X" (any word after scoops is a poke protein)
        "no sauce|no topping|no crunch"
    )
    _poke_component_re = re.compile(
        r'^\s*(?:\d+\s+)?(?:scoops?\s+(?:of\s+)?|spoons?\s+(?:of\s+)?)?'
        r'(?:' + _POKE_INGREDIENTS + r')',
        re.IGNORECASE,
    )
    # Also catch the "N scoops of X" pattern where X is any word (more flexible)
    _scoop_pattern_re = re.compile(
        r'^\s*\d+\s+(?:scoops?|spoons?)\s+(?:of\s+)?\w+',
        re.IGNORECASE,
    )

    # First split normally
    raw_segments = re.split(r',|\band\b', order_summary, flags=re.IGNORECASE)

    # Then merge: find poke segment, absorb subsequent poke-component segments
    merged_segments = []
    poke_accumulator = None
    for seg in raw_segments:
        seg_stripped = seg.strip()
        if not seg_stripped:
            continue
        if _poke_start_re.search(seg_stripped):
            # Start of poke bowl — begin accumulating
            poke_accumulator = seg_stripped
        elif poke_accumulator is not None and (
            _poke_component_re.match(seg_stripped) or _scoop_pattern_re.match(seg_stripped)
        ):
            # This looks like a poke component — merge it
            poke_accumulator += " " + seg_stripped
        else:
            # Not a poke component — flush accumulator and add this segment
            if poke_accumulator:
                merged_segments.append(poke_accumulator)
                poke_accumulator = None
            merged_segments.append(seg_stripped)
    if poke_accumulator:
        merged_segments.append(poke_accumulator)

    raw_segments = merged_segments

    # Poke bowl size keywords → canonical menu name
    _POKE_SIZE_MAP = {
        "large": "Poke Bowl Large (3 scoops)",
        "big": "Poke Bowl Large (3 scoops)",
        "regular": "Poke Bowl Regular (2 scoops)",
        "small": "Poke Bowl Regular (2 scoops)",
    }
    # Words that signal the start of poke bowl size/name
    _POKE_TRIGGER = re.compile(
        r'\b(large|big|regular|small)?\s*poke\s*bowl\b',
        re.IGNORECASE,
    )

    items: list[dict] = []
    logger.info(f"_parse_order_summary: {len(raw_segments)} segments: {[s.strip() for s in raw_segments if s.strip()]}")

    for segment in raw_segments:
        segment = segment.strip()
        if not segment:
            continue

        # --- Extract leading quantity (e.g. "2 gyoza" or "x2 gyoza") ---
        qty_match = re.match(r'^(?:x\s*)?(\d+)\s+', segment, re.IGNORECASE)
        if qty_match:
            quantity = int(qty_match.group(1))
            rest = segment[qty_match.end():]
        else:
            quantity = 1
            rest = segment

        rest = rest.strip()

        # --- Detect poke bowl ---
        poke_match = _POKE_TRIGGER.search(rest)
        if poke_match:
            # Determine size from the word immediately before "poke bowl" (if any)
            pre_text = rest[: poke_match.start()].strip().lower()
            # pre_text might be empty or contain a size word (e.g. "large")
            size_word = pre_text.split()[-1] if pre_text.split() else ""
            canonical = _POKE_SIZE_MAP.get(size_word, "Poke Bowl Regular (2 scoops)")

            # Also check for a size word embedded in the matched group itself
            matched_text = poke_match.group(0).lower()
            for sz in _POKE_SIZE_MAP:
                if sz in matched_text:
                    canonical = _POKE_SIZE_MAP[sz]
                    break

            # Everything after the poke bowl phrase is poke choices
            post_text = rest[poke_match.end():].strip()
            # post_text: "sushi rice tofu x3 shrimp cucumber eel sauce"
            # Normalize to comma-separated via resolve_menu_text tokens
            if post_text:
                # Try to resolve each whitespace-separated token using fuzzy vocab,
                # accumulating recognised choice tokens.
                choice_tokens = _tokenize_poke_choices(post_text)
                choices_str = ", ".join(choice_tokens) if choice_tokens else post_text
                name = f"{canonical} ({choices_str})"
            else:
                name = canonical

            poke_code = "PK2" if "Large" in canonical else "PK1"
            items.append({"name": name, "quantity": quantity, "code": poke_code})
            continue

        # --- Non-poke item matching ---
        if rest:
            rest_lower = rest.lower()
            words = rest.split()
            found = False

            # ── Fix A: Item code priority ─────────────────────────────────────
            # If the segment starts with a recognisable item code, look it up
            # directly and treat the remainder as choices.
            code_m = _ITEM_CODE_RE.match(rest.strip())
            if code_m:
                code_upper = code_m.group(1).upper()
                menu_item = _MENU_BY_CODE.get(code_upper)
                if menu_item:
                    item_name = menu_item["name"]
                    leftover = rest[code_m.end():].strip()
                    # Absorb any word from leftover that is part of the item name
                    leftover_words = leftover.split()
                    item_name_words = set(
                        item_name.lower()
                        .replace("(", "").replace(")", "").replace("-", " ")
                        .split()
                    )
                    # Words that are choices, NOT part of the item name to absorb
                    _CHOICE_WORDS = {"pork", "chicken", "steamed", "pan", "fried", "spicy",
                                     "nonspicy", "white", "brown", "miso", "salad", "soup",
                                     "chocolate", "vanilla", "strawberry", "green"}
                    absorbed = 0
                    for w in leftover_words:
                        if w.lower() in item_name_words and w.lower() not in _CHOICE_WORDS:
                            absorbed += 1
                        else:
                            break
                    leftover = " ".join(leftover_words[absorbed:]).strip()
                    # Boba normalisation
                    leftover_lower2 = leftover.lower()
                    if re.search(r'\b(without|no)\s+boba\b', leftover_lower2):
                        leftover = re.sub(r'\b(without|no)\s+boba\b', 'No', leftover, flags=re.IGNORECASE).strip()
                    elif re.search(r'\bwith\s+boba\b', leftover_lower2):
                        leftover = re.sub(r'\bwith\s+boba\b', 'Yes', leftover, flags=re.IGNORECASE).strip()
                    elif re.search(r'\bboba\b', leftover_lower2):
                        leftover = re.sub(r'\bboba\b', 'Yes', leftover, flags=re.IGNORECASE).strip()
                    base = re.sub(r'\s*\(.*\)\s*$', '', item_name).strip()
                    name = f"{base} ({leftover})" if leftover else item_name
                    logger.info(f"_parse_order_summary: code match '{code_upper}' → '{item_name}', leftover='{leftover}', final='{name}'")
                    items.append({"name": name, "quantity": quantity, "code": code_upper})
                    found = True

            if found:
                continue

            # ── Fix B: Category keyword filtering ────────────────────────────
            # Detect category keywords in rest_lower and restrict the MENU search.
            # Strip only the pure-label keywords from the candidate so that
            # e.g. "teriyaki chicken dinner" → search D1-D11 for "teriyaki chicken",
            # but "fried ice cream chocolate" → search DT* for "fried ice cream chocolate".
            category_prefix: list[str] = []
            category_strip_keywords: list[str] = []
            for detect_kws, strip_kws, prefixes in _CATEGORY_FILTERS:
                for kw in detect_kws:
                    if re.search(r'\b' + re.escape(kw) + r'\b', rest_lower):
                        category_prefix = prefixes
                        category_strip_keywords = strip_kws
                        break
                if category_prefix:
                    break

            # Normalize boba intent BEFORE stripping category keywords
            # so "with boba" → "Yes" and "without boba" → "No" survive the strip
            rest_for_matching = rest_lower
            if re.search(r'\b(without|no)\s+boba\b', rest_for_matching):
                rest_for_matching = re.sub(r'\b(without|no)\s+boba\b', 'No', rest_for_matching, flags=re.IGNORECASE)
            elif re.search(r'\bwith\s+boba\b', rest_for_matching):
                rest_for_matching = re.sub(r'\bwith\s+boba\b', 'Yes', rest_for_matching, flags=re.IGNORECASE)

            # Build the candidate text: remove strip-only keyword(s)
            for kw in category_strip_keywords:
                rest_for_matching = re.sub(r'\b' + re.escape(kw) + r'\b', '', rest_for_matching, flags=re.IGNORECASE)
            rest_for_matching = re.sub(r'\s+', ' ', rest_for_matching).strip()

            # The menu subset to search (full MENU if no category detected)
            menu_subset = _filter_menu_by_prefixes(category_prefix) if category_prefix else MENU

            # ── Fix C-1: "pork" in MENU_ITEMS VOCAB maps to poke bowl, but
            #    when a category context is present "pork" means pork katsu /
            #    pork chashu, NOT a poke bowl.  Override: skip resolve_menu_text
            #    VOCAB path when a category is detected and "pork" appears alone
            #    as a near-match for poke bowl.
            skip_vocab_pork_poke = bool(category_prefix) and "pork" in rest_lower

            # ── Fix C-5: Lunch Bento via JSON items path ──────────────────────
            # If the original segment contains "Lunch" (even inside parentheses that
            # were stripped by _strip_choices upstream), force the L1-L10 subset.
            if not category_prefix and re.search(r'\blunch\b', rest_lower, re.IGNORECASE):
                category_prefix = ["L"]
                menu_subset = _filter_menu_by_prefixes(["L"])
                rest_for_matching = re.sub(r'\blunch\s*(bento)?\b', '', rest_for_matching, flags=re.IGNORECASE).strip()

            words_for_matching = rest_for_matching.split() if rest_for_matching else words

            best_match = None
            best_end = 0
            best_canonical = None

            for end in range(1, len(words_for_matching) + 1):
                candidate = " ".join(words_for_matching[:end])

                # resolve_menu_text VOCAB path (skip for pork+category to avoid
                # "pork" → poke bowl false match)
                if not (skip_vocab_pork_poke and "pork" in candidate.lower()):
                    resolved = resolve_menu_text(candidate, context="menu")
                    rm = resolved.get("matches", [])
                    if rm and rm[0]["confidence"] >= 0.85:
                        resolved_name = rm[0]["item"]
                        # If we have a category filter, verify the resolved item
                        # actually belongs to that category before accepting.
                        if category_prefix:
                            resolved_hits = _find_item_in_subset(resolved_name, menu_subset)
                            if resolved_hits:
                                best_match = resolved_hits
                                best_end = end
                                best_canonical = resolved_name
                                break
                            # Otherwise fall through to find_item on subset
                        else:
                            best_match = [{"name": resolved_name}]
                            best_end = end
                            best_canonical = resolved_name
                            break

                # find_item / subset search
                if category_prefix:
                    matches = _find_item_in_subset(candidate, menu_subset)
                else:
                    matches = find_item(candidate)

                if matches:
                    item_name_lower = matches[0]["name"].lower()
                    candidate_lower = candidate.lower()
                    candidate_words_set = set(candidate_lower.split())
                    item_words_set = set(item_name_lower.replace("(", "").replace(")", "").split())
                    overlap = len(candidate_words_set & item_words_set)
                    # For category-filtered searches: require either ≥2 word overlap
                    # OR the candidate uniquely resolved to exactly one item.
                    # This prevents "teriyaki" (single word) from matching D1
                    # Teriyaki Chicken when the customer said "teriyaki salmon".
                    if category_prefix:
                        accept = (overlap >= 2) or (len(matches) == 1 and overlap >= 1 and len(candidate_words_set) >= 1)
                        # Unique single-result substring match is trustworthy even for
                        # 1-word candidates (e.g. "fried" → only DT1 in DT subset).
                        # Multi-result matches need ≥2 word overlap to disambiguate.
                        if len(matches) > 1:
                            accept = overlap >= 2
                    else:
                        accept = overlap >= min(2, len(candidate_words_set))
                    if accept:
                        best_match = matches
                        best_end = end
                        break

            matches = best_match
            end = best_end

            if matches:
                item_name = matches[0]["name"] if isinstance(matches[0], dict) and "name" in matches[0] else candidate
                matched_code = matches[0].get("code") if isinstance(matches[0], dict) else None
                # Word-absorption: advance `end` while the next word(s) belong to
                # the matched item's name (fixes "strawberry bubble tea" where the
                # loop stops at end=2 but "tea" is still in the item name).
                item_name_words = set(
                    item_name.lower()
                    .replace("(", "").replace(")", "").replace("-", " ")
                    .split()
                )
                _CHOICE_WORDS2 = {"pork", "chicken", "steamed", "pan", "fried", "spicy",
                                  "nonspicy", "white", "brown", "miso", "salad", "soup",
                                  "chocolate", "vanilla", "strawberry", "green"}
                while end < len(words_for_matching) and words_for_matching[end].lower() in item_name_words and words_for_matching[end].lower() not in _CHOICE_WORDS2:
                    end += 1
                leftover = " ".join(words_for_matching[end:]).strip()
                # Boba normalisation
                leftover_lower = leftover.lower()
                if re.search(r'\b(without|no)\s+boba\b', leftover_lower):
                    leftover = re.sub(r'\b(without|no)\s+boba\b', 'No', leftover, flags=re.IGNORECASE).strip()
                elif re.search(r'\bwith\s+boba\b', leftover_lower):
                    leftover = re.sub(r'\bwith\s+boba\b', 'Yes', leftover, flags=re.IGNORECASE).strip()
                elif re.search(r'\bboba\b', leftover_lower):
                    leftover = re.sub(r'\bboba\b', 'Yes', leftover, flags=re.IGNORECASE).strip()
                if leftover:
                    base = re.sub(r'\s*\(.*\)\s*$', '', item_name).strip()
                    name = f"{base} ({leftover})"
                else:
                    name = item_name
                logger.info(f"_parse_order_summary: matched '{candidate}' → '{item_name}' (code={matched_code}), leftover='{leftover}', final name='{name}'")
                item_entry: dict = {"name": name, "quantity": quantity}
                if matched_code:
                    item_entry["code"] = matched_code
                items.append(item_entry)
                found = True

            if not found:
                logger.info(f"_parse_order_summary: NO MATCH for '{rest}', passing through")
                items.append({"name": rest, "quantity": quantity})

    return items


def _tokenize_poke_choices(text: str) -> list[str]:
    """Convert a run of poke-choice words into canonical comma-separated tokens.

    Input:  "sushi rice tofu x3 shrimp cucumber eel sauce"
    Output: ["sushi rice", "tofu x3", "shrimp", "cucumber", "eel sauce"]

    Strategy: greedy left-to-right matching against known poke vocab dictionaries.
    Uses the module-level POKE_* dicts already imported from kikko_fuzzy_vocab.
    """
    # Build a flat lookup: alias/canonical → canonical
    vocab: dict[str, str] = {}
    for vocab_dict in (POKE_BASE, POKE_PROTEIN, POKE_MIXIN, POKE_SAUCE, POKE_TOPPING, POKE_CRUNCH):
        for canonical, aliases in vocab_dict.items():
            vocab[canonical.lower()] = canonical
            for alias in aliases:
                vocab[alias.lower()] = canonical

    words = text.lower().split()
    tokens: list[str] = []
    i = 0
    while i < len(words):
        # Handle "x<N>" multiplier attached to previous token or standalone
        if re.match(r'^x\d+$', words[i]):
            if tokens:
                tokens[-1] = f"{tokens[-1]} {words[i].upper()}"
            i += 1
            continue

        # Try longest match first (up to 3 words)
        matched = False
        for length in (3, 2, 1):
            if i + length > len(words):
                continue
            phrase = " ".join(words[i: i + length])
            if phrase in vocab:
                tokens.append(vocab[phrase])
                i += length
                matched = True
                break

        if not matched:
            # Unknown word — pass through verbatim (might be a choice not in vocab)
            tokens.append(words[i])
            i += 1

    return tokens


def _parse_order_summary(order_summary: str) -> list[dict]:
    """Parse a plain-text order summary into structured Meima menu items."""
    if not order_summary:
        return []

    num_words = {
        "a": 1,
        "an": 1,
        "one": 1,
        "two": 2,
        "three": 3,
        "four": 4,
        "five": 5,
        "six": 6,
        "seven": 7,
        "eight": 8,
        "nine": 9,
        "ten": 10,
    }

    def _extract_qty(segment: str) -> tuple[int, str]:
        segment = segment.strip()
        match = re.match(
            r"^(\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten)\b",
            segment,
            flags=re.IGNORECASE,
        )
        if not match:
            return 1, segment
        raw = match.group(1).lower()
        qty = int(raw) if raw.isdigit() else num_words.get(raw, 1)
        return max(1, qty), segment[match.end():].strip()

    def _clean_segment(segment: str) -> str:
        segment = re.sub(
            r"^(?:i want|i need|can i get|could i get|please add|add|order|give me)\b",
            "",
            segment,
            flags=re.IGNORECASE,
        )
        return re.sub(r"\s+", " ", segment).strip(" ,.")

    def _resolve_with_leftover(segment: str) -> tuple[dict | None, str]:
        segment = _clean_segment(segment)
        if not segment:
            return None, ""

        code_match = re.match(r"^([A-Za-z]{1,2}\d{1,2})\b", segment)
        if code_match:
            code = code_match.group(1).upper()
            return _MENU_BY_CODE.get(code), segment[code_match.end():].strip(" ,")

        words = segment.split()
        for end in range(len(words), 0, -1):
            candidate = " ".join(words[:end]).strip()
            menu_item = _resolve_menu_item(candidate)
            if menu_item:
                leftover = " ".join(words[end:]).strip(" ,")
                return menu_item, leftover

        menu_item = _resolve_menu_item(segment)
        return menu_item, ""

    raw_segments = [s.strip() for s in re.split(r",|;|\n", order_summary) if s.strip()]
    if len(raw_segments) == 1:
        raw_segments = [s.strip() for s in re.split(r"\band\b", order_summary, flags=re.IGNORECASE) if s.strip()]

    items: list[dict] = []
    for segment in raw_segments:
        quantity, rest = _extract_qty(segment)
        rest = _clean_segment(rest)
        if not rest:
            continue

        menu_item, leftover = _resolve_with_leftover(rest)
        if not menu_item:
            items.append({"name": rest, "quantity": quantity})
            continue

        name = menu_item["name"]
        if leftover:
            name = f"{name} ({leftover})"
        items.append({"name": name, "quantity": quantity, "code": menu_item["code"]})

    return items


@app.post("/tools/validate_order")
async def tool_validate_order(request: Request):
    """Retell tool — validates an order and calculates correct total before placing it.

    Accepts two input formats:

    1. JSON items array (original format):
       {"args": {"items": "[{\"name\":\"Tonkotsu Ramen\",\"quantity\":1}]"}}

    2. Plain-text order summary (new format):
       {"args": {"order_summary": "1 large poke bowl sushi rice tofu x3 shrimp cucumber eel sauce"}}

    Returns plain text summarizing validation results and calculated subtotal.
    AI should fix any issues before calling place_order.
    """
    try:
        body = await request.json()
    except Exception:
        return Response(content="ERROR: invalid request body", media_type="text/plain", status_code=400)

    args = body.get("arguments", body.get("args", body))
    call_id = body.get("call_id", body.get("call", {}).get("call_id", "default"))

    # --- Determine items: prefer order_summary, fall back to items ---
    order_summary = args.get("order_summary", "")
    items_raw = args.get("items", "")

    if order_summary and isinstance(order_summary, str) and order_summary.strip():
        # New path: parse plain-text summary into structured items
        logger.info(f"validate_order: parsing order_summary: {order_summary!r}")
        items = _parse_order_summary(order_summary.strip())
        if not items:
            return Response(
                content="ERROR: could not parse any items from order_summary",
                media_type="text/plain",
            )
    elif items_raw:
        # Original path: JSON array (string or list)
        if isinstance(items_raw, str):
            try:
                items = json.loads(items_raw)
            except (json.JSONDecodeError, ValueError) as e:
                return Response(content=f"ERROR: could not parse items JSON: {e}", media_type="text/plain")
        elif isinstance(items_raw, list):
            items = items_raw
        else:
            return Response(content="ERROR: items must be a JSON array string or list", media_type="text/plain")
    else:
        return Response(
            content="ERROR: provide either 'items' (JSON array) or 'order_summary' (plain text)",
            media_type="text/plain",
        )

    if not isinstance(items, list) or not items:
        return Response(content="ERROR: items must be a non-empty list", media_type="text/plain")

    logger.info(f"validate_order: checking {len(items)} items")

    issues: list[str] = []
    line_items: list[str] = []
    priced_items: list[dict] = []
    grand_total = 0.0

    for entry in items:
        if not isinstance(entry, dict):
            continue

        raw_name = str(entry.get("name", "")).strip()
        quantity = int(entry.get("quantity", 1) or 1)
        quantity = max(1, quantity)
        entry_code = str(entry.get("code", "")).strip()

        base_name = _strip_choices(raw_name)
        choices_text = _get_choices_text(raw_name)
        menu_item = _resolve_menu_item(base_name, entry_code)
        if not menu_item:
            issues.append(f'"{raw_name}": NOT FOUND on menu')
            continue

        missing_choices = _check_required_choices(menu_item["code"], choices_text)
        if missing_choices:
            issues.append(f'"{menu_item["name"]}": MISSING REQUIRED CHOICE — {", ".join(missing_choices)}')

        addon_price = _calc_addon_price(menu_item["code"], choices_text)
        unit_price = round(float(menu_item["price"]) + addon_price, 2)
        item_total = round(unit_price * quantity, 2)
        addon_parts = _describe_selected_addons(menu_item["code"], choices_text)

        display_name = menu_item["name"]
        if choices_text:
            display_name = f"{display_name} ({choices_text})"

        if addon_parts:
            line = f"- {quantity}x {display_name}: ${menu_item['price']:.2f} {' '.join(addon_parts)} = ${unit_price:.2f} each"
        else:
            line = f"- {quantity}x {display_name}: ${unit_price:.2f}"
        if quantity > 1:
            line += f" (total: ${item_total:.2f})"
        line_items.append(line)

        priced_items.append(
            {
                "name": display_name,
                "quantity": quantity,
                "price": unit_price,
                "code": menu_item["code"],
            }
        )
        grand_total += item_total

    lines: list[str] = []
    if issues:
        lines.append("ORDER HAS ISSUES:")
        for issue in issues:
            lines.append(f"- {issue}")
        if line_items:
            lines.append("Items processed so far:")
            lines.extend(line_items)
        lines.append(f"Subtotal: ${grand_total:.2f}")
        lines.append("FIX THESE BEFORE PLACING ORDER")
    else:
        lines.append("ORDER VALID")
        lines.append("Items:")
        lines.extend(line_items)
        lines.append(f"Subtotal: ${grand_total:.2f}")

        if _redis_client:
            cached = {
                "storeId": STORE_ID,
                "customerName": "",
                "customerPhone": "",
                "items": priced_items,
                "total": f"{grand_total:.2f}",
                "currency": "USD",
                "paymentMethod": "online",
                "notes": "",
            }
            cache_key = f"meima:validated:{call_id}" if call_id and call_id != "default" else "meima:validated_order"
            _redis_client.setex(cache_key, 1800, json.dumps(cached))
            logger.info(f"validate_order: cached VALID order → {cache_key}")

    result = "\n".join(lines)
    logger.info(f"validate_order: {'ISSUES' if issues else 'VALID'} — subtotal=${grand_total:.2f}, issues={len(issues)}")
    return Response(content=result, media_type="text/plain")

    issues: list[str] = []
    line_items: list[str] = []
    grand_total = 0.0

    for entry in items:
        raw_name: str = str(entry.get("name", "")).strip()
        quantity: int = int(entry.get("quantity", 1))
        if quantity < 1:
            quantity = 1

        base_name = _strip_choices(raw_name)
        choices_text = _get_choices_text(raw_name)

        # Step 1: look up menu item
        # If the parser already identified a code, use it directly (avoids name
        # re-matching that can pick the wrong variant, e.g. D1 instead of L1).
        entry_code = entry.get("code")
        if entry_code:
            code_upper = str(entry_code).upper()
            matches = [item for item in MENU if item["code"].upper() == code_upper]
            if matches:
                logger.info(f"validate_order: direct code lookup '{code_upper}' → '{matches[0]['name']}'")
        else:
            matches = []

        if not matches:
            matches = find_item(base_name)
        if not matches and choices_text:
            # Try the full name as fallback
            matches = find_item(raw_name)
        if not matches:
            # Try resolve_menu_text as final fallback
            resolved = resolve_menu_text(base_name)
            resolved_matches = resolved.get("matches", [])
            if resolved_matches:
                best = max(resolved_matches, key=lambda m: m["confidence"])
                if best["confidence"] >= 0.55:
                    suggestion_matches = find_item(best["item"])
                    if suggestion_matches:
                        s = suggestion_matches[0]
                        issues.append(
                            f'"{raw_name}": NOT FOUND. Did you mean "{s["name"]}" ({s["code"]}, ${s["price"]:.2f})?'
                        )
                        continue
            issues.append(f'"{raw_name}": NOT FOUND on menu')
            continue

        # If multiple matches, pick the best one
        menu_item = matches[0]
        item_code = menu_item["code"]
        base_price = menu_item["price"]

        # Step 2: check required choices
        missing_choices = _check_required_choices(item_code, choices_text)
        if missing_choices:
            missing_str = ", ".join(missing_choices)
            issues.append(f'"{base_name}": MISSING REQUIRED CHOICE — {missing_str}')

        # Step 3: calculate item price including add-ons
        if _is_poke_bowl(item_code):
            premium_topping_price = _calc_poke_addon_price(choices_text)
            extra_scoop_price = _count_poke_extra_scoop_price(item_code, choices_text)
            addon_price = premium_topping_price + extra_scoop_price
        else:
            addon_price = _calc_addon_price(item_code, choices_text)
            premium_topping_price = 0.0
            extra_scoop_price = 0.0

        item_unit_price = base_price + addon_price
        item_total = item_unit_price * quantity

        # Build line item string
        if addon_price > 0.0:
            # Break down the add-ons for transparency
            addon_parts = []
            choices_lower = choices_text.lower()
            # Use cleaned choices text (negated items stripped) for poke topping display
            cleaned_choices_lower = _strip_no_items(choices_text).lower()
            if item_code in _DINNER_CODES or item_code in _LUNCH_CODES:
                if "fried rice" in choices_lower:
                    addon_parts.append("+$1.25 fried rice")
            if item_code in _BUBBLE_TEA_CODES:
                if "yes" in choices_lower or ("boba" in choices_lower and "no boba" not in choices_lower):
                    addon_parts.append("+$1.00 boba")
            if item_code in _RAMEN_CODES_SET:
                if "kale" in choices_lower or "thick noodle" in choices_lower or "thick noodles" in choices_lower:
                    addon_parts.append("+$2.00 kale noodle")
            if _is_poke_bowl(item_code):
                for topping in _POKE_PREMIUM_TOPPINGS:
                    if topping in cleaned_choices_lower:
                        addon_parts.append(f"+$1.00 {topping}")
                if extra_scoop_price > 0.0:
                    n_extra = round(extra_scoop_price / 2.95)
                    addon_parts.append(f"+${extra_scoop_price:.2f} ({n_extra} extra scoop{'s' if n_extra != 1 else ''} @$2.95)")
            addon_detail = " ".join(addon_parts)
            line = f"- {quantity}x {menu_item['name']}: ${base_price:.2f} {addon_detail} = ${item_unit_price:.2f} each"
        else:
            line = f"- {quantity}x {menu_item['name']}: ${item_unit_price:.2f}"

        if quantity > 1:
            line += f" (total: ${item_total:.2f})"

        line_items.append(line)
        grand_total += item_total

    # Assemble response
    lines: list[str] = []

    if issues:
        lines.append("ORDER HAS ISSUES:")
        for issue in issues:
            lines.append(f"- {issue}")
        if line_items:
            lines.append("Items processed so far:")
            lines.extend(line_items)
        lines.append(f"Subtotal: ${grand_total:.2f}")
        lines.append("FIX THESE BEFORE PLACING ORDER")
    else:
        lines.append("ORDER VALID")
        lines.append("Items:")
        lines.extend(line_items)
        lines.append(f"Subtotal: ${grand_total:.2f}")

        # Cache validated order for place_order to use
        # Build items with prices for post-call submission
        if _redis_client:
            priced_items = []
            for entry in items:
                raw_name = str(entry.get("name", "")).strip()
                quantity = int(entry.get("quantity", 1))
                code = entry.get("code", "")
                # Look up price from menu
                price = 0
                if code:
                    for m_item in MENU:
                        if m_item["code"].upper() == code.upper():
                            price = m_item["price"]
                            break
                priced_items.append({"name": raw_name, "quantity": quantity, "price": price, "code": code})

            cached = {
                "storeId": STORE_ID,
                "customerName": "",
                "customerPhone": "",
                "items": priced_items,
                "total": f"{grand_total:.2f}",
                "currency": "USD",
                "paymentMethod": "online",
                "notes": "",
            }
            # Per-call cache key: isolate concurrent calls from each other
            cache_key = f"meima:validated:{call_id}" if call_id and call_id != "default" else "meima:validated_order"
            _redis_client.setex(cache_key, 1800, json.dumps(cached))
            logger.info(f"validate_order: cached VALID order → {cache_key}")

    result = "\n".join(lines)
    logger.info(f"validate_order: {'ISSUES' if issues else 'VALID'} — subtotal=${grand_total:.2f}, issues={len(issues)}")
    return Response(content=result, media_type="text/plain")


# ─── Twilio Incoming Call (time-based routing) ───────────────────────────────

CLOSED_MESSAGE = (
    "Thank you for calling Meima Restaurant. "
    "We are currently closed. "
    "Our regular hours are Tuesday through Thursday, 11 AM to 9:30 PM. "
    "Friday and Saturday, 11 AM to 10:30 PM. "
    "Sunday, 12 PM to 9:30 PM. "
    "We are closed on Mondays. "
    "Please call us back during business hours to place an order. "
    "Thank you and have a great day!"
)


@app.post("/twilio/incoming")
@app.get("/twilio/incoming")
async def twilio_incoming(request: Request):
    """Twilio voice webhook — routes calls based on business hours.
    - Open: register call with Retell → SIP connect to agent
    - Closed: TwiML <Say> message → <Hangup> (zero Retell cost)
    """
    form = await request.form()
    caller = form.get("From", "") or form.get("from", "")

    now = datetime.now(TZ)
    hours_info = _hours_status(now)
    is_open = hours_info["is_open"]

    # TEMP: bypass hours check for testing (remove after testing)
    TESTING_MODE = os.getenv("TESTING_BYPASS_HOURS", "false").lower() == "true"
    if not is_open and not TESTING_MODE:
        logger.info(
            f"Twilio incoming: CLOSED ({now.strftime('%I:%M %p %A')}), next_open={hours_info['next_open']}"
        )
        twiml = """<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Say voice="Google.en-US-Neural2-F" language="en-US">Thank you for calling Meima Restaurant. We are currently closed. Tuesday through Thursday we are open 11 AM to 9 30 PM. Friday and Saturday, 11 AM to 10 30 PM. Sunday, 12 PM to 9 30 PM. We are closed on Mondays. Please call us back during business hours.</Say>
  <Hangup/>
</Response>"""
        return Response(content=twiml, media_type="application/xml")

    if TESTING_MODE and not is_open:
        logger.info(f"Twilio incoming: CLOSED but TESTING_BYPASS_HOURS=true, connecting to Retell")

    # Business hours: register call with Retell and connect via SIP
    logger.info(f"Twilio incoming: OPEN ({now.strftime('%I:%M %p %A')}), registering with Retell")
    try:
        async with aiohttp.ClientSession() as session:
            resp = await session.post(
                "https://api.retellai.com/v2/register-phone-call",
                headers={
                    "Authorization": f"Bearer {RETELL_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "agent_id": RETELL_AGENT_ID,
                    "from_number": caller or "+10000000000",
                    "to_number": TWILIO_MEIMA_NUMBER,
                    "direction": "inbound",
                    "metadata": {
                        "customer_phone": caller or "",
                    },
                },
            )
            data = await resp.json()
            call_id = data.get("call_id", "")
            if not call_id:
                raise ValueError(f"No call_id in response: {data}")
            logger.info(f"Twilio incoming: registered call_id={call_id}")
            # Store call_id → caller mapping in Redis so /sms/init can resolve it
            # (Retell register-phone-call mode doesn't resolve template variables)
            if _redis_client and caller:
                _redis_client.setex(f"meima:caller:{call_id}", 3600, caller)
                _redis_client.setex("meima:latest_caller", 3600, caller)
    except Exception as e:
        logger.error(f"Twilio incoming: Retell register failed: {e}")
        twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Say voice="Google.en-US-Neural2-F" language="en-US">Sorry, we are experiencing technical difficulties. Please call back shortly or try our main number at {RESTAURANT_PHONE_SPOKEN}.</Say>
  <Hangup/>
</Response>"""
        return Response(content=twiml, media_type="application/xml")

    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Dial>
    <Sip>sip:{call_id}@sip.retellai.com</Sip>
  </Dial>
</Response>"""
    return Response(content=twiml, media_type="application/xml")


@app.post("/twilio/fallback")
@app.get("/twilio/fallback")
async def twilio_fallback(request: Request):
    """Fallback when primary webhook fails — forward to store phone directly."""
    logger.warning("Twilio fallback triggered! Primary webhook failed.")
    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Say voice="Polly.Joanna">Please hold while we connect you to the restaurant.</Say>
  <Dial>{TRANSFER_NUMBER}</Dial>
</Response>"""
    return Response(content=twiml, media_type="application/xml")


# ─── Retell Inbound Webhook (legacy, for retell-twilio number) ───────────────

@app.post("/retell/inbound")
async def retell_inbound(request: Request):
    """Retell inbound webhook — for the old retell-twilio number."""
    is_open = _is_open()

    if is_open or not RETELL_CLOSED_AGENT_ID:
        return {"call_inbound": {}}
    return {"call_inbound": {"override_agent_id": RETELL_CLOSED_AGENT_ID}}


# ─── Price Validation ────────────────────────────────────────────────────────

# Canonical price list — single source of truth for server-side validation
PRICE_TABLE = {
    # Ramen
    "tonkotsu ramen": 13.95, "yummy chicken": 13.95, "miso ramen": 13.95,
    "wonton ramen": 13.95, "curry ramen": 13.95, "vegetable ramen": 13.95,
    "tan tan ramen": 13.95, "korean seafood ramen": 15.95,
    "beef ramen": 15.95, "kimchi ramen": 14.95,
    # Appetizers
    "edamame": 4.95, "spicy edamame": 5.95, "grilled edamame": 5.95,
    "spring roll": 4.25, "egg roll": 3.95, "crab puff": 6.95,
    "gyoza": 7.95, "agedashi tofu": 6.95, "jalapeno bomb": 8.95,
    "takoyaki": 8.95, "octopus ball": 8.95, "crispy calamari": 8.95,
    "popcorn chicken": 7.95, "fried shrimp shumai": 6.95, "shumai": 6.95,
    "pork katsu": 7.95, "chicken katsu": 7.95, "katsu": 7.95,
    "kimchi fries": 7.95, "yummy chashu bun": 6.95, "chashu bun": 6.95,
    "tempura asparagus": 8.95, "tempura vegetable": 7.95,
    "tempura sweet potato": 7.95, "tempura shrimp": 9.99,
    # Fried Rice
    "chicken fried rice": 11.95, "beef fried rice": 12.95,
    "shrimp fried rice": 12.95, "vegetable fried rice": 10.95,
    "pork chashu fried rice": 11.95, "combo fried rice": 12.95,
    # Yaki Udon
    "chicken yaki udon": 13.95, "beef yaki udon": 14.95,
    "shrimp yaki udon": 14.95, "vegetable yaki udon": 13.95,
    "combo yaki udon": 14.95,
    # Dinner Specials
    "teriyaki chicken": 17.95, "teriyaki salmon": 18.95,
    "teriyaki shrimp": 18.95, "teriyaki veggie": 15.95,
    "teriyaki veggie with fried tofu": 15.95,
    "japanese beef gyudon": 17.95, "beef gyudon": 17.95, "gyudon": 17.95,
    "dinner chicken katsu": 15.95, "dinner pork katsu": 15.95,
    "curry chicken": 15.95, "yakiniku beef": 17.95,
    "dinner tempura shrimp": 17.95, "unagi don": 21.95,
    # Lunch Bento
    "lunch teriyaki chicken": 11.95, "lunch teriyaki salmon": 11.95,
    "lunch teriyaki tofu": 11.95, "lunch teriyaki shrimp": 11.95,
    "lunch chicken katsu": 11.95, "lunch pork katsu": 11.95,
    "lunch japanese beef gyudon": 12.95, "lunch beef gyudon": 12.95,
    "lunch curry chicken": 11.95, "lunch yakiniku beef": 12.95,
    "lunch tempura shrimp": 12.95, "lunch unagi don": 13.95,
    # Poke Bowl
    "regular poke bowl": 13.95, "large poke bowl": 15.95,
    "poke bowl": 13.95, "poke bowl regular": 13.95, "poke bowl large": 15.95,
    # Kids Menu
    "kids chicken nuggets": 6.95, "chicken nuggets": 6.95,
    "kids chicken nugget": 6.95, "chicken nugget": 6.95,
    "kids chicken nuggets with french fries": 6.95,
    "kids fantail shrimp": 6.95, "fantail shrimp": 6.95,
    "kids fantail shrimp with french fries": 6.95,
    "kids tempura veggies": 6.95, "tempura veggies": 6.95,
    "french fries": 3.95, "kids french fries": 3.95,
    "kid chicken ramen": 8.95, "kids chicken ramen": 8.95,
    # Bubble Tea
    "bubble tea": 4.95, "original tea": 4.95, "brown sugar tea": 4.95,
    "taro tea": 4.95, "mango tea": 4.95, "cookies and cream tea": 4.95,
    "coffee tea": 4.95, "coconut tea": 4.95, "strawberry tea": 4.95,
    "thai tea": 4.95, "avocado tea": 4.95,
    # Desserts
    "fried ice cream": 6.95, "cheese cake": 5.95, "cheesecake": 5.95,
    "tempura cheese cake": 6.95, "mochi ice cream combo": 5.95,
    # Drinks
    "softdrink": 3.15, "soft drink": 3.15, "coke": 3.15, "diet coke": 3.15,
    "sprite": 3.15, "ice tea": 3.15, "iced tea": 3.15, "hot tea": 3.50,
    "bottle water": 2.95, "water": 2.95,
    "orange juice": 3.50, "apple juice": 3.50, "perrier": 3.50,
    "japanese soda": 4.50,
    # Soups & Salads
    "miso soup": 3.50, "chicken wonton soup": 4.95,
    "house salad": 4.95, "seaweed salad": 5.25, "kimchi": 3.95,
}

# Add-on prices
ADDON_PRICES = {
    "boba": 1.00, "add boba": 1.00,
    "fried rice upgrade": 1.25, "fried rice": 1.25,  # upgrade only
    "thick noodle": 2.00, "kale noodle": 2.00, "thick noodles": 2.00,
    "extra scoop": 2.95, "additional scoop": 2.95,
    "avocado": 1.00, "cream cheese": 1.00, "crab salad": 1.00,  # poke toppings
}


def _validate_and_fix_prices(items: list) -> tuple[list, float]:
    """Validate item prices against PRICE_TABLE. Fix wrong prices.
    Returns (corrected_items, corrected_total)."""
    corrected = []
    total = 0
    for item in items:
        if not isinstance(item, dict):
            continue
        name = item.get("name", "")
        qty = item.get("quantity", 1)
        ai_price = float(item.get("price", 0))

        # Try to find the correct price
        name_lower = name.lower().strip()
        # Remove common suffixes for matching
        match_name = name_lower
        for suffix in [" with french fries", " w/ french fries", " (steamed)", " (pan fried)",
                       " dinner special", " lunch special"]:
            if match_name.endswith(suffix):
                match_name = match_name[:-len(suffix)].strip()

        # Check if name contains dinner/lunch context
        is_lunch = "lunch bento" in name_lower or "bento" in name_lower or "lunch" in name_lower
        is_dinner = "dinner" in name_lower or "special" in name_lower

        # Items that exist as both appetizer AND dinner special — must use correct price
        DUAL_PRICE_ITEMS = {"chicken katsu", "pork katsu", "tempura shrimp"}

        correct_price = None
        # Direct lookup
        if match_name in PRICE_TABLE:
            # Check for dual-price ambiguity: if it's a dinner order but matched appetizer
            if match_name in DUAL_PRICE_ITEMS and is_dinner:
                dinner_key = f"dinner {match_name}"
                if dinner_key in PRICE_TABLE:
                    correct_price = PRICE_TABLE[dinner_key]
                else:
                    correct_price = PRICE_TABLE[match_name]
            else:
                correct_price = PRICE_TABLE[match_name]
        # Try with "dinner " prefix for dinner specials
        elif is_dinner:
            clean = match_name.replace("dinner ", "").replace("dinner special ", "")
            dinner_key = f"dinner {clean}"
            if dinner_key in PRICE_TABLE:
                correct_price = PRICE_TABLE[dinner_key]
            elif clean in PRICE_TABLE:
                correct_price = PRICE_TABLE[clean]
        # Try with "lunch " prefix
        elif is_lunch:
            clean = match_name.replace("lunch bento ", "").replace("bento ", "").replace("lunch ", "")
            lunch_key = f"lunch {clean}"
            if lunch_key in PRICE_TABLE:
                correct_price = PRICE_TABLE[lunch_key]
        # Fuzzy: check if any key is contained in the name
        # Prefer longer (more specific) matches, but exclude side items
        SIDE_ITEMS = {"house salad", "miso soup", "white rice", "fried rice",
                      "spring roll", "kimchi", "seaweed salad"}
        if correct_price is None:
            best_key = None
            best_len = 0
            has_main_match = False
            for key, price in PRICE_TABLE.items():
                if key in name_lower and len(key) > 4 and len(key) > best_len:
                    is_side = key in SIDE_ITEMS
                    # Skip side items if we already have a main item match
                    if is_side and has_main_match:
                        continue
                    # For dual-price items, prefer "dinner X" if dinner context
                    if is_dinner and key in DUAL_PRICE_ITEMS:
                        dinner_key = f"dinner {key}"
                        if dinner_key in PRICE_TABLE:
                            best_key = dinner_key
                            best_len = len(dinner_key)
                            has_main_match = True
                            continue
                    # If this is a main item, it overrides any previous side match
                    if not is_side:
                        best_key = key
                        best_len = len(key)
                        has_main_match = True
                    elif not has_main_match:
                        best_key = key
                        best_len = len(key)
            if best_key:
                correct_price = PRICE_TABLE[best_key]

        # Check for add-ons in the name (e.g., "Avocado Bubble Tea (Boba)")
        addon_total = 0
        for addon_key, addon_price in ADDON_PRICES.items():
            # "boba" in parentheses or "fried rice" as a choice
            if addon_key in name_lower and addon_key not in ("fried rice",):
                addon_total += addon_price
            # Detect fried rice upgrade: "(fried rice)" OR "with fried rice"
            elif addon_key == "fried rice" and ("(fried rice)" in name_lower or "with fried rice" in name_lower):
                # Add $1.25 upgrade UNLESS this is a standalone fried rice dish
                standalone_fr_dishes = {"chicken fried rice", "beef fried rice", "shrimp fried rice",
                                        "vegetable fried rice", "pork chashu fried rice", "combo fried rice"}
                if not any(fr in name_lower for fr in standalone_fr_dishes):
                    addon_total += addon_price

        if correct_price is not None:
            final_price = correct_price + addon_total
            if ai_price > 0 and abs(final_price - ai_price) > 0.01:
                # AI already provided a non-zero price — trust it over our lookup
                # CF calculates prices correctly from KB; our fuzzy match can get
                # the wrong lunch/dinner variant. Only override $0 prices.
                logger.info(f"Price kept as AI price: '{name}' AI=${ai_price:.2f} (lookup=${final_price:.2f})")
            elif ai_price <= 0:
                logger.warning(f"Price corrected: '{name}' AI=${ai_price:.2f} → correct=${final_price:.2f}")
                item["price"] = final_price
        else:
            logger.warning(f"Price not found in table: '{name}' — keeping AI price ${ai_price:.2f}")

        corrected.append(item)
        total += item["price"] * qty

    return corrected, round(total, 2)


# ─── Transcript Order Extraction (fallback when Redis is empty) ──────────────

async def _extract_order_from_transcript(transcript: str) -> dict | None:
    """Use Claude API to extract confirmed order from call transcript.
    Claude gets the full price table and returns correct prices directly.
    No fuzzy matching needed."""
    if not claude_client:
        return None

    try:
        response = claude_client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=1024,
            messages=[{"role": "user", "content": f"""Analyze this phone call transcript from Meima Restaurant.
Did the customer confirm a complete order?

IMPORTANT: Default to placing the order. If the customer mentioned specific items they want, that counts as an order — even if they hung up before explicitly saying "yes" or "place it".
Only return {{"confirmed": false}} if the customer EXPLICITLY cancelled ("never mind", "cancel", "forget it") or was ONLY asking questions without ever choosing items.
If in doubt, place the order. A missed order is worse than a wrong order.

USE THIS PRICE TABLE to set correct prices:

APPETIZERS: Edamame $4.95, Spicy Edamame $5.95, Spring Roll $4.25, Egg Roll $3.95, Crab Puff $6.95, Gyoza $7.95, Agedashi Tofu $6.95, Jalapeno Bomb $8.95, Takoyaki $8.95, Crispy Calamari $8.95, Popcorn Chicken $7.95, Shumai $6.95, Pork/Chicken Katsu (appetizer) $7.95, Kimchi Fries $7.95, Chashu Bun $6.95, Tempura Asparagus $8.95, Tempura Vegetable $7.95, Tempura Sweet Potato $7.95, Tempura Shrimp (appetizer) $9.99

RAMEN: Tonkotsu $13.95, Yummy Chicken $13.95, Miso $13.95, Korean Seafood $15.95, Kikko Special $15.95, Wonton $13.95, Curry $13.95, Vegetable $13.95, Tan Tan $13.95, Beef $15.95, Kimchi $14.95. Thick noodle upgrade +$2.00

FRIED RICE: Chicken $11.95, Beef $12.95, Shrimp $12.95, Vegetable $10.95, Pork Chashu $11.95, Combo $12.95
YAKI UDON: Chicken $13.95, Beef $14.95, Shrimp $14.95, Vegetable $13.95, Combo $14.95

DINNER SPECIALS (include miso soup + house salad + rice): Teriyaki Chicken $17.95, Teriyaki Salmon $18.95, Teriyaki Shrimp $18.95, Teriyaki Veggie/Tofu $15.95, Beef Gyudon $17.95, Chicken Katsu (dinner) $15.95, Pork Katsu (dinner) $15.95, Curry Chicken $15.95, Yakiniku Beef $17.95, Tempura Shrimp (dinner) $17.95, Unagi Don $21.95. Fried rice upgrade +$1.25

LUNCH BENTO (Mon-Fri 11AM-3PM, include soup/salad + rice + spring roll): Teriyaki Chicken $11.95, Teriyaki Salmon $11.95, Teriyaki Tofu $11.95, Teriyaki Shrimp $11.95, Katsu $11.95, Beef Gyudon $12.95, Curry Chicken $11.95, Yakiniku Beef $12.95, Tempura Shrimp $12.95, Unagi Don $13.95. Fried rice upgrade +$1.25

POKE BOWL: Regular (2 proteins) $13.95, Large (3 proteins) $15.95. Extra scoop +$2.95. Premium toppings (avocado/cream cheese/crab salad) +$1.00 each.

KIDS: Chicken Nuggets $6.95, Fantail Shrimp $6.95, Tempura Veggies $6.95, French Fries $3.95, Kid Chicken Ramen $8.95
BUBBLE TEA: $4.95 base, +$1.00 with boba
DESSERTS: Fried Ice Cream $6.95, Cheesecake $5.95, Tempura Cheesecake $6.95, Mochi Combo $5.95
DRINKS: Softdrink $3.15, Ice Tea $3.15, Hot Tea $3.50, Water $2.95, OJ/Apple Juice $3.50, Perrier $3.50, Japanese Soda $4.50
SOUP/SALAD: Miso Soup $3.50, Wonton Soup $4.95, House Salad $4.95, Seaweed Salad $5.25, Kimchi $3.95

PRICING RULES:
- Fried rice upgrade is +$1.25 on dinner specials and lunch bento (add to base price)
- Include the upgrade in the item price (e.g., Yakiniku Beef dinner with fried rice = $17.95 + $1.25 = $19.20)
- Boba add-on is +$1.00 on bubble tea
- Thick noodle upgrade is +$2.00 on ramen

Return JSON with CORRECT prices from the table above:
{{"confirmed": true, "items": [{{"name": "Item Name (choices)", "quantity": 1, "price": 19.20}}], "total": "19.20"}}

Transcript:
{transcript}"""}],
        )
        text = response.content[0].text.strip()
        import re
        json_match = re.search(r'\{[\s\S]*\}', text)
        if json_match:
            data = json.loads(json_match.group())
            if data.get("confirmed"):
                items = data.get("items", [])
                if items:
                    total = sum(float(i.get("price", 0)) * i.get("quantity", 1) for i in items)
                    return {
                        "storeId": STORE_ID,
                        "customerName": "",
                        "customerPhone": "",
                        "items": items,
                        "total": str(round(total, 2)),
                        "currency": "USD",
                        "paymentMethod": "online",
                        "notes": "Order recovered from transcript",
                        "source": "transcript_fallback",
                    }
    except Exception as e:
        logger.error(f"Transcript extraction error: {e}")

    return None


# ─── Post-Call Webhook (ALL order processing happens here) ──────────────────

PRICE_TABLE = {
    item["code"].lower(): float(item["price"])
    for item in MENU
}
PRICE_TABLE.update(
    {
        _clean_choice_label(item["name"]).lower(): float(item["price"])
        for item in MENU
    }
)


def _menu_catalog_for_prompt() -> str:
    lines: list[str] = []
    for item in MENU:
        price_text = "seasonal price, call restaurant" if item.get("seasonal") else f"${float(item['price']):.2f}"
        choice_bits = []
        for req in CHOICE_REQUIREMENTS.get(item["code"], []):
            options = ", ".join(_clean_choice_label(opt) for opt in req.get("options", []))
            choice_bits.append(f"{req['field']}: {options}")
        choice_text = f" | choices: {'; '.join(choice_bits)}" if choice_bits else ""
        lines.append(f"{item['code']} | {item['name']} | {price_text}{choice_text}")
    return "\n".join(lines)


_MENU_CATALOG_PROMPT = _menu_catalog_for_prompt()


def _validate_and_fix_prices(items: list) -> tuple[list, float]:
    """Re-price extracted items from the Meima menu source of truth."""
    corrected: list[dict] = []
    total = 0.0

    for item in items:
        if not isinstance(item, dict):
            continue

        raw_name = str(item.get("name", "")).strip()
        quantity = max(1, int(item.get("quantity", 1) or 1))
        entry_code = str(item.get("code", "")).strip()
        base_name = _strip_choices(raw_name)
        choices_text = _get_choices_text(raw_name)
        menu_item = _resolve_menu_item(base_name, entry_code)

        if not menu_item:
            ai_price = round(float(item.get("price", 0) or 0), 2)
            corrected.append(
                {
                    "name": raw_name,
                    "quantity": quantity,
                    "price": ai_price,
                    "code": entry_code,
                }
            )
            total += ai_price * quantity
            continue

        addon_price = _calc_addon_price(menu_item["code"], choices_text)
        unit_price = round(float(menu_item["price"]) + addon_price, 2)
        display_name = menu_item["name"]
        if choices_text:
            display_name = f"{display_name} ({choices_text})"

        corrected.append(
            {
                "name": display_name,
                "quantity": quantity,
                "price": unit_price,
                "code": menu_item["code"],
            }
        )
        total += unit_price * quantity

    return corrected, round(total, 2)


async def _extract_order_from_transcript(transcript: str) -> dict | None:
    """Fallback transcript recovery using the live Meima menu catalog."""
    if not claude_client or not transcript.strip():
        return None

    try:
        response = claude_client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=1400,
            messages=[
                {
                    "role": "user",
                    "content": f"""Analyze this Meima Restaurant phone transcript and decide whether a confirmed pickup order should be recovered.

Rules:
- Return ONLY JSON.
- If the customer clearly selected food and did not cancel, treat it as confirmed.
- If the customer explicitly cancels or only asks questions, return {{"confirmed": false}}.
- Use only exact Meima menu items from the catalog below.
- Include required choices in the item name using parentheses, for example: "Sesame Chicken (White Meat, Fried Rice, Wonton Soup)".
- Use the exact menu code when you know it.
- Lunch Specials are only Tuesday-Saturday 11:30 AM-3:30 PM except holidays.
- Seasonal whole fish items cannot be auto-priced. If the order depends on a seasonal fish price, return {{"confirmed": false}}.
- Price each item at the unit price, including any required Meima add-ons like White Meat +$1.00.

Return JSON like:
{{"confirmed": true, "items": [{{"name": "Sesame Chicken (White Meat, Fried Rice, Wonton Soup)", "quantity": 1, "price": 10.55, "code": "LS13"}}], "notes": "Recovered from transcript"}}

Menu catalog:
{_MENU_CATALOG_PROMPT}

Transcript:
{transcript}""",
                }
            ],
        )
        text = response.content[0].text.strip()
        json_match = re.search(r"\{[\s\S]*\}", text)
        if not json_match:
            return None

        data = json.loads(json_match.group())
        if not data.get("confirmed"):
            return None

        corrected_items, corrected_total = _validate_and_fix_prices(data.get("items", []))
        if not corrected_items:
            return None

        if any(
            _MENU_BY_CODE.get(str(item.get("code", "")).upper(), {}).get("seasonal")
            for item in corrected_items
        ):
            return None

        return {
            "storeId": STORE_ID,
            "customerName": "",
            "customerPhone": "",
            "items": corrected_items,
            "total": str(corrected_total),
            "currency": "USD",
            "paymentMethod": "online",
            "notes": data.get("notes", "Order recovered from transcript"),
            "source": "transcript_fallback",
        }
    except Exception as e:
        logger.error(f"Transcript extraction error: {e}")
        return None


@app.post("/retell/post-call")
async def post_call_webhook(request: Request):
    """Called by Retell after every call ends.
    This is where we ACTUALLY place orders, send notifications, and print receipts."""
    try:
        body = await request.json()
    except Exception:
        return {"status": "ok"}

    call_id = body.get("call_id", "")
    call = body.get("call", body)
    transcript = call.get("transcript", "")
    from_number = call.get("from_number", "")
    to_number = call.get("to_number", "")
    duration = call.get("duration_ms", 0) // 1000 if call.get("duration_ms") else 0
    disconnect = call.get("disconnection_reason", "")
    call_analysis = call.get("call_analysis", {})
    summary = call_analysis.get("call_summary", "") if isinstance(call_analysis, dict) else ""

    logger.info(f"Post-call: {call_id[:20]} from=***{from_number[-4:] if from_number else '?'} dur={duration}s disconnect={disconnect}")

    # Deduplicate: Retell sends post-call webhook multiple times simultaneously
    # Use atomic SETNX to prevent race conditions
    if _redis_client:
        # Primary key: call_id. Fallback: from_number + duration (for register-phone-call)
        dedup_id = call_id or f"{from_number}:{duration}"
        if dedup_id and dedup_id != ":0":
            dedup_key = f"meima:postcall:{dedup_id}"
            was_set = _redis_client.set(dedup_key, "1", ex=3600, nx=True)
            if not was_set:
                logger.info(f"Duplicate post-call for {dedup_id[:20]}, skipping")
                return {"status": "ok"}

    # 1. Sync conversation to miaojieai.com
    try:
        conv_payload = {
            "storeId": STORE_ID,
            "callId": call_id,
            "callerPhone": from_number,
            "transcript": transcript,
            "summary": summary,
            "duration": duration,
            "direction": "inbound",
        }
        status_code, result = await _api_post("/api/conversations", conv_payload)
        if status_code in (200, 201):
            logger.info(f"Conversation synced to miaojieai: {call_id[:12]}")
        else:
            logger.warning(f"Conversation sync failed: {status_code}")
    except Exception as e:
        logger.error(f"Conversation sync error: {e}")

    # 2. Check for pending order in Redis — try call_id first (most reliable),
    #    then fall back to phone-based lookup
    order_data = None
    if _redis_client:
        # Try call_id-based lookup first (immune to phone number issues)
        if call_id:
            call_key = f"meima:pending_order:call:{call_id}"
            raw = _redis_client.get(call_key)
            if raw:
                order_data = json.loads(raw)
                _redis_client.delete(call_key)
                logger.info(f"Found pending order by call_id {call_id[:12]}: {len(order_data.get('items',[]))} items")
                # Also clean up the phone-based key if it exists
                if from_number:
                    phone_clean = from_number.replace("+", "").replace("-", "").replace(" ", "")
                    _redis_client.delete(f"meima:pending_order:{phone_clean}")

        # Fallback: phone-based lookup
        if not order_data and from_number:
            phone_clean = from_number.replace("+", "").replace("-", "").replace(" ", "")
            key = f"meima:pending_order:{phone_clean}"
            raw = _redis_client.get(key)
            if raw:
                order_data = json.loads(raw)
                _redis_client.delete(key)
                logger.info(f"Found pending order by phone {phone_clean}: {len(order_data.get('items',[]))} items")

        # Also check validated order cache (from validate_order — when place_order was skipped)
        # Try per-call key first, then fall back to global key
        if not order_data:
            validated_raw = None
            validated_key = None
            if call_id:
                validated_key = f"meima:validated:{call_id}"
                validated_raw = _redis_client.get(validated_key)
            if not validated_raw:
                validated_key = "meima:validated_order"
                validated_raw = _redis_client.get(validated_key)
            if validated_raw:
                order_data = json.loads(validated_raw)
                order_data["customerPhone"] = from_number
                _redis_client.delete(validated_key)
                logger.info(f"Found validated order for call {call_id[:12]}: {len(order_data.get('items',[]))} items (place_order was skipped)")

    # 2b. FALLBACK: If no order in Redis but transcript shows a confirmed order,
    #     extract order from transcript using Claude API.
    #     This handles the case where customer hangs up right after AI says
    #     "let me place your order" but before save_order completes.
    if not order_data and transcript and claude_client:
        order_data = await _extract_order_from_transcript(transcript)
        if order_data:
            logger.info(f"Order recovered from transcript: {len(order_data.get('items',[]))} items")
            await _alert(f"<b>⚠️ ORDER RECOVERED FROM TRANSCRIPT</b>\nRedis had no order, but transcript showed confirmed order. Proceeding.")

    # 3. If there's a pending order, submit it now
    if order_data:
        # Fix customer phone and name if empty
        if not order_data.get("customerPhone") and from_number:
            order_data["customerPhone"] = from_number
        if not order_data.get("customerName") and from_number:
            digits = from_number.replace("+", "").replace("-", "").replace(" ", "")
            last4 = digits[-4:] if len(digits) >= 4 else digits
            order_data["customerName"] = f"Order #{last4}"

        # Parse items
        items_raw = order_data.get("items", [])
        if isinstance(items_raw, str):
            try:
                items_raw = json.loads(items_raw)
            except Exception:
                items_raw = []

        # ARCHITECTURE: Two pricing paths
        # Path A (Redis/CF): prices are already correct from CF KB — trust them
        # Path B (transcript): Claude now returns correct prices — trust them too
        # _validate_and_fix_prices fuzzy matcher is RETIRED — it caused more bugs than it fixed
        order_source = order_data.get("source", "redis")
        validated_items = items_raw
        validated_total = sum(float(i.get("price", 0)) * i.get("quantity", 1) for i in items_raw)
        validated_total = round(validated_total, 2)
        logger.info(f"Order source: {order_source}, items: {len(validated_items)}, total: ${validated_total}")
        order_data["items"] = validated_items
        order_data["total"] = str(validated_total)

        # Submit to miaojieai.com
        logger.info(f"Submitting order: storeId={order_data.get('storeId', STORE_ID)}, name={order_data.get('customerName','')}, phone={order_data.get('customerPhone','')[:6]}..., items={len(validated_items)}")
        order_payload = {
            "storeId": order_data.get("storeId", STORE_ID),
            "customerName": order_data.get("customerName", ""),
            "customerPhone": order_data.get("customerPhone", from_number),
            "items": validated_items,
            "total": str(validated_total),
            "currency": order_data.get("currency", "USD"),
            "paymentMethod": order_data.get("paymentMethod", "online"),
            "notes": order_data.get("notes", ""),
        }

        # Submit with retry: attempt once, if it fails retry once more
        order_submitted = False
        last_status_code = 0
        last_result = {}
        last_error = ""
        for attempt in range(2):
            try:
                last_status_code, last_result = await _api_post("/api/orders", order_payload)
                if last_status_code in (200, 201):
                    real_order = last_result.get("order", last_result)
                    order_id = real_order.get("id", "")
                    logger.info(f"Order submitted to miaojieai: {order_id} (attempt {attempt + 1})")
                    order_submitted = True
                    break
                else:
                    logger.error(f"Order submission failed (attempt {attempt + 1}): {last_status_code} — {json.dumps(last_result)[:300]}")
                    if attempt == 0:
                        await asyncio.sleep(1)  # brief pause before retry
            except Exception as e:
                last_error = str(e)
                logger.error(f"Order submission error (attempt {attempt + 1}): {e}")
                if attempt == 0:
                    await asyncio.sleep(1)

        if not order_submitted:
            # Both attempts failed — send Telegram alert with FULL order details
            # so the restaurant can manually enter the order
            items_detail = []
            for item in validated_items:
                name = item.get("name", "?") if isinstance(item, dict) else str(item)
                qty = item.get("quantity", 1) if isinstance(item, dict) else 1
                price = float(item.get("price", 0)) if isinstance(item, dict) else 0
                items_detail.append(f"  {qty}x {name}  ${price * qty:.2f}")
            items_text = "\n".join(items_detail) if items_detail else "(no items)"
            cp_alert = from_number or order_data.get("customerPhone", "unknown")
            error_detail = f"{last_status_code} — {json.dumps(last_result)[:200]}" if last_status_code else last_error
            alert_msg = (
                f"<b>ORDER SUBMISSION FAILED — Meima</b>\n"
                f"<b>MANUAL ENTRY REQUIRED</b>\n\n"
                f"Call ID: {call_id[:20] if call_id else 'unknown'}\n"
                f"Phone: {cp_alert}\n"
                f"Customer: {order_data.get('customerName', '')}\n\n"
                f"Items:\n{items_text}\n\n"
                f"<b>Total: ${validated_total:.2f}</b>\n"
                f"Notes: {order_data.get('notes', '')}\n\n"
                f"API error: {error_detail}"
            )
            await _alert(alert_msg)

        # Use validated items and total for notifications
        items = validated_items
        total = validated_total

        # Format customer phone for display
        cp = from_number or order_data.get("customerPhone", "")
        cp_display = cp
        digits = cp.replace("+", "").replace("-", "").replace(" ", "")
        if digits.startswith("1") and len(digits) == 11:
            digits = digits[1:]
        if len(digits) == 10:
            cp_display = f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"

        now = datetime.now(TZ)
        date_str = now.strftime("%b %d, %Y")  # Mar 23, 2026
        time_str = now.strftime("%I:%M %p")    # 03:15 PM
        datetime_str = f"{date_str} {time_str}" # Mar 23, 2026 03:15 PM

        # Helper: format item lines with toppings on separate rows
        def _fmt_items(items_list, show_price=False):
            lines = []
            for item in items_list:
                name = item.get("name", "?") if isinstance(item, dict) else str(item)
                qty = item.get("quantity", 1) if isinstance(item, dict) else 1
                price = float(item.get("price", 0)) if isinstance(item, dict) else 0
                base, extras = _split_item_name(name)
                price_part = f"  ${price * qty:.2f}" if show_price and price > 0 else ""
                lines.append(f"  {qty}x {base}{price_part}")
                for extra in extras:
                    lines.append(f"    + {extra}")
            return lines

        # Telegram notification
        tg_lines = [f"<b>🍜 NEW ORDER — Meima</b>"]
        tg_lines.append(f"Date: {datetime_str}")
        if cp_display:
            tg_lines.append(f"Phone: {cp_display}")
        tg_lines.append("")
        tg_lines.extend(_fmt_items(items, show_price=True))
        tg_lines.append("")
        if total > 0:
            tg_lines.append(f"<b>Total: ${total:.2f}</b>")
        tg_lines.append("Pickup: ASAP (10-30 min)")
        await _alert("\n".join(tg_lines))

        # Boss SMS — includes date, customer phone, item details
        sms_lines = [f"Meima ORDER"]
        sms_lines.append(f"{datetime_str}")
        if cp_display:
            sms_lines.append(f"Customer: {cp_display}")
        for item in items:
            name = item.get("name", "?") if isinstance(item, dict) else str(item)
            qty = item.get("quantity", 1) if isinstance(item, dict) else 1
            base, extras = _split_item_name(name)
            sms_lines.append(f"- {qty}x {base}")
            for extra in extras:
                sms_lines.append(f"  + {extra}")
        if total > 0:
            sms_lines.append(f"Total: ${total:.2f}")
        sms_lines.append("Pickup: ASAP")
        await _send_sms(BOSS_PHONE, "\n".join(sms_lines))

        # Customer SMS — includes date, items, address
        if from_number and "{{" not in from_number:
            cust_lines = [f"Meima Restaurant"]
            cust_lines.append(f"Order placed: {datetime_str}")
            cust_lines.append("")
            for item in items:
                name = item.get("name", "?") if isinstance(item, dict) else str(item)
                qty = item.get("quantity", 1) if isinstance(item, dict) else 1
                price = float(item.get("price", 0)) if isinstance(item, dict) else 0
                base, extras = _split_item_name(name)
                price_part = f" ${price * qty:.2f}" if price > 0 else ""
                cust_lines.append(f"- {qty}x {base}{price_part}")
                for extra in extras:
                    cust_lines.append(f"  + {extra}")
            cust_lines.append(f"\nTotal: ${total:.2f}")
            cust_lines.append(f"Pickup: ~10-30 min")
            cust_lines.append(RESTAURANT_ADDRESS_SHORT)
            cust_lines.append(f"Questions? Call {RESTAURANT_PHONE}")
            await _send_sms(from_number, "\n".join(cust_lines))

        # Print receipt — skip if already printed by /notify/order during the call
        already_printed = False
        if _redis_client and from_number:
            phone_clean = from_number.replace("+", "").replace("-", "").replace(" ", "")
            already_printed = _redis_client.get(f"meima:already_printed:{phone_clean}")
            if already_printed:
                logger.info(f"Skipping print — already printed by /notify/order")
        if not already_printed:
            phone_last4 = from_number[-4:] if from_number and len(from_number) >= 4 else ""
            await _print_receipt(items, total, "ASAP", phone_last4, from_number)

    else:
        # No pending order — just send call summary to Telegram
        now_str = datetime.now(TZ).strftime("%I:%M %p")
        phone_display = from_number if from_number else "unknown"
        tg_msg = f"<b>CALL ENDED — Meima</b>\nFrom: {phone_display}\nDuration: {duration}s\nDisconnect: {disconnect}"
        if summary:
            tg_msg += f"\n\n{summary[:300]}"
        await _alert(tg_msg)

    # ── Auto Quality Monitor ──────────────────────────────────────────────
    # Analyze every call for issues and send a quality report to Telegram.
    asyncio.create_task(_monitor_call_quality(call_id, call, from_number, duration, disconnect, order_data))

    return {"status": "ok"}


async def _monitor_call_quality(call_id: str, call: dict, from_number: str, duration: int, disconnect: str, order_data: dict | None):
    """Auto-analyze call quality and send Telegram report for every call."""
    try:
        # Fetch full call data from Retell (post-call body may not have everything)
        full_call = None
        if call_id and RETELL_API_KEY:
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(
                        f"https://api.retellai.com/v2/get-call/{call_id}",
                        headers={"Authorization": f"Bearer {RETELL_API_KEY}"},
                        timeout=aiohttp.ClientTimeout(total=10),
                    ) as resp:
                        if resp.status == 200:
                            full_call = await resp.json()
            except Exception:
                pass

        if not full_call:
            full_call = call

        transcript_obj = full_call.get("transcript_object", [])
        tool_calls = full_call.get("transcript_with_tool_calls", [])
        call_analysis = full_call.get("call_analysis", {})
        if not isinstance(call_analysis, dict):
            call_analysis = {}

        summary = call_analysis.get("call_summary", "")
        sentiment = call_analysis.get("user_sentiment", "")
        successful = call_analysis.get("call_successful", None)

        issues = []
        warnings = []
        info = []

        # 1. Check for known anti-patterns in agent responses
        agent_texts = [t.get("content", "") for t in transcript_obj if t.get("role") == "agent"]
        agent_full = " ".join(agent_texts).lower()

        if "which base" in agent_full and "ramen" in agent_full:
            issues.append("Asked 'base' for ramen (only poke has bases)")
        if "regular or large" in agent_full and ("bubble tea" in agent_full or "boba" in agent_full):
            issues.append("Asked 'size' for bubble tea (no sizes)")
        if "order confirmed by customer" in agent_full:
            issues.append("Spoke 'Order confirmed by customer' aloud")
        if "i'm not finding" in agent_full or "i can't find" in agent_full:
            warnings.append("Said 'I'm not finding that' instead of using tool")
        if "absolutely" in agent_full or "certainly" in agent_full or "i'd be happy to" in agent_full:
            warnings.append("Used forbidden filler words")
        if agent_full.count("?") > 8:
            warnings.append(f"Too many questions ({agent_full.count('?')})")

        # 2. Check tool call results for errors
        tool_results = []
        for t in tool_calls:
            if t.get("role") == "tool_call_invocation":
                tool_results.append({"name": t.get("name", "?"), "args": t.get("arguments", {})})
            elif t.get("role") == "tool_call_result" and tool_results:
                tool_results[-1]["result"] = t.get("content", "")

        for tr in tool_results:
            name = tr.get("name", "")
            result = tr.get("result", "")
            if name == "validate_order":
                if "ORDER HAS ISSUES" in result:
                    warnings.append(f"validate_order had issues: {result[:100]}")
                if "NOT FOUND" in result:
                    issues.append(f"Item NOT FOUND in validate_order")
                if "MISSING REQUIRED CHOICE" in result:
                    warnings.append(f"Missing required choice in validate_order")
            if name == "place_order":
                issues.append("place_order was called (should be removed!)")
            if name == "resolve_menu_item" and "NO_MATCH" in result:
                warnings.append(f"resolve_menu_item NO_MATCH: {tr.get('args',{}).get('user_text','?')}")

        # 3. Check order data
        if order_data:
            items = order_data.get("items", [])
            total = float(order_data.get("total", 0) or 0)
            if total == 0 and items:
                issues.append(f"Order total is $0 but has {len(items)} items")
            for item in items:
                if isinstance(item, dict):
                    price = float(item.get("price", 0) or 0)
                    if price == 0:
                        warnings.append(f"Item '{item.get('name','?')}' has $0 price")

        # 4. Call-level checks
        if duration > 180:
            warnings.append(f"Long call: {duration}s (>3min)")
        if duration < 5 and disconnect == "user_hangup":
            info.append("Very short call — customer hung up immediately")
        if sentiment == "Negative":
            issues.append(f"Customer sentiment: NEGATIVE")
        if successful is False:
            issues.append("Retell marked call as unsuccessful")

        # 5. Build report
        phone_display = from_number[-4:] if from_number and len(from_number) >= 4 else "?"
        has_order = "Yes" if order_data else "No"

        # Determine overall status
        if issues:
            status_icon = "🔴"
            status_text = "ISSUES FOUND"
        elif warnings:
            status_icon = "🟡"
            status_text = "WARNINGS"
        else:
            status_icon = "🟢"
            status_text = "OK"

        lines = [f"{status_icon} <b>CALL MONITOR — Meima</b>"]
        lines.append(f"Phone: ***{phone_display} | {duration}s | {disconnect}")
        lines.append(f"Order: {has_order} | Sentiment: {sentiment or '?'}")

        if issues:
            lines.append("")
            lines.append("<b>🔴 Issues:</b>")
            for i in issues:
                lines.append(f"  • {i}")

        if warnings:
            lines.append("")
            lines.append("<b>🟡 Warnings:</b>")
            for w in warnings:
                lines.append(f"  • {w[:120]}")

        if summary:
            lines.append("")
            lines.append(f"Summary: {summary[:200]}")

        # Only send if there are issues/warnings, or it's an order call
        if issues or warnings or order_data:
            await _alert("\n".join(lines))
            logger.info(f"Call monitor: {status_icon} {call_id[:12]} — {len(issues)} issues, {len(warnings)} warnings")
        else:
            logger.info(f"Call monitor: 🟢 {call_id[:12]} — clean, no alert sent")

    except Exception as e:
        logger.error(f"Call monitor error: {e}")


# ─── Daily Metrics Digest ─────────────────────────────────────────────────

@app.get("/metrics/daily")
async def daily_metrics_digest():
    """Pull last 24h calls from Retell, aggregate stats, send Telegram日报."""
    report = await _build_daily_digest()
    return {"status": "ok", "report": report}


async def _build_daily_digest():
    """Aggregate call metrics for the last 24h and send to Telegram."""
    if not RETELL_API_KEY:
        return "No RETELL_API_KEY"

    try:
        # Fetch recent calls (Retell returns newest first)
        async with aiohttp.ClientSession() as session:
            async with session.post(
                "https://api.retellai.com/v2/list-calls",
                headers={"Authorization": f"Bearer {RETELL_API_KEY}", "Content-Type": "application/json"},
                json={"sort_order": "descending", "limit": 100},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                if resp.status != 200:
                    return f"Retell API error: {resp.status}"
                calls = await resp.json()

        if not calls:
            return "No calls found"

        # Filter to last 24h
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(hours=24)
        recent = []
        for c in calls:
            ts = c.get("start_timestamp")
            if ts:
                call_time = datetime.fromtimestamp(ts / 1000, tz=timezone.utc)
                if call_time >= cutoff:
                    recent.append(c)

        if not recent:
            logger.info("Daily digest: no calls in last 24h")
            return "No calls in last 24h"

        # ── Aggregate metrics ────────────────────────────────────────────
        total = len(recent)
        durations = [c.get("duration_ms", 0) / 1000 for c in recent if c.get("duration_ms")]
        avg_duration = sum(durations) / len(durations) if durations else 0

        # Disconnect reasons
        agent_hangup = sum(1 for c in recent if c.get("disconnection_reason") == "agent_hangup")
        user_hangup = sum(1 for c in recent if c.get("disconnection_reason") == "user_hangup")

        # Call analysis
        successful = 0
        unsuccessful = 0
        sentiments = {"Positive": 0, "Neutral": 0, "Negative": 0}
        orders = 0

        for c in recent:
            ca = c.get("call_analysis", {})
            if not isinstance(ca, dict):
                ca = {}
            if ca.get("call_successful") is True:
                successful += 1
            elif ca.get("call_successful") is False:
                unsuccessful += 1
            s = ca.get("user_sentiment", "")
            if s in sentiments:
                sentiments[s] += 1

        # Check how many had orders (look for validate_order in tool calls)
        for c in recent:
            twtc = c.get("transcript_with_tool_calls", [])
            for t in twtc:
                if t.get("role") == "tool_call_invocation" and t.get("name") == "validate_order":
                    orders += 1
                    break

        # Issue detection across all calls
        stt_misses = 0
        validate_issues = 0
        concept_leaks = 0
        for c in recent:
            agent_text = " ".join(
                t.get("content", "") for t in c.get("transcript_object", [])
                if t.get("role") == "agent"
            ).lower()
            if "which base" in agent_text and "ramen" in agent_text:
                concept_leaks += 1
            if ("regular or large" in agent_text or "what size" in agent_text) and "boba" in agent_text:
                concept_leaks += 1

            for t in c.get("transcript_with_tool_calls", []):
                if t.get("role") == "tool_call_result":
                    content = t.get("content", "")
                    if "NO_MATCH" in content:
                        stt_misses += 1
                    if "ORDER HAS ISSUES" in content:
                        validate_issues += 1

        # Short calls (< 10s, likely failures)
        short_calls = sum(1 for d in durations if d < 10)

        # ── Build report ─────────────────────────────────────────────────
        success_rate = (successful / total * 100) if total > 0 else 0
        order_rate = (orders / total * 100) if total > 0 else 0

        now_ct = datetime.now(TZ)
        date_str = now_ct.strftime("%b %d, %Y")

        lines = [
            f"<b>📊 Meima 日报 — {date_str}</b>",
            "",
            f"<b>通话量:</b> {total} 通",
            f"<b>成功率:</b> {successful}/{total} ({success_rate:.0f}%)",
            f"<b>订单数:</b> {orders} ({order_rate:.0f}% 转化)",
            f"<b>平均时长:</b> {avg_duration:.0f}s",
            f"<b>挂断:</b> Agent {agent_hangup} | 客户 {user_hangup}",
            "",
            f"<b>客户情绪:</b>",
            f"  😊 {sentiments['Positive']}  😐 {sentiments['Neutral']}  😠 {sentiments['Negative']}",
            "",
        ]

        # Issues section
        issue_count = stt_misses + validate_issues + concept_leaks + short_calls
        if issue_count > 0:
            lines.append(f"<b>⚠️ 问题 ({issue_count}):</b>")
            if stt_misses:
                lines.append(f"  • STT NO_MATCH: {stt_misses}次")
            if validate_issues:
                lines.append(f"  • 订单验证失败: {validate_issues}次")
            if concept_leaks:
                lines.append(f"  • 概念泄露: {concept_leaks}次")
            if short_calls:
                lines.append(f"  • 极短通话(<10s): {short_calls}次")
        else:
            lines.append("✅ 无异常")

        # SLO tracking
        lines.append("")
        lines.append("<b>SLO 状态:</b>")
        slo_success = success_rate >= 80
        slo_duration = avg_duration <= 120
        slo_sentiment = sentiments["Negative"] <= total * 0.1
        lines.append(f"  {'✅' if slo_success else '🔴'} 成功率 ≥80%: {success_rate:.0f}%")
        lines.append(f"  {'✅' if slo_duration else '🔴'} 平均时长 ≤2min: {avg_duration:.0f}s")
        lines.append(f"  {'✅' if slo_sentiment else '🔴'} 差评率 ≤10%: {sentiments['Negative']}/{total}")

        report = "\n".join(lines)
        await _alert(report)
        logger.info(f"Daily digest sent: {total} calls, {success_rate:.0f}% success")
        return report

    except Exception as e:
        logger.error(f"Daily digest error: {e}")
        return f"Error: {e}"


# ─── Auto-schedule daily digest at server startup ─────────────────────────

async def _daily_digest_scheduler():
    """Run daily digest every 24h, first run at next 9AM CT."""
    await asyncio.sleep(5)  # let server fully start
    while True:
        try:
            now = datetime.now(TZ)
            # Next 9AM CT
            target = now.replace(hour=9, minute=0, second=0, microsecond=0)
            if now >= target:
                target += timedelta(days=1)
            wait = (target - now).total_seconds()
            logger.info(f"Daily digest scheduled in {wait/3600:.1f}h (next: {target.strftime('%Y-%m-%d %H:%M %Z')})")
            await asyncio.sleep(wait)
            await _build_daily_digest()
        except Exception as e:
            logger.error(f"Daily digest scheduler error: {e}")
            await asyncio.sleep(3600)  # retry in 1h on error


@app.on_event("startup")
async def start_daily_digest():
    asyncio.create_task(_daily_digest_scheduler())
