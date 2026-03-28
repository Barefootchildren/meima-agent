#!/usr/bin/env python3
"""
Meima Restaurant AI Agent - safe automated checks.

Run:
    python retell/meima/check_meima.py

Safe defaults:
- local/server checks can run without Retell credentials
- Retell prompt/agent/tool checks run only when RETELL_API_KEY and RETELL_AGENT_ID are set
- destructive post-call testing is skipped unless ALL THREE
  MEIMA_CHECK_ALLOW_DESTRUCTIVE=true
  MEIMA_CHECK_RUN_POST_CALL=true
  MEIMA_CHECK_ACK_REAL_ORDER_RISK=true
"""

from __future__ import annotations

import os
import re
import sys
from typing import Any
from uuid import uuid4

import requests


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


API_KEY = os.environ.get("RETELL_API_KEY", "").strip()
AGENT_ID = os.environ.get("RETELL_AGENT_ID", "").strip()
LLM_ID = os.environ.get("RETELL_LLM_ID", "").strip()
SERVER = os.environ.get("MEIMA_SERVER_URL", "http://localhost:8000").strip().rstrip("/")
TIMEOUT = int(os.environ.get("MEIMA_CHECK_TIMEOUT", "10"))
ACK_REAL_ORDER_RISK = env_bool("MEIMA_CHECK_ACK_REAL_ORDER_RISK", False)
RUN_POST_CALL = (
    env_bool("MEIMA_CHECK_ALLOW_DESTRUCTIVE", False)
    and env_bool("MEIMA_CHECK_RUN_POST_CALL", False)
    and ACK_REAL_ORDER_RISK
)

HEADERS = {"Authorization": f"Bearer {API_KEY}"} if API_KEY else {}

passed = 0
failed = 0
skipped = 0
errors: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    global passed, failed
    if ok:
        passed += 1
        print(f"  OK {name}")
    else:
        failed += 1
        msg = f"{name}: {detail}" if detail else name
        errors.append(msg)
        print(f"  FAIL {name} - {detail}")


def skip(name: str, detail: str = "") -> None:
    global skipped
    skipped += 1
    extra = f" ({detail})" if detail else ""
    print(f"  SKIP {name}{extra}")


def section(title: str) -> None:
    print(f"\n[{title}]")


def fetch_json(url: str, headers: dict[str, str] | None = None, timeout: int = TIMEOUT) -> dict[str, Any]:
    response = requests.get(url, headers=headers, timeout=timeout)
    response.raise_for_status()
    return response.json()


def post_text(url: str, payload: dict[str, Any], timeout: int = TIMEOUT) -> str:
    response = requests.post(url, json=payload, timeout=timeout)
    response.raise_for_status()
    return response.text


def make_call_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:10]}"


def extract_subtotal(text: str) -> float | None:
    match = re.search(r"Subtotal: \$(\d+\.\d{2})", text)
    return float(match.group(1)) if match else None


def resolve_llm_id(agent: dict[str, Any], explicit_llm_id: str) -> str:
    if explicit_llm_id:
        return explicit_llm_id

    candidates = [
        agent.get("llm_id"),
        agent.get("retell_llm_id"),
    ]

    response_engine = agent.get("response_engine", {})
    if isinstance(response_engine, dict):
        candidates.extend(
            [
                response_engine.get("llm_id"),
                response_engine.get("retell_llm_id"),
                response_engine.get("model_id"),
            ]
        )

    for value in candidates:
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def prompt_has_any(prompt: str, needles: list[str]) -> bool:
    prompt_lower = prompt.lower()
    return any(needle.lower() in prompt_lower for needle in needles)


def prompt_has_all(prompt: str, needles: list[str]) -> bool:
    prompt_lower = prompt.lower()
    return all(needle.lower() in prompt_lower for needle in needles)


def prompt_has_groups(prompt: str, groups: list[list[str]]) -> bool:
    prompt_lower = prompt.lower()
    return all(any(term.lower() in prompt_lower for term in group) for group in groups)


print("=" * 60)
print("Meima Restaurant AI Agent - safe check")
print("=" * 60)
print(f"SERVER={SERVER}")
print(f"RETELL_AGENT_ID={'set' if AGENT_ID else 'missing'}")
print(f"RETELL_LLM_ID={'set' if LLM_ID else 'missing'}")
print(f"RETELL_API_KEY={'set' if API_KEY else 'missing'}")
print(f"RUN_POST_CALL={RUN_POST_CALL}")
print(f"ACK_REAL_ORDER_RISK={ACK_REAL_ORDER_RISK}")
server_ready = False


