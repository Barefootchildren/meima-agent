#!/usr/bin/env python3
"""
KiKKO Ramen AI Agent — 全面自动化检查
运行: python retell/kikko/check_agent.py

检查所有功能、价格、工具、prompt 规则、出单链路。
"""
import requests
import re
import json
import sys
import os

API_KEY = os.environ.get("RETELL_API_KEY", "")
if not API_KEY:
    print("ERROR: Set RETELL_API_KEY environment variable")
    sys.exit(1)
AGENT_ID = "agent_a1e926f6742c48b30dfbbf8eca"
LLM_ID = "llm_0d94d566df9239bf7bb71e55920d"
SERVER = "https://kikko-sms-server-production.up.railway.app"
H = {"Authorization": f"Bearer {API_KEY}"}

passed = 0
failed = 0
errors = []

def check(name, ok, detail=""):
    global passed, failed, errors
    if ok:
        passed += 1
        print(f"  ✅ {name}")
    else:
        failed += 1
        errors.append(f"{name}: {detail}")
        print(f"  ❌ {name} — {detail}")

# ═══════════════════════════════════════════════════════════════════
print("=" * 60)
print("KiKKO Ramen AI Agent — 全面检查")
print("=" * 60)

# ─── Step 1: Server Health ─────────────────────────────────────
print("\n[Step 1] Server Health")
try:
    r = requests.get(f"{SERVER}/health", timeout=10).json()
    check("Server status", r.get("status") == "ok", r.get("status"))
    check("Redis", r.get("redis") == True, str(r.get("redis")))
except Exception as e:
    check("Server reachable", False, str(e))

# ─── Step 2: 菜单价格验证 ──────────────────────────────────────
print("\n[Step 2] 菜单价格验证")
price_tests = [
    ("R1 tonkotsu", "1 R1", 13.95),
    ("R5 kikko special", "1 R5", 15.95),
    ("D1 teriyaki chicken white rice", "1 D1 white rice", 17.95),
    ("D6 chicken katsu fried rice", "1 D6 fried rice", 17.20),
    ("D11 unagi don white rice", "1 D11 white rice", 21.95),
    ("L1 lunch bento", "1 L1 miso soup white rice", 11.95),
    ("L6 beef gyudon lunch", "1 L6 miso soup white rice", 12.95),
    ("A6 gyoza pan fried", "1 A6 pan fried", 7.95),
    ("A13 katsu chicken", "1 A13 chicken", 7.95),
    ("BT9 strawberry with boba", "1 BT9 with boba", 5.95),
    ("BT10 thai tea no boba", "1 BT10 without boba", 4.95),
    ("BT11 avocado tea", "1 BT11 with boba", 5.95),
    ("DT1 fried ice cream", "1 DT1 chocolate", 6.95),
    ("F1 chicken fried rice", "1 F1", 11.95),
    ("K1 chicken nugget", "1 K1", 6.95),
    ("PK2 large poke 3 scoops", "1 large poke bowl sushi rice tofu x3 eel sauce", 15.95),
    ("PK2 large poke extra scoop", "1 large poke bowl sushi rice tofu x3 shrimp eel sauce", 18.90),
    ("PK2 poke with avocado", "1 large poke bowl sushi rice tofu x3 eel sauce avocado", 16.95),
]
for desc, summary, expected in price_tests:
    try:
        r = requests.post(f"{SERVER}/tools/validate_order", json={"args": {"order_summary": summary}}, timeout=10)
        m = re.search(r'Subtotal: \$(\d+\.\d{2})', r.text)
        actual = float(m.group(1)) if m else 0
        valid = "ORDER VALID" in r.text
        ok = valid and abs(actual - expected) < 0.02
        check(desc, ok, f"${actual} vs ${expected}" if not ok else "")
    except Exception as e:
        check(desc, False, str(e))

