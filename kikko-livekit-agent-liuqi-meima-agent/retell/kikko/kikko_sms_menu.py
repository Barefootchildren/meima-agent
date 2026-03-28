"""
KiKKO Ramen & Poke — Menu Data + Lookup Functions for SMS Ordering

This module contains the complete menu as Python data structures,
with fuzzy search and choice requirement tracking.
"""

from difflib import SequenceMatcher

# ─── Choice Requirements ────────────────────────────────────────────────────
# Maps item codes to required choices the AI must ask about.
# Each choice is a dict with: field name, prompt text, options, price_impact

CHOICE_REQUIREMENTS = {
    "A6": [
        {"field": "cooking_method", "prompt": "Steamed or pan fried?", "options": ["Steamed", "Pan Fried"], "price_impact": 0}
    ],
    "A13": [
        {"field": "protein", "prompt": "Pork or chicken?", "options": ["Pork", "Chicken"], "price_impact": 0}
    ],
    "R3": [
        {"field": "protein", "prompt": "Pork or chicken?", "options": ["Pork", "Chicken"], "price_impact": 0},
        {"field": "spice", "prompt": "Spicy or nonspicy?", "options": ["Spicy", "Nonspicy"], "price_impact": 0},
    ],
    "R7": [
        {"field": "protein", "prompt": "Pork or chicken?", "options": ["Pork", "Chicken"], "price_impact": 0}
    ],
    # All Dinner Specials require rice choice
    **{code: [
        {"field": "rice", "prompt": "White rice or fried rice? (Fried rice is +$1.25)", "options": ["White Rice", "Fried Rice (+$1.25)"], "price_impact": {"White Rice": 0, "Fried Rice (+$1.25)": 1.25}}
    ] for code in ["D1", "D2", "D3", "D4", "D6", "D7", "D8", "D9", "D10"]},
    # All Lunch Bento items require side and rice choice
    **{code: [
        {"field": "side", "prompt": "Miso soup or house salad?", "options": ["Miso Soup", "House Salad"], "price_impact": 0},
        {"field": "rice", "prompt": "White rice or fried rice? (+$1.25)", "options": ["White Rice", "Fried Rice (+$1.25)"], "price_impact": {"White Rice": 0, "Fried Rice (+$1.25)": 1.25}},
    ] for code in ["L1", "L2", "L3", "L4", "L6", "L7", "L8", "L9", "L10"]},
    # L5 Lunch Katsu also needs protein choice (in addition to side and rice)
    "L5": [
        {"field": "protein", "prompt": "Chicken or pork katsu?", "options": ["Chicken", "Pork"], "price_impact": 0},
        {"field": "side", "prompt": "Miso soup or house salad?", "options": ["Miso Soup", "House Salad"], "price_impact": 0},
        {"field": "rice", "prompt": "White rice or fried rice? (+$1.25)", "options": ["White Rice", "Fried Rice (+$1.25)"], "price_impact": {"White Rice": 0, "Fried Rice (+$1.25)": 1.25}},
    ],
    # Desserts
    "DT1": [
        {"field": "flavor", "prompt": "Which flavor? Green tea, vanilla, strawberry, or chocolate?", "options": ["Green Tea", "Vanilla", "Strawberry", "Chocolate"], "price_impact": 0}
    ],
    "DT4": [
        {"field": "flavors", "prompt": "Choose 3 flavors: green tea, vanilla, strawberry, or chocolate.", "options": ["Green Tea", "Vanilla", "Strawberry", "Chocolate"], "price_impact": 0}
    ],
    # Beverages
    "B9": [
        {"field": "flavor", "prompt": "Which flavor? Strawberry, lychee, peach, or original?", "options": ["Strawberry", "Lychee", "Peach", "Original"], "price_impact": 0}
    ],
    # All Bubble Tea items
    **{code: [
        {"field": "boba", "prompt": "Would you like to add boba for an extra dollar?", "options": ["Yes (+$1.00)", "No"], "price_impact": {"Yes (+$1.00)": 1.00, "No": 0}}
    ] for code in ["BT1", "BT2", "BT3", "BT4", "BT5", "BT6", "BT7", "BT8", "BT9", "BT10"]},
}

# Ramen thick noodle upgrade (offered once per session, not per item)
RAMEN_UPGRADE = {
    "field": "noodle_upgrade",
    "prompt": "Would you like to upgrade to thick noodles (Kale Noodles) for +$2.00?",
    "options": ["Yes", "No"],
    "price_impact": {"Yes": 2.00, "No": 0},
}

RAMEN_CODES = ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10", "R11"]

