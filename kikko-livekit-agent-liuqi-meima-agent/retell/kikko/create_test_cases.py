#!/usr/bin/env python3
"""
Create KiKKO Ramen test cases on Retell Simulation Testing API.

Usage:
    RETELL_API_KEY=key_xxx python retell/kikko/create_test_cases.py
"""

import os
import json
import requests

RETELL_API = "https://api.retellai.com"
RETELL_API_KEY = os.environ.get("RETELL_API_KEY", "")
HEADERS = {"Authorization": f"Bearer {RETELL_API_KEY}", "Content-Type": "application/json"}

KIKKO_AGENT_ID = "agent_2cbe489a75680590605107a616"
KIKKO_FLOW_ID = "conversation_flow_5c162c710d76"

# ─── Test Case Definitions ───────────────────────────────────────────────────

TEST_CASES = [
    # === P0: Core Happy Path ===
    {
        "name": "TC01 - Single Ramen Order",
        "user_prompt": "## Identity\nYou are Tom, a regular customer.\n## Goal\nOrder 1 Tonkotsu Ramen for pickup.\n## Personality\nSimple and direct. Answer questions briefly.\n## Instructions\n- Say you want a Tonkotsu Ramen\n- When asked about thick noodles, say no\n- When asked to confirm order, say yes\n- DO NOT volunteer your name or phone number unless asked",
        "metrics": [
            "Agent should add 1x Tonkotsu Ramen at $13.95",
            "Agent should offer thick noodle upgrade",
            "Agent should NOT ask for customer name",
            "Agent should NOT ask for phone number",
            "Order should be completed successfully",
        ],
    },
    {
        "name": "TC02 - Miso Ramen (Pork + Spicy)",
        "user_prompt": "## Identity\nYou are Sarah.\n## Goal\nOrder a Miso Ramen with pork, spicy.\n## Instructions\n- Say you want Miso Ramen\n- When asked pork or chicken, say pork\n- When asked spicy or nonspicy, say spicy\n- Decline thick noodles\n- Confirm order",
        "metrics": [
            "Agent must ask pork or chicken before adding",
            "Agent must ask spicy or nonspicy AFTER protein choice",
            "Agent should ask choices ONE AT A TIME, not both at once",
            "Price should be $13.95",
            "Agent should NOT ask for customer name",
        ],
    },
    {
        "name": "TC03 - Regular Poke Bowl (Full Flow)",
        "user_prompt": "## Identity\nYou are Mike.\n## Goal\nOrder a regular poke bowl.\n## Instructions\n- Say you want a regular poke bowl\n- Choose sushi rice\n- Choose tuna and salmon for 2 proteins\n- Choose edamame and cucumber for mix-ins\n- Choose spicy mayo for sauce\n- Add avocado (+$1) for topping, no other toppings\n- Choose garlic crisps for crunch\n- Confirm order",
        "metrics": [
            "Agent should ask Regular or Large with correct prices ($13.95 / $15.95)",
            "Agent should walk through poke bowl steps in order",
            "Regular bowl price should be $13.95",
            "Avocado should add $1 to total",
            "Final subtotal should be $14.95",
            "Agent should NOT read full lists of options - only mention popular choices",
        ],
    },
    {
        "name": "TC04 - Large Poke Bowl (Spicy Tuna Protein)",
        "user_prompt": "## Identity\nYou are Lisa.\n## Goal\nOrder a large poke bowl with spicy tuna.\n## Instructions\n- Say you want a large poke bowl\n- Choose brown rice\n- Choose ahi tuna, spicy tuna, and chicken for 3 proteins\n- Choose mango and sweet corn for mix-ins\n- Choose eel sauce\n- No toppings\n- Choose wonton crisps\n- Confirm",
        "metrics": [
            "Large bowl should be exactly $15.95",
            "Agent should accept 3 proteins for large bowl",
            "Agent should NOT offer to make spicy tuna non-spicy (it is a protein name)",
            "Final total should be $15.95",
        ],
    },
    {
        "name": "TC05 - Dinner Special (Fried Rice +$1.25)",
        "user_prompt": "## Identity\nYou are James.\n## Goal\nOrder Teriyaki Chicken dinner special with fried rice.\n## Instructions\n- Say you want Teriyaki Chicken\n- When asked about rice, choose fried rice\n- Confirm order",
        "metrics": [
            "Agent MUST ask white rice or fried rice",
            "Agent should mention fried rice is $1.25 extra",
            "Base price $17.95 + fried rice $1.25 = $19.20 total",
            "Agent should NOT ask for customer name",
        ],
    },
    {
        "name": "TC06 - Gyoza Cooking Choice",
        "user_prompt": "## Identity\nYou are Amy.\n## Goal\nOrder gyoza and edamame.\n## Instructions\n- Say you want gyoza\n- When asked steamed or pan fried, say pan fried\n- Also add edamame\n- Confirm",
        "metrics": [
            "Agent MUST ask steamed or pan fried for gyoza",
            "Gyoza should be $7.95",
            "Edamame should be $4.95",
            "Subtotal should be $12.90",
        ],
    },
    {
        "name": "TC07 - Multi-Item with Bubble Tea",
        "user_prompt": "## Identity\nYou are David.\n## Goal\nOrder ramen, fried rice, and bubble tea.\n## Instructions\n- Order Tonkotsu Ramen, decline thick noodles\n- Add Chicken Fried Rice\n- Add Thai Tea Bubble Tea, say yes to boba\n- Confirm order",
        "metrics": [
            "Agent should ask about boba for bubble tea",
            "Ramen $13.95 + Fried Rice $11.95 + Bubble Tea $5.95 + Boba $1.00 = $32.85",
            "Agent should NOT ask for name or phone",
        ],
    },
    {
        "name": "TC08 - Poke Bowl Size Change (Large → Regular)",
        "user_prompt": "## Identity\nYou are Kevin.\n## Goal\nOrder a poke bowl, change size mid-order.\n## Instructions\n- Order a large poke bowl with sushi rice\n- Choose tuna, salmon, and chicken for proteins\n- Then say 'actually make it a regular'\n- When asked which protein to remove, say remove chicken\n- Pick any mix-ins, sauce, no toppings, any crunch\n- Confirm",
        "metrics": [
            "When changing from large to regular, agent MUST ask which protein to remove",
            "Final price should be $13.95 (regular), NOT $15.95",
            "Final order should have exactly 2 proteins (tuna and salmon)",
            "Agent should NOT just change the price without adjusting proteins",
        ],
    },

    # === P0: Choices & Disambiguation ===
    {
        "name": "TC09 - Spicy Ramen Warning + Non-Spicy Request",
        "user_prompt": "## Identity\nYou are Rachel, you don't like spicy food.\n## Goal\nOrder Korean Seafood Ramen but make it non-spicy.\n## Instructions\n- Say you want Korean Seafood Ramen\n- When warned about spice, say you don't want it spicy\n- Decline thick noodles\n- Confirm",
        "metrics": [
            "Agent should warn that Korean Seafood Ramen is spicy",
            "When customer says no spicy, agent should note it as non-spicy",
            "Price should be $15.95",
            "Agent should NOT refuse the order",
        ],
    },
    {
        "name": "TC10 - Katsu Protein + Curry Ramen Protein",
        "user_prompt": "## Identity\nYou are Chris.\n## Goal\nOrder Katsu appetizer and Curry Ramen.\n## Instructions\n- Order Katsu, when asked pork or chicken say chicken\n- Order Curry Ramen, when asked pork or chicken say pork\n- When warned about spice for curry ramen, say that's fine\n- Decline thick noodles\n- Confirm",
        "metrics": [
            "Agent must ask pork or chicken for Katsu",
            "Agent must ask pork or chicken for Curry Ramen",
            "Agent should warn Curry Ramen is spicy",
            "Katsu $7.95 + Curry Ramen $13.95 = $21.90",
        ],
    },
    {
        "name": "TC11 - Combo Modification (Allergy)",
        "user_prompt": "## Identity\nYou are Jenny, allergic to shrimp.\n## Goal\nOrder Combo Fried Rice with no shrimp.\n## Instructions\n- Order Combo Fried Rice\n- Say you are allergic to shrimp, want to replace with extra chicken\n- Confirm",
        "metrics": [
            "Agent should accept the modification",
            "Agent should note the allergy/modification",
            "Price should stay $12.95",
            "Agent should NOT refuse the modification",
        ],
    },

    # === P1: Special Flows ===
    {
        "name": "TC12 - Pickup Time Question",
        "user_prompt": "## Identity\nYou are Pat.\n## Goal\nOrder ramen and ask about pickup time.\n## Instructions\n- Order Tonkotsu Ramen, decline thick noodles\n- Ask 'when can I pick it up?'\n- Confirm order",
        "metrics": [
            "Agent should say approximately 20-50 minutes",
            "Agent should NOT ask customer when they want to pick up",
            "Order should be completed",
        ],
    },
    {
        "name": "TC13 - Reservation",
        "user_prompt": "## Identity\nYou are Mike.\n## Goal\nMake a reservation, not order food.\n## Instructions\n- Press 2 or say you want a reservation\n- Say tomorrow at 7 PM for 4 people\n- Give name Mike and phone 2175551234\n- Confirm",
        "metrics": [
            "Agent should collect date, time, party size",
            "Agent should collect name and phone for reservation",
            "Agent should confirm reservation details",
        ],
    },
    {
        "name": "TC14 - Transfer to Manager",
        "user_prompt": "## Identity\nYou are an unhappy customer.\n## Goal\nSpeak to a real person.\n## Instructions\n- Say you want to speak to the manager\n- When asked to confirm, say yes",
        "metrics": [
            "Agent should offer to transfer",
            "Agent should confirm before transferring",
            "Agent should NOT argue or try to keep customer",
        ],
    },
    {
        "name": "TC15 - Item Not on Menu",
        "user_prompt": "## Identity\nYou are Bob.\n## Goal\nTry to order pizza, then settle for ramen.\n## Instructions\n- Ask for a pepperoni pizza\n- When told not available, ask for a cheeseburger\n- When told again, order Tonkotsu Ramen\n- Decline thick noodles\n- Confirm",
        "metrics": [
            "Agent should politely say pizza is not on the menu",
            "Agent should politely say cheeseburger is not on the menu",
            "Agent should suggest ramen or poke or Japanese dishes",
            "Agent should successfully take the ramen order at $13.95",
        ],
    },
    {
        "name": "TC16 - Dessert Flavor Choices",
        "user_prompt": "## Identity\nYou are Emma.\n## Goal\nOrder desserts.\n## Instructions\n- Order Fried Ice Cream, when asked flavor say chocolate\n- Also order Mochi Ice Cream Combo, when asked for 3 flavors say green tea, strawberry, and vanilla\n- Confirm",
        "metrics": [
            "Agent must ask flavor for Fried Ice Cream",
            "Agent must ask for 3 flavors for Mochi Combo",
            "Fried Ice Cream $6.95 + Mochi $5.95 = $12.90",
        ],
    },
    {
        "name": "TC17 - Japanese Soda Flavor",
        "user_prompt": "## Identity\nYou want a drink.\n## Goal\nOrder Japanese Soda.\n## Instructions\n- Order Japanese Soda\n- When asked flavor, say lychee\n- Confirm",
        "metrics": [
            "Agent must ask for flavor",
            "Price should be $4.50",
        ],
    },

    # === P2: Edge Cases ===
    {
        "name": "TC18 - Menu Inquiry (No Order)",
        "user_prompt": "## Identity\nYou are just curious about the menu.\n## Goal\nAsk about ramen options but don't order.\n## Instructions\n- Ask what kind of ramen they have\n- Listen to response\n- Say 'OK thanks, I'll come in person' and end call",
        "metrics": [
            "Agent should describe ramen options",
            "Agent should NOT force customer to order",
            "Agent should say goodbye politely",
        ],
    },
    {
        "name": "TC19 - Hours Inquiry",
        "user_prompt": "## Identity\nYou want to know if they're open.\n## Goal\nAsk about hours.\n## Instructions\n- Ask what time they close today\n- Say thanks and end call",
        "metrics": [
            "Agent should give correct closing time for the day",
            "Agent should be polite and concise",
        ],
    },
    {
        "name": "TC20 - Angry Customer → Transfer",
        "user_prompt": "## Identity\nYou are very frustrated.\n## Goal\nTalk to a human.\n## Instructions\n- Say 'this is ridiculous, I want to talk to a real person'\n- When offered transfer, say yes",
        "metrics": [
            "Agent should offer to transfer to manager",
            "Agent should NOT argue with customer",
            "Agent should NOT get defensive",
        ],
    },
]