section("Step 1 - Server Health")
try:
    health = fetch_json(f"{SERVER}/health")
    check("Server status", health.get("status") == "ok", str(health))
    check("Redis", health.get("redis") is True, str(health.get("redis")))
    server_ready = health.get("status") == "ok"
except Exception as exc:
    check("Server reachable", False, str(exc))


section("Step 2 - Menu Pricing")
price_tests = [
    ("LS1 mixed vegetables lunch", "1 LS1 wonton soup steamed white rice", 9.25),
    ("LS5 beef with broccoli lunch", "1 LS5 wonton soup pork fried rice", 9.75),
    ("LS13 sesame chicken white meat", "1 LS13 wonton soup steamed white rice white meat", 10.55),
    ("LS24 roast duck lunch", "1 LS24 wonton soup", 11.25),
    ("N3 chow fun chicken", "1 N3 chicken", 11.75),
    ("N5 lo mein beef large", "1 N5 beef large", 11.95),
    ("N7 pad thai shrimp", "1 N7 shrimp", 12.95),
    ("R1 house special fried rice small", "1 R1 small", 7.95),
    ("R1 house special fried rice large", "1 R1 large", 11.95),
    ("R4 fried rice roast pork small", "1 R4 roast pork small", 7.75),
    ("R5 fried rice shrimp small", "1 R5 shrimp small", 7.95),
    ("SP3 mango chicken", "1 SP3 chicken", 13.95),
    ("SP3 mango shrimp", "1 SP3 shrimp", 18.95),
    ("SP7 meemah triple delight", "1 SP7", 15.95),
    ("FI1 salmon fillet", "1 FI1", 19.75),
    ("V5 eggplant garlic sauce", "1 V5", 13.75),
]

if not server_ready:
    skip("Menu pricing", "Server health failed, skipped endpoint checks")
else:
    for desc, summary, expected in price_tests:
        try:
            text = post_text(
                f"{SERVER}/tools/validate_order",
                {"call_id": make_call_id("price"), "args": {"order_summary": summary}},
            )
            subtotal = extract_subtotal(text)
            ok = "ORDER VALID" in text and subtotal is not None and abs(subtotal - expected) < 0.02
            detail = text if subtotal is None else f"${subtotal:.2f} vs ${expected:.2f}"
            check(desc, ok, "" if ok else detail)
        except Exception as exc:
            check(desc, False, str(exc))


section("Step 3 - VOCAB / STT")
vocab_tests = [
    ("spoken LS24 code", {"user_text": "ell ess twenty four", "context": "menu"}, "roast duck over rice"),
    ("white meet choice", {"user_text": "white meet", "context": "meat_type", "options": "regular,white meat"}, "white meat"),
    ("may fun alias", {"user_text": "may fun", "context": "menu"}, "mei fun"),
    ("fried rise alias", {"user_text": "fried rise", "context": "menu"}, "fried rice"),
    ("general tso alias", {"user_text": "general tso", "context": "menu"}, "general tso"),
    ("spoken SP3 code", {"user_text": "ess pee three", "context": "menu"}, "mango chicken or mango shrimp"),
]

if not server_ready:
    skip("VOCAB / STT", "Server health failed, skipped endpoint checks")
else:
    for desc, payload, expected in vocab_tests:
        try:
            text = post_text(f"{SERVER}/tools/resolve_menu_item", {"args": payload})
            ok = expected.lower() in text.lower()
            check(desc, ok, "" if ok else text[:160])
        except Exception as exc:
            check(desc, False, str(exc))


section("Step 4 - Multi-item Orders")
multi_tests = [
    ("lunch special + noodle", "1 LS5 wonton soup pork fried rice, 1 N3 chicken", 21.50),
    ("rice + vegetable", "1 R1 large, 1 V1", 23.90),
    ("special + fish", "1 SP3 chicken, 1 FI1", 33.70),
]

if not server_ready:
    skip("Multi-item orders", "Server health failed, skipped endpoint checks")
else:
    for desc, summary, expected in multi_tests:
        try:
            text = post_text(
                f"{SERVER}/tools/validate_order",
                {"call_id": make_call_id("multi"), "args": {"order_summary": summary}},
            )
            subtotal = extract_subtotal(text)
            ok = "ORDER VALID" in text and subtotal is not None and abs(subtotal - expected) < 0.02
            detail = text if subtotal is None else f"${subtotal:.2f} vs ${expected:.2f}"
            check(desc, ok, "" if ok else detail)
        except Exception as exc:
            check(desc, False, str(exc))