# ─── Step 3: VOCAB 验证 ────────────────────────────────────────
print("\n[Step 3] VOCAB (STT 纠错)")
vocab_tests = [
    ("sous vide → sushi rice", "sous vide", "base", "sushi rice"),
    ("yo sauce → yummy sauce", "yo sauce", "sauce", "yummy sauce"),
    ("characters → cucumber", "characters", "mixin", "cucumber"),
    ("pork bowl → poke bowl", "pork bowl", "menu", "poke bowl"),
    ("r five → kikko special", "r five", "menu", "kikko special ramen"),
    ("el ten → unagi don", "el ten", "menu", "unagi don"),
    ("strawberry boba", "strawberry boba", "menu", "bubble tea - strawberry"),
    ("ricotta → carrot", "ricotta", "mixin", "carrot"),
    ("lactose → lettuce", "lactose", "mixin", "lettuce"),
    ("three code → pineapple", "three code", "mixin", "pineapple"),
    ("d6 → chicken katsu", "d6", "menu", "chicken katsu"),
    ("bt9 → strawberry", "bt9", "menu", "bubble tea - strawberry"),
    ("f1 → chicken fried rice", "f1", "menu", "chicken fried rice"),
]
for desc, text, ctx, expected in vocab_tests:
    try:
        r = requests.post(f"{SERVER}/tools/resolve_menu_item", json={"args": {"user_text": text, "context": ctx}}, timeout=10)
        ok = expected in r.text.lower()
        check(desc, ok, r.text[:60] if not ok else "")
    except Exception as e:
        check(desc, False, str(e))

# ─── Step 4: Multi-item 订单 ───────────────────────────────────
print("\n[Step 4] Multi-item 订单")
multi_tests = [
    ("ramen + gyoza", "1 R1, 1 A6 pan fried", 21.90),
    ("dinner + boba", "1 D6 fried rice, 1 BT9 with boba", 23.15),
    ("dinner + lunch + boba", "1 D1 white rice, 1 L1 miso soup white rice, 1 BT9 with boba", 35.85),
]
for desc, summary, expected in multi_tests:
    try:
        r = requests.post(f"{SERVER}/tools/validate_order", json={"args": {"order_summary": summary}}, timeout=10)
        m = re.search(r'Subtotal: \$(\d+\.\d{2})', r.text)
        actual = float(m.group(1)) if m else 0
        ok = "ORDER VALID" in r.text and abs(actual - expected) < 0.02
        check(desc, ok, f"${actual} vs ${expected}" if not ok else "")
    except Exception as e:
        check(desc, False, str(e))

# ─── Step 5: Prompt 规则验证 ───────────────────────────────────
print("\n[Step 5] Prompt 规则 (43 条)")
try:
    llm = requests.get(f"https://api.retellai.com/get-retell-llm/{LLM_ID}", headers=H, timeout=10).json()
    prompt = llm.get("general_prompt", "")

    rules = [
        ("店名发音", "KEE-koh" in prompt),
        ("营业时间", "9:30PM" in prompt),
        ("pickup时间", "10-30" in prompt),
        ("banned words", "absolutely" in prompt and "perfect" in prompt),
        ("不问name/phone", "name or phone" in prompt),
        ("不报价格", "prices" in prompt.lower()),
        ("required choices A6", "A6 Gyoza" in prompt),
        ("required choices R3", "R3 Miso" in prompt),
        ("required choices D1-D11", "D1-D11" in prompt),
        ("required choices L1-L10", "L1-L10" in prompt),
        ("required choices BT", "BT1-BT11" in prompt or "BT1-BT10" in prompt),
        ("NO choices needed", "NO choices needed" in prompt),
        ("lunch bento 3PM", "3 PM" in prompt),
        ("ambiguous katsu", "Chicken Katsu" in prompt),
        ("spicy warning", "A2, A14" in prompt or "A2, A6, A14" in prompt),
        ("spicy tuna不是辣", "protein names" in prompt),
        ("poke regular/large", "Regular: 2 scoops" in prompt),
        ("poke 重复protein", "repeat same protein" in prompt),
        ("6 scoops ≠ 6 bowls", "NOT 6 bowls" in prompt),
        ("poke base 3选项", "sushi rice, brown rice, or salad" in prompt),
        ("extra scoop $2.95", "2.95" in prompt),
        ("poke mix-ins", "edamame" in prompt and "cucumber" in prompt),
        ("poke sauces", "spicy mayo" in prompt and "yummy sauce" in prompt),
        ("poke toppings", "masago" in prompt and "avocado" in prompt),
        ("poke crunch", "garlic crisps" in prompt),
        ("parse_full_order", "parse_full_order" in prompt),
        ("resolve_menu_item", "resolve_menu_item" in prompt),
        ("validate_order", "validate_order" in prompt),
        ("end_call", "end_call" in prompt),
        ("不调place_order", "place_order" not in prompt or "Do NOT call place_order" in prompt),
        ("确认短信", "text you a confirmation" in prompt),
        ("Does that sound right", "Does that sound right" in prompt),
        ("ORDER MEMORY", "remove" in prompt and "cancel" in prompt),
        ("payment online", "online" in prompt),
        ("STT text hint", "tax" in prompt),
        ("Listen carefully", "re-ask" in prompt.lower() or "restart" in prompt.lower()),
        ("item codes", "ITEM CODES" in prompt),
        ("validate same error twice", "Same error twice" in prompt),
        ("transfer_call", "transfer_call" in prompt),
        ("make_reservation", "make_reservation" in prompt),
        ("init_sms_order", "init_sms_order" in prompt),
    ]
    for name, ok in rules:
        check(name, ok)