LUNCH_BENTO_CODES = ["L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8", "L9", "L10"]


def is_lunch_bento(code: str) -> bool:
    """Check if an item is a Lunch Bento Box item (Mon-Fri 11AM-3PM only)."""
    return code in LUNCH_BENTO_CODES

# ─── Menu Data ───────────────────────────────────────────────────────────────

MENU = [
    # --- Appetizers ---
    {"code": "A1",  "name": "Edamame",                     "price": 4.95,  "category": "Appetizers", "spicy": False, "desc": "Steamed edamame"},
    {"code": "A2",  "name": "Spicy / Grilled Edamame",     "price": 5.95,  "category": "Appetizers", "spicy": True,  "desc": "Green Soy Bean w/ Homemade Garlic Butter & Japanese Spices Spicy Sauce"},
    {"code": "A3",  "name": "Spring Roll (3)",              "price": 4.25,  "category": "Appetizers", "spicy": False, "desc": "Vegetable Roll with Sweet & Sour Sauce"},
    {"code": "A4",  "name": "Egg Roll (2)",                 "price": 3.95,  "category": "Appetizers", "spicy": False, "desc": "Chicken & Vegetable Roll with Sweet & Sour Sauce"},
    {"code": "A5",  "name": "Crab Puff (5)",                "price": 6.95,  "category": "Appetizers", "spicy": False, "desc": "Deep Fried Crabmeat Cheese Puff"},
    {"code": "A6",  "name": "Gyoza (5)",                    "price": 7.95,  "category": "Appetizers", "spicy": False, "desc": "Steamed or Pan Fried Pork and Vegetable Dumpling"},
    {"code": "A7",  "name": "Agedashi Tofu",                "price": 6.95,  "category": "Appetizers", "spicy": False, "desc": "Deep Fried Tofu with Tempura Sauce & Bonito Flake"},
    {"code": "A8",  "name": "Jalapeno Bomb (4)",            "price": 8.95,  "category": "Appetizers", "spicy": False, "desc": "Crab Meat and Cream Cheese, Stuffed Jalapeno Deep Fried, Topped with Eel Sauce, Spicy Mayo and Sriracha Sauce"},
    {"code": "A9",  "name": "Takoyaki-Octopus Ball (5)",    "price": 8.95,  "category": "Appetizers", "spicy": False, "desc": "Japanese Octopus Meatball Top w/ Mayo & Sweet Soy Sauce"},
    {"code": "A10", "name": "Crispy Calamari",              "price": 8.95,  "category": "Appetizers", "spicy": False, "desc": "Deep Fried Squid with Thai Chili Sauce"},
    {"code": "A11", "name": "Popcorn Chicken",              "price": 7.95,  "category": "Appetizers", "spicy": False, "desc": "Fried Chicken Thigh Seasoned with Basil"},
    {"code": "A12", "name": "Fried Shrimp Shumai (6)",      "price": 6.95,  "category": "Appetizers", "spicy": False, "desc": "Deep Fried Shrimp Dumpling"},
    {"code": "A13", "name": "Pork / Chicken Katsu",         "price": 7.95,  "category": "Appetizers", "spicy": False, "desc": "Deep Fried Pork or Chicken - Slice with Katsu Sauce"},
    {"code": "A14", "name": "Kimchi Fries",                 "price": 7.95,  "category": "Appetizers", "spicy": True,  "desc": "French Fries w/ Kimchi & Special Homemade Sauce"},
    {"code": "A15", "name": "Yummy Chashu Bun (2)",         "price": 6.95,  "category": "Appetizers", "spicy": False, "desc": "Steamed Bun Stuffed w/ BBQ Pork"},
    {"code": "A16", "name": "Tempura Asparagus",            "price": 8.95,  "category": "Appetizers", "spicy": True,  "desc": "Lightly Battered & Fried Asparagus w/ Eel Sauce & Spicy Mayo"},
    {"code": "A17", "name": "Tempura Vegetable",            "price": 7.95,  "category": "Appetizers", "spicy": False, "desc": "Lightly Battered & Fried Mixed Vegetables w/ Homemade Tempura Sauce"},
    {"code": "A18", "name": "Tempura Sweet Potato",         "price": 7.95,  "category": "Appetizers", "spicy": False, "desc": "Lightly Battered & Fried Sweet Potato w/ Homemade Tempura Sauce"},
    {"code": "A19", "name": "Tempura Shrimp (5 Pcs)",       "price": 9.99,  "category": "Appetizers", "spicy": False, "desc": "Deep fried tempura shrimp (5 pieces)"},

    # --- Ramen ---
    {"code": "R1",  "name": "Tonkotsu Ramen",               "price": 13.95, "category": "Ramen", "spicy": False, "desc": "Pork Broth: Pork Chashu, Seasoned Egg, Bamboo Shoots, Sweet Corn, Green Onion, Nori, Kikurage"},
    {"code": "R2",  "name": "Yummy Chicken",                "price": 13.95, "category": "Ramen", "spicy": True,  "desc": "Chicken Broth: Chicken Chashu, Spinach, Fried Onion, Seasoned Egg, Bamboo Shoots, Green Onion"},
    {"code": "R3",  "name": "Miso Ramen",                   "price": 13.95, "category": "Ramen", "spicy": False, "desc": "Pork Broth: Pork or Chicken Chashu, Seasoned Egg, Bamboo Shoots, Sweet Corn, Green Onion, Nori, Kikurage"},
    {"code": "R4",  "name": "Korean Seafood Ramen",          "price": 15.95, "category": "Ramen", "spicy": True,  "desc": "Pork Broth: Spicy Flavor Noodle w/ Shrimp, Scallops, Fishcake, Seasoned Egg, Crab Meat, Spinach, Green Onion"},
    {"code": "R5",  "name": "Kikko Special Ramen",           "price": 15.95, "category": "Ramen", "spicy": False, "desc": "Pork & Chicken Broth: Pork & Chicken Chashu, Bamboo Shoots, Seasoned Egg, Nori, Green Onion, Black Garlic Oil, Sweet Corn Spinach Kikurage"},
    {"code": "R6",  "name": "Wonton Ramen",                  "price": 13.95, "category": "Ramen", "spicy": False, "desc": "Chicken Broth: Spinach, Seasoned Egg, Green Onion w/ Chicken Wonton"},
    {"code": "R7",  "name": "Curry Ramen",                   "price": 13.95, "category": "Ramen", "spicy": True,  "desc": "Chicken Broth: Seasoned Egg, Sweet Corn, Bamboo Shoots, Kikurage, Green Onion, Curry Flavor"},
    {"code": "R8",  "name": "Vegetable Ramen",               "price": 13.95, "category": "Ramen", "spicy": False, "desc": "Shoyu Broth: Spinach, Bamboo Shoots, Cherry Tomatoes, Sweet Corn, Broccoli, Green Onion"},
    {"code": "R9",  "name": "Tan Tan Ramen",                 "price": 13.95, "category": "Ramen", "spicy": False, "desc": "Chicken Broth: Minced Pork, Seasoned Egg, Sweet Corn, Spinach, Green Onion"},
    {"code": "R10", "name": "Beef Ramen",                    "price": 15.95, "category": "Ramen", "spicy": False, "desc": "Chicken Broth: Slow Cook Beef Brisket, Seasoned Egg, Bamboo Shoots, Sweet Corn, Green Onion Kikurage"},
    {"code": "R11", "name": "Kimchi Ramen",                  "price": 14.95, "category": "Ramen", "spicy": True,  "desc": "Spicy Korean Ramen with Pork Broth: Pork Chashu, Seasoned Egg, Bamboo Shoots, Kimchi, Green Onion"},

    # --- Ramen Toppings ---
    {"code": "T1",  "name": "Green Onion",          "price": 1.95, "category": "Ramen Toppings", "spicy": False, "desc": "Extra green onion topping"},
    {"code": "T2",  "name": "Fried Onion",           "price": 1.95, "category": "Ramen Toppings", "spicy": False, "desc": "Extra fried onion topping"},
    {"code": "T3",  "name": "Sweet Corn",            "price": 1.95, "category": "Ramen Toppings", "spicy": False, "desc": "Extra sweet corn topping"},
    {"code": "T4",  "name": "Broccoli",              "price": 1.95, "category": "Ramen Toppings", "spicy": False, "desc": "Extra broccoli topping"},
    {"code": "T5",  "name": "Kikurage",              "price": 1.95, "category": "Ramen Toppings", "spicy": False, "desc": "Wood ear mushroom topping"},
    {"code": "T6",  "name": "Bamboo Shoots",         "price": 1.95, "category": "Ramen Toppings", "spicy": False, "desc": "Extra bamboo shoots topping"},
    {"code": "T7",  "name": "Dried Seaweed (Nori) 2 Pcs", "price": 2.00, "category": "Ramen Toppings", "spicy": False, "desc": "2 pieces of nori seaweed"},
    {"code": "T8",  "name": "Fish Cake",             "price": 2.00, "category": "Ramen Toppings", "spicy": False, "desc": "Fish cake topping"},
    {"code": "T9",  "name": "Spinach",               "price": 1.95, "category": "Ramen Toppings", "spicy": False, "desc": "Extra spinach topping"},
    {"code": "T10", "name": "Seasoned Egg",           "price": 2.95, "category": "Ramen Toppings", "spicy": False, "desc": "Soft boiled seasoned egg"},
    {"code": "T11", "name": "Chicken Chashu",         "price": 2.95, "category": "Ramen Toppings", "spicy": False, "desc": "Extra chicken chashu"},
    {"code": "T12", "name": "Pork Chashu",            "price": 2.95, "category": "Ramen Toppings", "spicy": False, "desc": "Extra pork chashu"},
    {"code": "T13", "name": "Wonton (Chicken Meat)",  "price": 2.95, "category": "Ramen Toppings", "spicy": False, "desc": "Chicken wonton topping"},
    {"code": "T14", "name": "Shrimp (4 Pcs)",         "price": 6.00, "category": "Ramen Toppings", "spicy": False, "desc": "4 pieces of shrimp"},
    {"code": "T15", "name": "Noodles Refill",         "price": 2.95, "category": "Ramen Toppings", "spicy": False, "desc": "Extra serving of noodles"},
    {"code": "T16", "name": "Extra Soup",             "price": 2.95, "category": "Ramen Toppings", "spicy": False, "desc": "Extra soup broth"},
    {"code": "T17", "name": "Beef Briskets",          "price": 6.00, "category": "Ramen Toppings", "spicy": False, "desc": "Slow-cooked beef brisket"},
    {"code": "T18", "name": "Crab Meat",              "price": 2.50, "category": "Ramen Toppings", "spicy": False, "desc": "Crab meat topping"},

    # --- Fried Rice & Yaki Udon ---
    {"code": "F1",  "name": "Chicken Fried Rice",            "price": 11.95, "category": "Fried Rice & Yaki Udon", "spicy": False, "desc": "Fried rice with chicken"},
    {"code": "F2",  "name": "Beef Fried Rice",               "price": 12.95, "category": "Fried Rice & Yaki Udon", "spicy": False, "desc": "Fried rice with beef"},
    {"code": "F3",  "name": "Shrimp Fried Rice",             "price": 12.95, "category": "Fried Rice & Yaki Udon", "spicy": False, "desc": "Fried rice with shrimp"},
    {"code": "F4",  "name": "Vegetable Fried Rice",          "price": 10.95, "category": "Fried Rice & Yaki Udon", "spicy": False, "desc": "Fried rice with vegetables"},
    {"code": "F5",  "name": "Pork Chashu Fried Rice",        "price": 11.95, "category": "Fried Rice & Yaki Udon", "spicy": False, "desc": "Fried rice with pork chashu"},
    {"code": "F6",  "name": "Combo Fried Rice",              "price": 12.95, "category": "Fried Rice & Yaki Udon", "spicy": False, "desc": "Fried rice with Chicken, Beef, and Shrimp"},
    {"code": "F7",  "name": "Chicken Yaki Udon",             "price": 13.95, "category": "Fried Rice & Yaki Udon", "spicy": False, "desc": "Stir-fried udon noodles with chicken"},
    {"code": "F8",  "name": "Beef Yaki Udon",                "price": 14.95, "category": "Fried Rice & Yaki Udon", "spicy": False, "desc": "Stir-fried udon noodles with beef"},
    {"code": "F9",  "name": "Shrimp Yaki Udon",              "price": 14.95, "category": "Fried Rice & Yaki Udon", "spicy": False, "desc": "Stir-fried udon noodles with shrimp"},
    {"code": "F10", "name": "Vegetable Yaki Udon",           "price": 13.95, "category": "Fried Rice & Yaki Udon", "spicy": False, "desc": "Stir-fried udon noodles with vegetables"},
    {"code": "F11", "name": "Combo Yaki Udon",               "price": 14.95, "category": "Fried Rice & Yaki Udon", "spicy": False, "desc": "Stir-fried udon noodles with Chicken, Beef, and Shrimp"},

    # --- Dinner Special (all served w/ Miso Soup, House Salad & White Rice or Fried Rice +$1.25) ---
    {"code": "D1",  "name": "Teriyaki Chicken",              "price": 17.95, "category": "Dinner Special", "spicy": False, "desc": "Sizzling Grilled Chicken on a Skillet Topped w/ Teriyaki Sauce, Broccoli, Zucchini, Carrot, Squash, Onion and Sesame Seeds. Served w/ Miso Soup, House Salad & Rice."},
    {"code": "D2",  "name": "Teriyaki Salmon",               "price": 18.95, "category": "Dinner Special", "spicy": False, "desc": "Sizzling Salmon on a Skillet Topped w/ Teriyaki Sauce, Broccoli, Zucchini, Carrot, Squash, Onion and Sesame Seeds. Served w/ Miso Soup, House Salad & Rice."},
    {"code": "D3",  "name": "Teriyaki Shrimp",               "price": 18.95, "category": "Dinner Special", "spicy": False, "desc": "Sizzling Shrimp on a Skillet Topped w/ Teriyaki Sauce, Broccoli, Zucchini, Carrot, Squash, Onion and Sesame Seeds. Served w/ Miso Soup, House Salad & Rice."},
    {"code": "D4",  "name": "Teriyaki Veggie with Fried Tofu","price": 15.95, "category": "Dinner Special", "spicy": False, "desc": "Sizzling Fried Tofu on a Skillet Topped w/ Teriyaki Sauce, Broccoli, Zucchini, Carrot, Squash, Onion and Sesame Seeds. Served w/ Miso Soup, House Salad & Rice."},
    {"code": "D5",  "name": "Japanese Beef Gyudon",           "price": 17.95, "category": "Dinner Special", "spicy": False, "desc": "Japanese Dish Consisting of a Bowl of Rice Topped with Beef, Onion, Soft Poached Egg, Pickled Ginger and Pickled Radish. Served w/ Miso Soup & House Salad."},
    {"code": "D6",  "name": "Chicken Katsu",                  "price": 15.95, "category": "Dinner Special", "spicy": False, "desc": "Deep Fried Chicken w/ Broccoli, Zucchini, Carrots, Squash, Onion w/ Katsu Sauce. Served w/ Miso Soup, House Salad & Rice."},
    {"code": "D7",  "name": "Pork Katsu",                     "price": 15.95, "category": "Dinner Special", "spicy": False, "desc": "Deep Fried Pork w/ Broccoli, Zucchini, Carrots, Squash, Onion w/ Katsu Sauce. Served w/ Miso Soup, House Salad & Rice."},
    {"code": "D8",  "name": "Curry Chicken",                  "price": 15.95, "category": "Dinner Special", "spicy": False, "desc": "Deep Fried Chicken w/ Broccoli, Zucchini, Carrots, Squash, Onion with Japanese Curry Sauce. Served w/ Miso Soup, House Salad & Rice."},
    {"code": "D9",  "name": "Yakiniku Beef",                  "price": 17.95, "category": "Dinner Special", "spicy": False, "desc": "Sauteed Beef Slice w/ Broccoli, Zucchini, Carrots, Squash, Onion w/ Japanese Special Sauce. Served w/ Miso Soup, House Salad & Rice."},
    {"code": "D10", "name": "Tempura Shrimp",                 "price": 17.95, "category": "Dinner Special", "spicy": False, "desc": "Deep Fried Tempura Shrimp (6) w/ Broccoli Sweet Potato. Served w/ Miso Soup, House Salad & Rice."},
    {"code": "D11", "name": "Unagi Don (Eel)",                "price": 21.95, "category": "Dinner Special", "spicy": False, "desc": "Barbecued Fresh Water Eel on a Bed of Sushi Rice. Served w/ Miso Soup & House Salad."},

    # --- Lunch Bento Box (Mon-Fri 11AM-3PM ONLY) ---
    # All include Broccoli, Zucchini, Carrots, Squash, Onion, Japanese Special Sauce + Miso Soup or House Salad + White Rice (Fried Rice +$1.25) + Spring Roll.
    {"code": "L1",  "name": "Teriyaki Chicken (Lunch Bento)",   "price": 11.95, "category": "Lunch Bento Box", "spicy": False, "desc": "Teriyaki Chicken w/ veggies, Japanese Special Sauce, Miso Soup or House Salad, White Rice, Spring Roll. Mon-Fri 11AM-3PM only."},
    {"code": "L2",  "name": "Teriyaki Salmon (Lunch Bento)",    "price": 11.95, "category": "Lunch Bento Box", "spicy": False, "desc": "Teriyaki Salmon w/ veggies, Japanese Special Sauce, Miso Soup or House Salad, White Rice, Spring Roll. Mon-Fri 11AM-3PM only."},
    {"code": "L3",  "name": "Teriyaki Tofu (Lunch Bento)",      "price": 11.95, "category": "Lunch Bento Box", "spicy": False, "desc": "Teriyaki Tofu w/ veggies, Japanese Special Sauce, Miso Soup or House Salad, White Rice, Spring Roll. Mon-Fri 11AM-3PM only."},
    {"code": "L4",  "name": "Teriyaki Shrimp (Lunch Bento)",    "price": 11.95, "category": "Lunch Bento Box", "spicy": False, "desc": "Teriyaki Shrimp w/ veggies, Japanese Special Sauce, Miso Soup or House Salad, White Rice, Spring Roll. Mon-Fri 11AM-3PM only."},
    {"code": "L5",  "name": "Chicken/Pork Katsu (Lunch Bento)", "price": 11.95, "category": "Lunch Bento Box", "spicy": False, "desc": "Chicken or Pork Katsu w/ veggies, Japanese Special Sauce, Miso Soup or House Salad, White Rice, Spring Roll. Mon-Fri 11AM-3PM only."},
    {"code": "L6",  "name": "Japanese Beef Gyudon (Lunch Bento)", "price": 12.95, "category": "Lunch Bento Box", "spicy": False, "desc": "Japanese Beef Gyudon w/ veggies, Japanese Special Sauce, Miso Soup or House Salad, White Rice, Spring Roll. Mon-Fri 11AM-3PM only."},
    {"code": "L7",  "name": "Curry Chicken (Lunch Bento)",      "price": 11.95, "category": "Lunch Bento Box", "spicy": False, "desc": "Curry Chicken w/ veggies, Japanese Special Sauce, Miso Soup or House Salad, White Rice, Spring Roll. Mon-Fri 11AM-3PM only."},
    {"code": "L8",  "name": "Yakiniku Beef (Lunch Bento)",      "price": 12.95, "category": "Lunch Bento Box", "spicy": False, "desc": "Yakiniku Beef w/ veggies, Japanese Special Sauce, Miso Soup or House Salad, White Rice, Spring Roll. Mon-Fri 11AM-3PM only."},
    {"code": "L9",  "name": "Tempura Shrimp (Lunch Bento)",     "price": 12.95, "category": "Lunch Bento Box", "spicy": False, "desc": "Tempura Shrimp w/ veggies, Japanese Special Sauce, Miso Soup or House Salad, White Rice, Spring Roll. Mon-Fri 11AM-3PM only."},
    {"code": "L10", "name": "Unagi Don (Lunch Bento)",          "price": 13.95, "category": "Lunch Bento Box", "spicy": False, "desc": "Unagi Don (Eel) w/ veggies, Japanese Special Sauce, Miso Soup or House Salad, White Rice, Spring Roll. Mon-Fri 11AM-3PM only."},

    # --- Poke Bowl ---
    {"code": "PK1", "name": "Poke Bowl Regular (2 scoops)",    "price": 13.95, "category": "Poke Bowl", "spicy": False, "desc": "Build your own poke bowl with 2 scoops of protein. Choose base, protein, mix-ins, sauce, toppings, and crunch."},
    {"code": "PK2", "name": "Poke Bowl Large (3 scoops)",      "price": 15.95, "category": "Poke Bowl", "spicy": False, "desc": "Build your own poke bowl with 3 scoops of protein. Choose base, protein, mix-ins, sauce, toppings, and crunch."},

    # --- Soup & Salad ---
    {"code": "S1",  "name": "Miso Soup",                       "price": 3.50,  "category": "Soup & Salad", "spicy": False, "desc": "Traditional Japanese miso soup"},
    {"code": "S2",  "name": "Chicken Wonton Soup",              "price": 4.95,  "category": "Soup & Salad", "spicy": False, "desc": "Chicken wonton soup"},
    {"code": "S3",  "name": "House Salad",                      "price": 4.95,  "category": "Soup & Salad", "spicy": False, "desc": "Fresh house salad"},
    {"code": "S4",  "name": "Seaweed Salad",                    "price": 5.25,  "category": "Soup & Salad", "spicy": False, "desc": "Japanese seaweed salad"},
    {"code": "S5",  "name": "Kimchi",                           "price": 3.95,  "category": "Soup & Salad", "spicy": True,  "desc": "Korean kimchi"},

    # --- Kids Menu ---
    {"code": "K1",  "name": "Chicken Nugget w/ French Fries",   "price": 6.95,  "category": "Kids Menu", "spicy": False, "desc": "Chicken nuggets with french fries"},
    {"code": "K2",  "name": "Fantail Shrimp w/ French Fries",   "price": 6.95,  "category": "Kids Menu", "spicy": False, "desc": "Fantail shrimp with french fries"},
    {"code": "K3",  "name": "Tempura Veggies w/ Steamed Rice",  "price": 6.95,  "category": "Kids Menu", "spicy": False, "desc": "Tempura vegetables with steamed rice"},
    {"code": "K4",  "name": "French Fries",                     "price": 3.95,  "category": "Kids Menu", "spicy": False, "desc": "French fries"},
    {"code": "K5",  "name": "Kid Chicken Ramen",                "price": 8.95,  "category": "Kids Menu", "spicy": False, "desc": "Kid-sized chicken ramen"},

    # --- Bubble Tea (Boba addition +$1.00) ---
    {"code": "BT1",  "name": "Bubble Tea - Original",           "price": 4.95,  "category": "Bubble Tea", "spicy": False, "desc": "Original bubble tea. Add boba +$1.00."},
    {"code": "BT3",  "name": "Bubble Tea - Brown Sugar",        "price": 4.95,  "category": "Bubble Tea", "spicy": False, "desc": "Brown sugar bubble tea. Add boba +$1.00."},
    {"code": "BT4",  "name": "Bubble Tea - Taro",               "price": 4.95,  "category": "Bubble Tea", "spicy": False, "desc": "Taro bubble tea. Add boba +$1.00."},
    {"code": "BT5",  "name": "Bubble Tea - Mango",              "price": 4.95,  "category": "Bubble Tea", "spicy": False, "desc": "Mango bubble tea. Add boba +$1.00."},
    {"code": "BT6",  "name": "Bubble Tea - Cookies & Cream",    "price": 4.95,  "category": "Bubble Tea", "spicy": False, "desc": "Cookies & cream bubble tea. Add boba +$1.00."},
    {"code": "BT7",  "name": "Bubble Tea - Coffee",             "price": 4.95,  "category": "Bubble Tea", "spicy": False, "desc": "Coffee bubble tea. Add boba +$1.00."},
    {"code": "BT8",  "name": "Bubble Tea - Coconut",            "price": 4.95,  "category": "Bubble Tea", "spicy": False, "desc": "Coconut bubble tea. Add boba +$1.00."},
    {"code": "BT9",  "name": "Bubble Tea - Strawberry",         "price": 4.95,  "category": "Bubble Tea", "spicy": False, "desc": "Strawberry bubble tea. Add boba +$1.00."},
    {"code": "BT10", "name": "Bubble Tea - Thai Tea",           "price": 4.95,  "category": "Bubble Tea", "spicy": False, "desc": "Thai tea bubble tea. Add boba +$1.00."},
    {"code": "BT11", "name": "Bubble Tea - Avocado Tea",      "price": 5.95, "category": "Bubble Tea", "spicy": False, "desc": "Avocado bubble tea"},

    # --- Desserts ---
    {"code": "DT1", "name": "Fried Ice Cream",                  "price": 6.95,  "category": "Desserts", "spicy": False, "desc": "Fried ice cream. Flavors: Green Tea, Vanilla, Strawberry, Chocolate."},
    {"code": "DT2", "name": "Cheese Cake",                      "price": 5.95,  "category": "Desserts", "spicy": False, "desc": "Cheese cake"},
    {"code": "DT3", "name": "Tempura Cheese Cake",              "price": 6.95,  "category": "Desserts", "spicy": False, "desc": "Deep fried tempura cheese cake"},
    {"code": "DT4", "name": "Mochi Ice Cream Combo",            "price": 5.95,  "category": "Desserts", "spicy": False, "desc": "Mochi ice cream combo, choose 3 flavors: Green Tea, Vanilla, Strawberry, Chocolate."},

    # --- Beverages ---
    {"code": "B2",  "name": "Softdrink",                        "price": 3.15,  "category": "Beverages", "spicy": False, "desc": "Soft drink"},
    {"code": "B3",  "name": "Ice Tea",                          "price": 3.15,  "category": "Beverages", "spicy": False, "desc": "Iced tea"},
    {"code": "B4",  "name": "Hot Tea",                          "price": 3.50,  "category": "Beverages", "spicy": False, "desc": "Hot tea"},
    {"code": "B5",  "name": "Bottle Water",                     "price": 2.95,  "category": "Beverages", "spicy": False, "desc": "Bottled water"},
    {"code": "B6",  "name": "Orange Juice",                     "price": 3.50,  "category": "Beverages", "spicy": False, "desc": "Orange juice"},
    {"code": "B7",  "name": "Apple Juice",                      "price": 3.50,  "category": "Beverages", "spicy": False, "desc": "Apple juice"},
    {"code": "B8",  "name": "Perrier Water",                    "price": 3.50,  "category": "Beverages", "spicy": False, "desc": "Perrier sparkling water"},
    {"code": "B9",  "name": "Japanese Soda",                    "price": 4.50,  "category": "Beverages", "spicy": False, "desc": "Japanese soda. Flavors: Strawberry, Lychee, Peach, Original."},
]