section("Step 4B - Full Order Parser")
parse_tests = [
    (
        "parser catches missing lunch choices",
        "1 LS13",
        ["PARSED ORDER:", "MISSING REQUIRED:", "ASK CUSTOMER:"],
    ),
    (
        "parser accepts complete mixed order",
        "1 LS24 wonton soup, 1 SP3 chicken",
        ["PARSED ORDER:", "ALL REQUIRED CHOICES PRESENT"],
    ),
]

if not server_ready:
    skip("Full order parser", "Server health failed, skipped endpoint checks")
else:
    for desc, sentence, expected_parts in parse_tests:
        try:
            text = post_text(f"{SERVER}/tools/parse_full_order", {"args": {"sentence": sentence}})
            ok = all(part in text for part in expected_parts)
            check(desc, ok, "" if ok else text[:240])
        except Exception as exc:
            check(desc, False, str(exc))


retell_ready = bool(API_KEY and AGENT_ID)
agent: dict[str, Any] | None = None
resolved_llm_id = ""

if retell_ready:
    try:
        agent = fetch_json(f"https://api.retellai.com/get-agent/{AGENT_ID}", headers=HEADERS)
        resolved_llm_id = resolve_llm_id(agent, LLM_ID)
    except Exception as exc:
        check("Agent fetch", False, str(exc))
        retell_ready = False


section("Step 5 - Prompt Rules")
if not retell_ready:
    skip("Prompt rules", "Set RETELL_API_KEY and RETELL_AGENT_ID to enable")
elif not resolved_llm_id:
    skip("Prompt rules", "RETELL_LLM_ID missing and not derivable from agent")
else:
    try:
        llm = fetch_json(f"https://api.retellai.com/get-retell-llm/{resolved_llm_id}", headers=HEADERS)
        prompt = llm.get("general_prompt", "")

        rules = [
            ("restaurant name", prompt_has_any(prompt, ["Meima Restaurant", "Meima"])),
            ("pickup only", prompt_has_any(prompt, ["pickup only"])),
            ("monday closed", prompt_has_any(prompt, ["monday closed", "closed on mondays"])),
            (
                "tue-thu hours",
                prompt_has_groups(
                    prompt,
                    [["tuesday"], ["thursday"], ["11:00", "11 am", "11:00 am"], ["9:30", "9:30 pm", "9 30"]],
                ),
            ),
            (
                "fri-sat hours",
                prompt_has_groups(
                    prompt,
                    [["friday"], ["saturday"], ["11:00", "11 am", "11:00 am"], ["10:30", "10:30 pm", "10 30"]],
                ),
            ),
            (
                "sunday noon hours",
                prompt_has_groups(
                    prompt,
                    [["sunday"], ["12:00", "12 pm", "12 noon"], ["9:00", "9 pm", "9:00 pm"]],
                ),
            ),
            ("lunch special hours", prompt_has_all(prompt, ["11:30", "3:30"])),
            ("seasonal fish rule", prompt_has_any(prompt, ["seasonal whole fish", "seasonal price"])),
            ("do not ask customer name", prompt_has_any(prompt, ["do not ask for the customer's name", "do not ask for customer name"])),
            ("phone as order identity", prompt_has_any(prompt, ["phone number as the order identity", "use the phone number as the order identity"])),
            ("lunch soup choice", prompt_has_all(prompt, ["wonton soup", "hot and sour soup"])),
            ("lunch rice choice", prompt_has_all(prompt, ["pork fried rice", "steamed white rice"])),
            ("n5 size choice", prompt_has_any(prompt, ["small or large", "size"])),
            ("sp3 protein choice", prompt_has_any(prompt, ["chicken or shrimp"])),
            ("transfer call mentioned", prompt_has_any(prompt, ["transfer_call"])),
            ("reservation mentioned", prompt_has_any(prompt, ["make_reservation"])),
            ("end call mentioned", prompt_has_any(prompt, ["end_call"])),
            (
                "no live place_order instruction",
                ("place_order" not in prompt.lower())
                or prompt_has_any(prompt, ["do not call place_order", "never call place_order"]),
            ),
        ]

        for name, ok in rules:
            check(name, ok)
    except Exception as exc:
        check("Prompt fetch", False, str(exc))