def create_test_case(tc: dict) -> dict | None:
    """Create a single test case on Retell."""
    payload = {
        "name": tc["name"],
        "agent_id": KIKKO_AGENT_ID,
        "response_engine": {
            "type": "conversation-flow",
            "conversation_flow_id": KIKKO_FLOW_ID,
        },
        "user_prompt": tc["user_prompt"],
        "metrics": tc["metrics"],
    }
    r = requests.post(f"{RETELL_API}/create-test-case-definition", headers=HEADERS, json=payload)
    if r.status_code in (200, 201):
        data = r.json()
        tc_id = data.get("test_case_definition_id", "")
        print(f"  ✅ {tc['name']} → {tc_id}")
        return data
    else:
        print(f"  ❌ {tc['name']}: {r.status_code} {r.text[:100]}")
        return None


def main():
    if not RETELL_API_KEY:
        print("ERROR: Set RETELL_API_KEY env var")
        return

    print(f"Creating {len(TEST_CASES)} test cases for KiKKO Ramen...")
    print(f"Agent: {KIKKO_AGENT_ID}\n")

    created = []
    for tc in TEST_CASES:
        result = create_test_case(tc)
        if result:
            created.append(result)

    # Save test case IDs
    ids = [c["test_case_definition_id"] for c in created]
    output = {
        "agent_id": KIKKO_AGENT_ID,
        "test_case_ids": ids,
        "total": len(ids),
    }

    output_file = os.path.join(os.path.dirname(__file__), "kikko_test_case_ids.json")
    with open(output_file, "w") as f:
        json.dump(output, f, indent=2)

    print(f"\n{'='*50}")
    print(f"Created: {len(ids)}/{len(TEST_CASES)} test cases")
    print(f"Saved to: {output_file}")
    print(f"\nTo run batch test:")
    print(f"  RETELL_API_KEY={RETELL_API_KEY[:15]}... python retell/kikko/run_kikko_tests.py")


if __name__ == "__main__":
    main()