except Exception as e:
    check("Prompt fetch", False, str(e))

# ─── Step 6: Agent 配置 ───────────────────────────────────────
print("\n[Step 6] Agent 配置")
try:
    agent = requests.get(f"https://api.retellai.com/get-agent/{AGENT_ID}", headers=H, timeout=10).json()
    check("stt_mode accurate", agent.get("stt_mode") == "accurate")
    check("denoising on", agent.get("denoising_mode") == "noise-cancellation")
    check("ambient coffee-shop", agent.get("ambient_sound") == "coffee-shop")
    check("keywords 100", len(agent.get("boosted_keywords", [])) == 100)
    check("webhook_url set", bool(agent.get("webhook_url")))
    check("dtmf enabled", agent.get("allow_user_dtmf") == True)
    check("responsiveness 1.0", agent.get("responsiveness") == 1)

    tools = [t["name"] for t in llm.get("general_tools", [])]
    expected_tools = ["resolve_menu_item", "parse_full_order", "validate_order", "make_reservation", "transfer_call", "init_sms_order", "end_call"]
    for t in expected_tools:
        check(f"Tool: {t}", t in tools)
except Exception as e:
    check("Agent config fetch", False, str(e))

# ─── Step 7: E2E 出单链路 ─────────────────────────────────────
print("\n[Step 7] 出单链路 E2E")
try:
    # Validate
    r1 = requests.post(f"{SERVER}/tools/validate_order",
        json={"call_id": "check_e2e", "args": {"order_summary": "1 R1"}}, timeout=10)
    check("validate_order", "ORDER VALID" in r1.text)

    # Post-call
    r2 = requests.post(f"{SERVER}/retell/post-call", json={
        "call_id": "check_e2e",
        "call": {"call_id": "check_e2e", "transcript": "Test", "from_number": "+10000000000",
                 "to_number": "+14092975749", "duration_ms": 30000, "disconnection_reason": "agent_hangup"},
        "call_analysis": {"call_summary": "Check"}
    }, timeout=15)
    check("post-call webhook", r2.status_code == 200)
except Exception as e:
    check("E2E", False, str(e))

# ─── Step 8: 生产就绪 ─────────────────────────────────────────
print("\n[Step 8] 生产就绪")
try:
    agent = requests.get(f"https://api.retellai.com/get-agent/{AGENT_ID}", headers=H, timeout=10).json()
    check("Agent published", agent.get("is_published") == True, f"is_published={agent.get('is_published')}")
except:
    pass

# ═══════════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
total = passed + failed
print(f"结果: {passed}/{total} passed, {failed} failed")
if errors:
    print(f"\n失败项:")
    for e in errors:
        print(f"  - {e}")
print("=" * 60)

sys.exit(0 if failed == 0 else 1)