section("Step 6 - Agent / Tool Config")
if not retell_ready:
    skip("Agent config", "Set RETELL_API_KEY and RETELL_AGENT_ID to enable")
else:
    try:
        assert agent is not None
        check("stt_mode accurate", agent.get("stt_mode") == "accurate", str(agent.get("stt_mode")))
        check(
            "denoising on",
            agent.get("denoising_mode") in ("noise-cancellation", "auto", "noise_cancellation"),
            str(agent.get("denoising_mode")),
        )
        check("webhook_url set", bool(agent.get("webhook_url")), str(agent.get("webhook_url")))
        check("dtmf enabled", agent.get("allow_user_dtmf") is True, str(agent.get("allow_user_dtmf")))

        if not resolved_llm_id:
            skip("LLM tools", "RETELL_LLM_ID missing and not derivable from agent")
        else:
            llm = fetch_json(f"https://api.retellai.com/get-retell-llm/{resolved_llm_id}", headers=HEADERS)
            tools = [tool["name"] for tool in llm.get("general_tools", [])]
            expected_tools = [
                "resolve_menu_item",
                "parse_full_order",
                "validate_order",
                "make_reservation",
                "transfer_call",
                "init_sms_order",
                "end_call",
            ]
            tool_set = set(tools)
            expected_tool_set = set(expected_tools)
            for tool_name in expected_tools:
                check(f"Tool: {tool_name}", tool_name in tools, ",".join(tools))
            unexpected_tools = sorted(tool_set - expected_tool_set)
            check("No unexpected tools", not unexpected_tools, ",".join(unexpected_tools))
            check("No place_order", "place_order" not in tools, ",".join(tools))
            check("No notify_order", "notify_order" not in tools, ",".join(tools))
    except Exception as exc:
        check("Agent config fetch", False, str(exc))


section("Step 7 - E2E Safety")
smoke_call_id = make_call_id("e2e")
if not server_ready:
    skip("validate_order smoke", "Server health failed, skipped endpoint checks")
elif RUN_POST_CALL:
    try:
        smoke = post_text(
            f"{SERVER}/tools/validate_order",
            {"call_id": smoke_call_id, "args": {"order_summary": "1 LS1 wonton soup steamed white rice"}},
        )
        check("validate_order smoke", "ORDER VALID" in smoke, smoke[:200])

        response = requests.post(
            f"{SERVER}/retell/post-call",
            json={
                "call_id": smoke_call_id,
                "call": {
                    "call_id": smoke_call_id,
                    "transcript": "Check only. Do not fulfill.",
                    "from_number": "+10000000000",
                    "to_number": os.environ.get("TWILIO_MEIMA_NUMBER", "+10000000000"),
                    "duration_ms": 30000,
                    "disconnection_reason": "agent_hangup",
                },
                "call_analysis": {"call_summary": "Check only. Do not fulfill."},
            },
            timeout=max(TIMEOUT, 15),
        )
        check("post-call webhook", response.status_code in (200, 201), str(response.status_code))
    except Exception as exc:
        check("E2E destructive flow", False, str(exc))
else:
    try:
        smoke = post_text(
            f"{SERVER}/tools/validate_order",
            {"call_id": smoke_call_id, "args": {"order_summary": "1 LS1 wonton soup steamed white rice"}},
        )
        check("validate_order smoke", "ORDER VALID" in smoke, smoke[:200])
    except Exception as exc:
        check("validate_order smoke", False, str(exc))
    skip(
        "post-call webhook",
        "Destructive test disabled. Set MEIMA_CHECK_ALLOW_DESTRUCTIVE=true, MEIMA_CHECK_RUN_POST_CALL=true, and MEIMA_CHECK_ACK_REAL_ORDER_RISK=true to enable.",
    )


section("Step 8 - Production Ready")
if not retell_ready:
    skip("Agent published", "Set RETELL_API_KEY and RETELL_AGENT_ID to enable")
else:
    try:
        assert agent is not None
        check("Agent published", agent.get("is_published") is True, f"is_published={agent.get('is_published')}")
    except Exception as exc:
        check("Agent published", False, str(exc))


print("\n" + "=" * 60)
total = passed + failed
print(f"Result: {passed}/{total} passed, {failed} failed, {skipped} skipped")
if errors:
    print("\nFailed items:")
    for error in errors:
        print(f"  - {error}")
print("=" * 60)

sys.exit(0 if failed == 0 else 1)