# ─── Lookup Helpers ──────────────────────────────────────────────────────────

# Build lookup dict: normalized name -> menu item
_ITEM_LOOKUP: dict[str, dict] = {}
for _item in MENU:
    _norm = _item["name"].lower().replace("'", "").replace("'", "").replace("/", " ").strip()
    _ITEM_LOOKUP[_norm] = _item
    # Also index by code
    _ITEM_LOOKUP[_item["code"].lower()] = _item


def _normalize(text: str) -> str:
    """Normalize text for comparison: lowercase, strip punctuation."""
    return text.lower().replace("'", "").replace("'", "").replace("/", " ").replace("-", " ").strip()


def find_item(query: str) -> list[dict]:
    """
    Find menu items matching a query. Returns list of matches sorted by relevance.

    - Exact code match (e.g., "R1") returns immediately
    - Exact name match returns immediately
    - Otherwise uses fuzzy matching with scoring
    """
    norm_query = _normalize(query)

    # 1. Exact code match
    if norm_query in _ITEM_LOOKUP:
        return [_ITEM_LOOKUP[norm_query]]

    # 2. Exact name match
    for item in MENU:
        if _normalize(item["name"]) == norm_query:
            return [item]

    # 3. Substring match
    substring_matches = []
    for item in MENU:
        norm_name = _normalize(item["name"])
        if norm_query in norm_name or norm_name in norm_query:
            substring_matches.append(item)
    if len(substring_matches) == 1:
        return substring_matches

    # 4. Fuzzy match with scoring
    scored = []
    for item in MENU:
        norm_name = _normalize(item["name"])
        # Word-level overlap
        query_words = set(norm_query.split())
        name_words = set(norm_name.split())
        common = query_words & name_words
        if common:
            word_score = len(common) / max(len(query_words), len(name_words))
            scored.append((item, word_score))
        else:
            # Levenshtein-like similarity
            ratio = SequenceMatcher(None, norm_query, norm_name).ratio()
            if ratio > 0.5:
                scored.append((item, ratio))

    scored.sort(key=lambda x: x[1], reverse=True)

    if not scored:
        return []
    if len(scored) == 1:
        return [scored[0][0]]

    # Return top matches (score > 0.4 and within 0.2 of best)
    best_score = scored[0][1]
    return [item for item, score in scored if score >= best_score - 0.2 and score > 0.4]


def get_choices_for_item(code: str) -> list[dict]:
    """Get required choices for a menu item by code."""
    return CHOICE_REQUIREMENTS.get(code, [])


def is_ramen(code: str) -> bool:
    """Check if an item is a ramen (for thick noodle upgrade offer)."""
    return code in RAMEN_CODES


def format_popular_menu() -> str:
    """Format popular items for SMS MENU keyword response."""
    return (
        "KiKKO Ramen Popular Items:\n\n"
        "RAMEN:\n"
        "R1 Tonkotsu Ramen - $13.95\n"
        "R2 Yummy Chicken - $13.95\n"
        "R3 Miso Ramen - $13.95\n"
        "R5 Kikko Special - $15.95\n"
        "R10 Beef Ramen - $15.95\n\n"
        "POKE BOWLS (Build Your Own):\n"
        "Regular (2 scoops) - $13.95\n"
        "Large (3 scoops) - $15.95\n\n"
        "LUNCH BENTO BOX (Mon-Fri 11AM-3PM):\n"
        "L1 Teriyaki Chicken - $11.95\n"
        "L5 Chicken/Pork Katsu - $11.95\n"
        "L10 Unagi Don - $13.95\n\n"
        "APPETIZERS:\n"
        "A6 Gyoza (5pc) - $7.95\n"
        "A5 Crab Puff (5pc) - $6.95\n"
        "A11 Popcorn Chicken - $7.95\n"
        "A19 Tempura Shrimp - $9.99\n\n"
        "FRIED RICE:\n"
        "F1 Chicken Fried Rice - $11.95\n"
        "F6 Combo Fried Rice - $12.95\n\n"
        "DINNER SPECIALS (w/ Soup, Salad & Rice):\n"
        "D1 Teriyaki Chicken - $17.95\n"
        "D5 Beef Gyudon - $17.95\n"
        "D11 Unagi Don - $21.95\n\n"
        "Reply with what you'd like to order!\n"
        "(Full menu at kikkoramentx.com)"
    )
