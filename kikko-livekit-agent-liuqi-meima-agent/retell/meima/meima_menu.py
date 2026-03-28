"""
Meima menu data + lookup helpers for the phone/SMS agent.

This follows the KiKKO menu module shape so the server can reuse the same
lookup and choice-handling flow.
"""

from difflib import SequenceMatcher
import re


def _choice(field: str, prompt: str, options: list[str], price_impact=0) -> dict:
    return {
        "field": field,
        "prompt": prompt,
        "options": options,
        "price_impact": price_impact,
    }


def _lunch_soup_choice() -> dict:
    return _choice(
        "soup",
        "Which soup would you like: wonton soup, hot and sour soup, chicken noodle soup, egg drop soup, or salad?",
        ["Wonton Soup", "Hot and Sour Soup", "Chicken Noodle Soup", "Egg Drop Soup", "Salad"],
        0,
    )


def _lunch_rice_choice() -> dict:
    return _choice(
        "rice",
        "Which rice would you like: pork fried rice, steamed white rice, or steamed brown rice?",
        ["Pork Fried Rice", "Steamed White Rice", "Steamed Brown Rice"],
        0,
    )


def _size_choice(prompt: str = "Small or large?", large_addon: float = 0.0) -> dict:
    return _choice(
        "size",
        prompt,
        ["Small", "Large"],
        {"Small": 0, "Large": large_addon},
    )


LUNCH_SPECIAL_CODES = [f"LS{i}" for i in range(1, 31)]
LUNCH_BENTO_CODES = LUNCH_SPECIAL_CODES[:]
RAMEN_CODES: list[str] = []
SEASONAL_ITEM_CODES = ["FI5", "FI6", "FI7"]


def is_lunch_bento(code: str) -> bool:
    """Compatibility helper for KiKKO-style server logic."""
    return code.upper() in LUNCH_BENTO_CODES


CHOICE_REQUIREMENTS = {
    **{
        code: [_lunch_soup_choice(), _lunch_rice_choice()]
        for code in LUNCH_SPECIAL_CODES
        if code not in {"LS12", "LS13", "LS14", "LS17", "LS23", "LS24", "LS29"}
    },
    "LS12": [
        _lunch_soup_choice(),
        _lunch_rice_choice(),
        _choice("nut_choice", "Would you like cashew or walnut?", ["Cashew", "Walnut"], 0),
    ],
    "LS13": [
        _lunch_soup_choice(),
        _lunch_rice_choice(),
        _choice("meat_type", "Regular or white meat?", ["Regular", "White Meat"], {"Regular": 0, "White Meat": 1.00}),
    ],
    "LS14": [
        _lunch_soup_choice(),
        _lunch_rice_choice(),
        _choice("meat_type", "Regular or white meat?", ["Regular", "White Meat"], {"Regular": 0, "White Meat": 1.00}),
    ],
    "LS17": [
        _lunch_soup_choice(),
        _lunch_rice_choice(),
        _choice("nut_choice", "Would you like cashew or walnut?", ["Cashew", "Walnut"], 0),
    ],
    "LS23": [
        _lunch_soup_choice(),
        _choice("noodle_type", "Would you like mei fun, chow fun, or lo mein?", ["Mei Fun", "Chow Fun", "Lo Mein"], 0),
        _choice("protein", "Which protein would you like: chicken, shrimp, beef, pork, or vegetables?", ["Chicken", "Shrimp", "Beef", "Pork", "Vegetables"], 0),
    ],
    "LS24": [_lunch_soup_choice()],
    "LS29": [
        _lunch_soup_choice(),
        _lunch_rice_choice(),
        _choice("side_choice", "Would you like choy sum or tofu?", ["Choy Sum", "Tofu"], 0),
    ],
    "N3": [
        _choice(
            "protein",
            "Which protein would you like: chicken, pork, vegetable, beef, or shrimp?",
            ["Chicken", "Pork", "Vegetable", "Beef", "Shrimp"],
            {"Chicken": 0, "Pork": 0, "Vegetable": 0, "Beef": 0.75, "Shrimp": 0.75},
        )
    ],
    "N4": [
        _choice(
            "protein",
            "Which protein would you like: chicken, pork, vegetable, beef, or shrimp?",
            ["Chicken", "Pork", "Vegetable", "Beef", "Shrimp"],
            {"Chicken": 0, "Pork": 0, "Vegetable": 0, "Beef": 0.75, "Shrimp": 0.75},
        )
    ],
    "N5": [
        _choice(
            "protein",
            "Which protein would you like: chicken, pork, vegetables, beef, or shrimp?",
            ["Chicken", "Pork", "Vegetables", "Beef", "Shrimp"],
            {"Chicken": 0, "Pork": 0, "Vegetables": 0, "Beef": 0.20, "Shrimp": 0.20},
        ),
        _size_choice(large_addon=4.00),
    ],
    "N7": [_choice("protein", "Which protein would you like: chicken, shrimp, or vegetable?", ["Chicken", "Shrimp", "Vegetable"], 0)],
    "N9": [_choice("protein", "Chicken, beef, or shrimp?", ["Chicken", "Beef", "Shrimp"], {"Chicken": 0, "Beef": 1.00, "Shrimp": 1.00})],
    "NS2": [_choice("noodle_type", "Would you like mei fun or chow fun?", ["Mei Fun", "Chow Fun"], 0)],
    "NS3": [_choice("noodle_type", "Would you like mei fun or chow fun?", ["Mei Fun", "Chow Fun"], 0)],
    "NS4": [_choice("noodle_type", "Would you like mei fun or chow fun?", ["Mei Fun", "Chow Fun"], 0)],
    "NS5": [_choice("noodle_type", "Would you like mei fun or chow fun?", ["Mei Fun", "Chow Fun"], 0)],
    "R1": [_size_choice(large_addon=4.00)],
    "R2": [_size_choice(large_addon=4.00)],
    "R3": [_size_choice(large_addon=3.50)],
    "R4": [
        _choice("protein", "Chicken or roast pork?", ["Chicken", "Roast Pork"], 0),
        _size_choice(large_addon=3.50),
    ],
    "R5": [
        _choice("protein", "Beef or shrimp?", ["Beef", "Shrimp"], 0),
        _size_choice(large_addon=4.00),
    ],
    "R6": [_size_choice(large_addon=6.20)],
    "CM1": [_size_choice(large_addon=4.70)],
    "CM2": [_size_choice(large_addon=4.70)],
    "CM3": [_size_choice(large_addon=4.70)],
    "A3": [_size_choice(large_addon=5.80)],
    "A4": [_size_choice(large_addon=5.80)],
    "A6": [_choice("protein", "Chicken or beef?", ["Chicken", "Beef"], 0)],
    "S1": [_size_choice(large_addon=1.50)],
    "S2": [_size_choice(large_addon=1.50)],
    "S3": [_size_choice(large_addon=1.50)],
    "S4": [_size_choice(large_addon=1.50)],
    "PL6": [
        _choice("meat_type", "Regular or white meat?", ["Regular", "White Meat"], {"Regular": 0, "White Meat": 1.50})
    ],
    "PL7": [
        _choice("meat_type", "Regular or white meat?", ["Regular", "White Meat"], {"Regular": 0, "White Meat": 1.50})
    ],
    "SP3": [
        _choice("protein", "Would you like chicken or shrimp?", ["Chicken", "Shrimp"], {"Chicken": 0, "Shrimp": 5.00})
    ],
    "SP15": [
        _choice("protein", "Would you like chicken, shrimp, or beef?", ["Chicken", "Shrimp", "Beef"], 0)
    ],
}


SPECIALS = [
    {"code": "SP1", "name": "Steamed Seafood Dumplings", "price": 9.75, "category": "Specials", "spicy": False, "desc": "Six pieces, served with a soy-based sauce."},
    {"code": "SP2", "name": "Crispy Crabmeat Wontons", "price": 9.75, "category": "Specials", "spicy": False, "desc": "Eight pieces, served with special dipping sauce."},
    {"code": "SP3", "name": "Mango Chicken or Mango Shrimp", "price": 13.95, "category": "Specials", "spicy": False, "desc": "Choice of chicken or shrimp. Shrimp is +$5.00."},
    {"code": "SP4", "name": "Beef & Scallops with Choy Sam", "price": 20.95, "category": "Specials", "spicy": False, "desc": "Official website special."},
    {"code": "SP5", "name": "Wok-Glazed Ginger Beef", "price": 20.95, "category": "Specials", "spicy": False, "desc": "Official website special."},
    {"code": "SP6", "name": "Thai Basil Eggplant", "price": 14.95, "category": "Specials", "spicy": True, "desc": "Official website special, marked hot and spicy."},
    {"code": "SP7", "name": "Meemah Triple Delight", "price": 15.95, "category": "Specials", "spicy": True, "desc": "Shrimp, chicken, pork, and vegetables in spicy black bean sauce."},
    {"code": "SP8", "name": "Chow Fun Singapore Style", "price": 12.95, "category": "Specials", "spicy": True, "desc": "Broad noodles stir-fried with shrimp, chicken, bean sprouts, carrots, onions, and egg in curry flavor."},
    {"code": "SP9", "name": "Crispy Prawns", "price": 9.75, "category": "Specials", "spicy": False, "desc": "Six pieces, served with two dipping sauces."},
    {"code": "SP10", "name": "Spicy Sambal Chicken & Crispy Prawns", "price": 22.95, "category": "Specials", "spicy": True, "desc": "Sliced white meat chicken sauteed in authentic chili sauce with crispy prawns."},
    {"code": "SP11", "name": "Sesame Crusted Salmon Fillets", "price": 20.95, "category": "Specials", "spicy": False, "desc": "Salmon fillets served in Thai sauce over vegetables."},
    {"code": "SP12", "name": "Spicy Mongolian Beef", "price": 20.95, "category": "Specials", "spicy": True, "desc": "Official website special, marked hot and spicy."},
    {"code": "SP13", "name": "Basil Chicken and Scallops", "price": 20.95, "category": "Specials", "spicy": True, "desc": "Official website special, marked hot and spicy."},
    {"code": "SP14", "name": "Golden Ginger Tofu", "price": 14.95, "category": "Specials", "spicy": False, "desc": "Official website special."},
    {"code": "SP15", "name": "Spicy Thai Kway Teow Chicken, Shrimp or Beef", "price": 12.95, "category": "Specials", "spicy": True, "desc": "Broad noodles stir-fried with basil, eggs, onions, carrots, and peppers."},
]


LUNCHEON_SPECIALS = [
    {"code": "LS1", "name": "Sauteed Mixed Vegetables (Lunch Special)", "price": 9.25, "category": "Luncheon Specials", "spicy": False, "desc": "Choice of soup and rice included."},
    {"code": "LS2", "name": "Eggplant with Garlic Sauce (Lunch Special)", "price": 9.25, "category": "Luncheon Specials", "spicy": True, "desc": "Choice of soup and rice included."},
    {"code": "LS3", "name": "Dried Sauteed String Beans (Lunch Special)", "price": 9.25, "category": "Luncheon Specials", "spicy": True, "desc": "Choice of soup and rice included."},
    {"code": "LS4", "name": "Shredded Pork with Garlic Sauce (Lunch Special)", "price": 9.25, "category": "Luncheon Specials", "spicy": True, "desc": "Choice of soup and rice included."},
    {"code": "LS5", "name": "Beef with Broccoli (Lunch Special)", "price": 9.75, "category": "Luncheon Specials", "spicy": False, "desc": "Choice of soup and rice included."},
    {"code": "LS6", "name": "Pepper Steak (Lunch Special)", "price": 9.75, "category": "Luncheon Specials", "spicy": False, "desc": "Choice of soup and rice included."},
    {"code": "LS7", "name": "Shredded Beef with Garlic Sauce (Lunch Special)", "price": 9.75, "category": "Luncheon Specials", "spicy": True, "desc": "Choice of soup and rice included."},
    {"code": "LS8", "name": "Chicken Chow Mein (Lunch Special)", "price": 9.55, "category": "Luncheon Specials", "spicy": False, "desc": "Choice of soup and rice included."},
    {"code": "LS9", "name": "Chicken with Broccoli (Lunch Special)", "price": 9.55, "category": "Luncheon Specials", "spicy": False, "desc": "Choice of soup and rice included."},
    {"code": "LS10", "name": "Sweet and Sour Chicken (Lunch Special)", "price": 9.55, "category": "Luncheon Specials", "spicy": False, "desc": "Choice of soup and rice included."},
    {"code": "LS11", "name": "Chicken with Garlic Sauce (Lunch Special)", "price": 9.55, "category": "Luncheon Specials", "spicy": True, "desc": "Choice of soup and rice included."},
    {"code": "LS12", "name": "Chicken with Cashew or Walnut (Lunch Special)", "price": 9.55, "category": "Luncheon Specials", "spicy": False, "desc": "Choice of soup, rice, and cashew or walnut."},
    {"code": "LS13", "name": "Sesame Chicken (Lunch Special)", "price": 9.55, "category": "Luncheon Specials", "spicy": False, "desc": "Choice of soup and rice. White meat is +$1.00."},
    {"code": "LS14", "name": "General Tso's Chicken (Lunch Special)", "price": 9.55, "category": "Luncheon Specials", "spicy": True, "desc": "Choice of soup and rice. White meat is +$1.00."},
    {"code": "LS15", "name": "Shrimp with Broccoli and Cauliflower (Lunch Special)", "price": 9.75, "category": "Luncheon Specials", "spicy": False, "desc": "Choice of soup and rice included."},
    {"code": "LS16", "name": "Shrimp with Garlic Sauce (Lunch Special)", "price": 9.75, "category": "Luncheon Specials", "spicy": True, "desc": "Choice of soup and rice included."},
    {"code": "LS17", "name": "Shrimp with Cashew or Walnut (Lunch Special)", "price": 9.75, "category": "Luncheon Specials", "spicy": False, "desc": "Choice of soup, rice, and cashew or walnut."},
    {"code": "LS18", "name": "Shrimp with Black Bean Sauce (Lunch Special)", "price": 9.75, "category": "Luncheon Specials", "spicy": False, "desc": "Choice of soup and rice included."},
    {"code": "LS19", "name": "Jumbo Shrimp with Lobster Sauce (Lunch Special)", "price": 10.55, "category": "Luncheon Specials", "spicy": False, "desc": "Choice of soup and rice included."},
    {"code": "LS20", "name": "Scallops with Black Bean Sauce (Lunch Special)", "price": 10.55, "category": "Luncheon Specials", "spicy": False, "desc": "Choice of soup and rice included."},
    {"code": "LS21", "name": "Scallops with Garlic Sauce (Lunch Special)", "price": 10.55, "category": "Luncheon Specials", "spicy": True, "desc": "Choice of soup and rice included."},
    {"code": "LS22", "name": "Curry Chicken (Lunch Special)", "price": 10.55, "category": "Luncheon Specials", "spicy": True, "desc": "Boneless white meat chicken with vegetables. Choice of soup and rice included."},
    {"code": "LS23", "name": "Mei Fun, Chow Fun or Lo Mein (Lunch Special)", "price": 9.55, "category": "Luncheon Specials", "spicy": False, "desc": "Not including rice. Choice of soup, noodle type, and protein."},
    {"code": "LS24", "name": "Roast Duck Over Rice (Lunch Special)", "price": 11.25, "category": "Luncheon Specials", "spicy": False, "desc": "Choice of soup included. Rice is fixed in the dish name."},
    {"code": "LS25", "name": "Seafood with Choy Sum (Lunch Special)", "price": 9.75, "category": "Luncheon Specials", "spicy": False, "desc": "Choice of soup and rice included."},
    {"code": "LS26", "name": "Shredded Beef with String Beans (Lunch Special)", "price": 9.75, "category": "Luncheon Specials", "spicy": False, "desc": "Choice of soup and rice included."},
    {"code": "LS27", "name": "Beef with Ginger and Scallions (Lunch Special)", "price": 9.75, "category": "Luncheon Specials", "spicy": False, "desc": "Choice of soup and rice included."},
    {"code": "LS28", "name": "Salmon Fillets with Ginger and Scallions (Lunch Special)", "price": 11.55, "category": "Luncheon Specials", "spicy": False, "desc": "Choice of soup and rice included."},
    {"code": "LS29", "name": "Salmon Fillets with Choy Sum or Tofu (Lunch Special)", "price": 11.55, "category": "Luncheon Specials", "spicy": False, "desc": "Choice of soup, rice, and choy sum or tofu."},
    {"code": "LS30", "name": "Salmon Fillets with Eggplant (Lunch Special)", "price": 11.55, "category": "Luncheon Specials", "spicy": True, "desc": "Choice of soup and rice included."},
]


NOODLES = [
    {"code": "N1", "name": "Fried Kway Teow", "price": 12.95, "category": "Noodle", "spicy": False, "desc": "Famous Malaysian stir-fried flat rice noodles with shrimp, squid, bean sprouts, and eggs in homemade soy sauce."},
    {"code": "N2", "name": "Seafood Chow Fun (Cantonese Style)", "price": 13.95, "category": "Noodle", "spicy": False, "desc": "Pan-fried flat rice noodles topped with seafood and vegetables in egg sauce."},
    {"code": "N3", "name": "Chow Fun", "price": 11.75, "category": "Noodle", "spicy": False, "desc": "Choice of chicken, pork, or vegetable. Beef or shrimp is +$0.75."},
    {"code": "N4", "name": "Mei Fun", "price": 11.75, "category": "Noodle", "spicy": False, "desc": "Choice of chicken, pork, or vegetable. Beef or shrimp is +$0.75."},
    {"code": "N5", "name": "Lo Mein", "price": 7.75, "category": "Noodle", "spicy": False, "desc": "Choice of protein and size. Beef or shrimp is +$0.20. Large is +$4.00."},
    {"code": "N6", "name": "Singapore Chow Mei Fun", "price": 12.95, "category": "Noodle", "spicy": True, "desc": "Stir-fried mei fun with shrimp, chicken, bean sprouts, carrots, onions, and eggs in curry flavor."},
    {"code": "N7", "name": "Pad Thai", "price": 12.95, "category": "Noodle", "spicy": False, "desc": "Choice of chicken, shrimp, or vegetable. Stir-fried noodles with tofu and vegetables topped with ground peanuts."},
    {"code": "N8", "name": "Seafood Pan Fried Noodles", "price": 18.25, "category": "Noodle", "spicy": False, "desc": "Pan-fried noodles with seafood."},
    {"code": "N9", "name": "Pan Fried Noodles", "price": 14.25, "category": "Noodle", "spicy": False, "desc": "Choice of chicken, beef, or shrimp. Beef or shrimp is +$1.00."},
    {"code": "N10", "name": "Vegetable Pan Fried Noodles", "price": 13.25, "category": "Noodle", "spicy": False, "desc": "Pan-fried noodles with vegetables."},
]


NOODLE_SOUPS = [
    {"code": "NS1", "name": "Tom Yum Seafood Mei Fun Soup", "price": 11.95, "category": "Noodle Soup", "spicy": True, "desc": "Tom yum seafood mei fun soup."},
    {"code": "NS2", "name": "Seafood Curry Noodle Soup", "price": 11.95, "category": "Noodle Soup", "spicy": True, "desc": "Choice of mei fun or chow fun."},
    {"code": "NS3", "name": "Seafood Noodle Soup", "price": 11.55, "category": "Noodle Soup", "spicy": False, "desc": "Choice of mei fun or chow fun."},
    {"code": "NS4", "name": "Roast Duck Noodle Soup", "price": 11.55, "category": "Noodle Soup", "spicy": False, "desc": "Choice of mei fun or chow fun."},
    {"code": "NS5", "name": "Steamed Dumpling Noodle Soup", "price": 10.25, "category": "Noodle Soup", "spicy": False, "desc": "Choice of mei fun or chow fun."},
]


RICES = [
    {"code": "R1", "name": "House Special Fried Rice", "price": 7.95, "category": "Rice", "spicy": False, "desc": "Small $7.95, large +$4.00."},
    {"code": "R2", "name": "Yang Chow Fried Rice", "price": 7.95, "category": "Rice", "spicy": False, "desc": "Small $7.95, large +$4.00."},
    {"code": "R3", "name": "Vegetable Fried Rice", "price": 7.75, "category": "Rice", "spicy": False, "desc": "Small $7.75, large +$3.50."},
    {"code": "R4", "name": "Fried Rice", "price": 7.75, "category": "Rice", "spicy": False, "desc": "Choice of chicken or roast pork. Large is +$3.50."},
    {"code": "R5", "name": "Fried Rice with Beef or Shrimp", "price": 7.95, "category": "Rice", "spicy": False, "desc": "Choice of beef or shrimp. Large is +$4.00."},
    {"code": "R6", "name": "Salt Fish with Chicken Fried Rice", "price": 8.75, "category": "Rice", "spicy": False, "desc": "Small $8.75, large +$6.20."},
]


CHOW_MEIN = [
    {"code": "CM1", "name": "Chicken Chow Mein", "price": 8.25, "category": "Chow Mein", "spicy": False, "desc": "Small $8.25, large +$4.70."},
    {"code": "CM2", "name": "Shrimp Chow Mein", "price": 8.25, "category": "Chow Mein", "spicy": False, "desc": "Small $8.25, large +$4.70."},
    {"code": "CM3", "name": "Subgum Chow Mein", "price": 8.25, "category": "Chow Mein", "spicy": False, "desc": "Small $8.25, large +$4.70."},
]


SPECIAL_DIET = [
    {"code": "SD1", "name": "Steamed Mixed Garden Vegetables", "price": 11.95, "category": "Special Diet Menu", "spicy": False, "desc": "Served without sugar, salt, and cornstarch."},
    {"code": "SD2", "name": "Steamed String Beans, Broccoli and Zucchini", "price": 11.95, "category": "Special Diet Menu", "spicy": False, "desc": "Served without sugar, salt, and cornstarch."},
    {"code": "SD3", "name": "Steamed White Meat Chicken with Broccoli and Cauliflower", "price": 12.95, "category": "Special Diet Menu", "spicy": False, "desc": "Served without sugar, salt, and cornstarch."},
    {"code": "SD4", "name": "Steamed Jumbo Shrimp with Broccoli and Cauliflower", "price": 16.95, "category": "Special Diet Menu", "spicy": False, "desc": "Served without sugar, salt, and cornstarch."},
    {"code": "SD5", "name": "Steamed Broccoli with Tofu", "price": 11.95, "category": "Special Diet Menu", "spicy": False, "desc": "Served without sugar, salt, and cornstarch."},
    {"code": "SD6", "name": "Steamed Sliced Chicken with Mixed Vegetables", "price": 13.95, "category": "Special Diet Menu", "spicy": False, "desc": "Served without sugar, salt, and cornstarch."},
    {"code": "SD7", "name": "Steamed Jumbo Shrimp and White Meat Chicken with String Beans, Carrots, Cauliflower and Broccoli", "price": 17.95, "category": "Special Diet Menu", "spicy": False, "desc": "Served without sugar, salt, and cornstarch."},
    {"code": "SD8", "name": "Steamed Jumbo Shrimp, Scallop with Mixed Vegetables", "price": 17.95, "category": "Special Diet Menu", "spicy": False, "desc": "Served without sugar, salt, and cornstarch."},
]


FISH = [
    {"code": "FI1", "name": "Salmon Fillet with Mix Vegetables", "price": 19.75, "category": "Fish", "spicy": False, "desc": "Salmon fillet with mixed vegetables."},
    {"code": "FI2", "name": "Fish Fillet Thai Style", "price": 19.75, "category": "Fish", "spicy": True, "desc": "Crispy flounder fillets in Thai sauce over steamed vegetables."},
    {"code": "FI3", "name": "House Special Fish Fillet", "price": 17.75, "category": "Fish", "spicy": True, "desc": "Crispy fish fillets with vegetables in garlic sauce."},
    {"code": "FI4", "name": "Fish Fillet with Black Bean Sauce", "price": 17.75, "category": "Fish", "spicy": False, "desc": "Fish fillet with black bean sauce."},
    {"code": "FI5", "name": "Crispy Whole Fish Hunan Style", "price": 0.0, "category": "Fish", "spicy": True, "desc": "Seasonal price. Human confirmation required.", "seasonal": True},
    {"code": "FI6", "name": "Crispy Whole Fish Thai Style", "price": 0.0, "category": "Fish", "spicy": True, "desc": "Seasonal price. Human confirmation required.", "seasonal": True},
    {"code": "FI7", "name": "Crispy Whole Fish with Chili Sauce", "price": 0.0, "category": "Fish", "spicy": True, "desc": "Seasonal price. Human confirmation required.", "seasonal": True},
]


VEGETABLE_TOFU = [
    {"code": "V1", "name": "Sauteed Mix Vegetable", "price": 11.95, "category": "Vegetable/Tofu", "spicy": False, "desc": "Sauteed mixed vegetables."},
    {"code": "V2", "name": "Broccoli with Garlic Sauce", "price": 11.95, "category": "Vegetable/Tofu", "spicy": True, "desc": "Broccoli in garlic sauce."},
    {"code": "V3", "name": "Dried Sauteed String Beans", "price": 11.95, "category": "Vegetable/Tofu", "spicy": True, "desc": "Dried sauteed string beans."},
    {"code": "V4", "name": "Sauteed Chinese Broccoli with Fresh Garlic", "price": 13.75, "category": "Vegetable/Tofu", "spicy": False, "desc": "Chinese broccoli with fresh garlic."},
    {"code": "V5", "name": "Chinese Eggplant with Garlic Sauce", "price": 13.75, "category": "Vegetable/Tofu", "spicy": True, "desc": "Chinese eggplant with garlic sauce."},
    {"code": "V6", "name": "Sauteed Chinese Broccoli with Salt Fish", "price": 14.75, "category": "Vegetable/Tofu", "spicy": False, "desc": "Chinese broccoli with salt fish."},
    {"code": "V7", "name": "Chinese Eggplant Belacan", "price": 14.75, "category": "Vegetable/Tofu", "spicy": True, "desc": "Sauteed Chinese eggplant with Malaysian shrimp paste."},
    {"code": "V8", "name": "String Beans Belacan", "price": 14.75, "category": "Vegetable/Tofu", "spicy": True, "desc": "Sauteed string beans with Malaysian shrimp paste."},
    {"code": "V9", "name": "\"Lady Finger\" Belacan", "price": 14.75, "category": "Vegetable/Tofu", "spicy": True, "desc": "Sauteed okra with Malaysian shrimp paste."},
    {"code": "V10", "name": "Kang-Kung Belacan", "price": 14.75, "category": "Vegetable/Tofu", "spicy": True, "desc": "Sauteed Chinese broccoli with Malaysian shrimp paste."},
    {"code": "V11", "name": "Malaysian Buddhist Delight", "price": 14.75, "category": "Vegetable/Tofu", "spicy": False, "desc": "Malaysian Buddhist-style vegetable dish."},
    {"code": "V12", "name": "Curry Vegetable", "price": 14.75, "category": "Vegetable/Tofu", "spicy": True, "desc": "Vegetables in curry sauce."},
    {"code": "V13", "name": "Tofu Home Style", "price": 13.75, "category": "Vegetable/Tofu", "spicy": True, "desc": "Fried tofu with vegetables in tangy spicy sauce."},
    {"code": "V14", "name": "House Special Tofu", "price": 13.75, "category": "Vegetable/Tofu", "spicy": False, "desc": "Small chunks of crispy tofu with cauliflower, string beans, and carrots."},
    {"code": "V15", "name": "Ma Po Tofu", "price": 13.75, "category": "Vegetable/Tofu", "spicy": True, "desc": "Small chunks of tofu with minced pork in brown sauce."},
    {"code": "V16", "name": "Tofu with Shiitake Mushroom", "price": 15.75, "category": "Vegetable/Tofu", "spicy": False, "desc": "Fried tofu braised with shiitake mushrooms, carrots, and string beans."},
]


SIZZLING_PLATTER = [
    {"code": "SZ1", "name": "Jumbo Shrimp and Beef", "price": 19.75, "category": "Sizzling Platter", "spicy": False, "desc": "Sizzling platter."},
    {"code": "SZ2", "name": "Jumbo Shrimp with Fresh Mushroom", "price": 19.75, "category": "Sizzling Platter", "spicy": False, "desc": "Sizzling platter."},
    {"code": "SZ3", "name": "Tofu with Vegetables", "price": 15.75, "category": "Sizzling Platter", "spicy": False, "desc": "Sizzling platter."},
    {"code": "SZ4", "name": "Scallop and Chicken", "price": 19.75, "category": "Sizzling Platter", "spicy": False, "desc": "Sizzling platter."},
    {"code": "SZ5", "name": "Salmon Fillet with Pineapple and Vegetables", "price": 19.75, "category": "Sizzling Platter", "spicy": False, "desc": "Sizzling platter."},
]


BEEF = [
    {"code": "B1", "name": "Beef with Broccoli", "price": 15.25, "category": "Beef", "spicy": False, "desc": "Beef with broccoli."},
    {"code": "B2", "name": "Shredded Beef with Garlic Sauce", "price": 15.25, "category": "Beef", "spicy": True, "desc": "Shredded beef with garlic sauce."},
    {"code": "B3", "name": "Pepper Steak", "price": 15.25, "category": "Beef", "spicy": False, "desc": "Pepper steak."},
    {"code": "B4", "name": "Shredded Beef with Hot Chili Peppers", "price": 21.75, "category": "Beef", "spicy": True, "desc": "Shredded beef with hot chili peppers."},
    {"code": "B5", "name": "Orange Beef", "price": 20.75, "category": "Beef", "spicy": True, "desc": "Orange beef."},
    {"code": "B6", "name": "Sesame Beef", "price": 20.75, "category": "Beef", "spicy": False, "desc": "Sesame beef."},
    {"code": "B7", "name": "Shredded Beef with Chinese Broccoli", "price": 18.55, "category": "Beef", "spicy": False, "desc": "Shredded beef with Chinese broccoli."},
    {"code": "B8", "name": "Crispy Beef with Pineapple", "price": 20.75, "category": "Beef", "spicy": True, "desc": "Crispy beef with pineapple."},
    {"code": "B9", "name": "Basil Beef", "price": 20.75, "category": "Beef", "spicy": True, "desc": "Basil beef."},
]


PORK = [
    {"code": "P1", "name": "Moo Shu Pork (with Two Pancakes)", "price": 13.55, "category": "Pork", "spicy": False, "desc": "Includes two pancakes. Extra pancakes are $0.30 each."},
    {"code": "P2", "name": "Shredded Pork with Garlic Sauce", "price": 13.55, "category": "Pork", "spicy": True, "desc": "Shredded pork with garlic sauce."},
    {"code": "P3", "name": "Shredded Pork Szechuan Style", "price": 13.55, "category": "Pork", "spicy": True, "desc": "Sauteed shredded pork with dried tofu, carrots, and scallions."},
    {"code": "P4", "name": "Boneless Pork Chops Peking Style", "price": 13.55, "category": "Pork", "spicy": False, "desc": "Boneless pork chops Peking style."},
    {"code": "P5", "name": "Boneless Pork Chops with Peppercorns and Chili Peppers", "price": 13.55, "category": "Pork", "spicy": False, "desc": "Boneless pork chops with peppercorns and chili peppers."},
    {"code": "P6", "name": "Shredded Pork with String Beans", "price": 13.55, "category": "Pork", "spicy": False, "desc": "Sauteed string beans with shredded pork and carrots."},
]


SEAFOOD = [
    {"code": "SF1", "name": "Golden Ginger Prawns", "price": 18.55, "category": "Seafood", "spicy": False, "desc": "Golden jumbo shrimp and young ginger with string beans in light tangy sauce."},
    {"code": "SF2", "name": "Jumbo Shrimp with Okra", "price": 18.55, "category": "Seafood", "spicy": True, "desc": "Sauteed jumbo shrimp with okra in Malaysian shrimp paste sauce."},
    {"code": "SF3", "name": "Shrimp with Garlic Sauce", "price": 15.55, "category": "Seafood", "spicy": True, "desc": "Shrimp with garlic sauce."},
    {"code": "SF4", "name": "Shrimp with Cashew or Walnuts", "price": 15.55, "category": "Seafood", "spicy": False, "desc": "Shrimp with cashew or walnuts."},
    {"code": "SF5", "name": "Shrimp with Black Bean Sauce", "price": 15.55, "category": "Seafood", "spicy": False, "desc": "Shrimp with black bean sauce."},
    {"code": "SF6", "name": "Jumbo Shrimp with Lobster Sauce", "price": 17.25, "category": "Seafood", "spicy": False, "desc": "Jumbo shrimp with lobster sauce."},
    {"code": "SF7", "name": "Jumbo Shrimp with Broccoli/Cauliflower", "price": 17.25, "category": "Seafood", "spicy": False, "desc": "Jumbo shrimp with broccoli and cauliflower."},
    {"code": "SF8", "name": "Jumbo Shrimp with Ginger/Scallion", "price": 18.25, "category": "Seafood", "spicy": False, "desc": "Jumbo shrimp with ginger and scallion."},
    {"code": "SF9", "name": "Lover's Prawns", "price": 18.25, "category": "Seafood", "spicy": True, "desc": "Prawns with fresh pineapple, red bell peppers, and onions in black bean sauce."},
    {"code": "SF10", "name": "Aromatic Prawns", "price": 18.25, "category": "Seafood", "spicy": False, "desc": "Crispy coated jumbo shrimp in light fruit sauce."},
    {"code": "SF11", "name": "Sesame Crispy Prawn", "price": 18.25, "category": "Seafood", "spicy": False, "desc": "Sesame crispy prawn."},
    {"code": "SF12", "name": "House Special Crispy Squid", "price": 16.25, "category": "Seafood", "spicy": True, "desc": "Fresh squid lightly fried with bell peppers and zucchini in garlic sauce."},
    {"code": "SF13", "name": "Fried Squid with Peppercorn and Chili Pepper", "price": 16.55, "category": "Seafood", "spicy": False, "desc": "Fried squid with peppercorn and chili pepper."},
    {"code": "SF14", "name": "Scallop with Black Bean Sauce", "price": 17.55, "category": "Seafood", "spicy": False, "desc": "Scallop with black bean sauce."},
    {"code": "SF15", "name": "Scallop with Garlic Sauce", "price": 17.55, "category": "Seafood", "spicy": True, "desc": "Scallop with garlic sauce."},
    {"code": "SF16", "name": "Spicy Sambal Squid", "price": 17.55, "category": "Seafood", "spicy": True, "desc": "Sauteed squid in authentic chili sauce with onions, carrots, and green peppers."},
    {"code": "SF17", "name": "Seafood Trio", "price": 18.25, "category": "Seafood", "spicy": False, "desc": "Jumbo shrimp, scallops, squid, and vegetables in light sauce."},
]


APPETIZERS = [
    {"code": "A1", "name": "Egg Roll", "price": 2.55, "category": "Appetizers", "spicy": False, "desc": "Egg roll."},
    {"code": "A2", "name": "Vegetable Roll", "price": 2.55, "category": "Appetizers", "spicy": False, "desc": "Vegetable roll."},
    {"code": "A3", "name": "BBQ Spareribs", "price": 10.95, "category": "Appetizers", "spicy": False, "desc": "Small $10.95, large +$5.80."},
    {"code": "A4", "name": "Boneless Spareribs", "price": 10.95, "category": "Appetizers", "spicy": False, "desc": "Small $10.95, large +$5.80."},
    {"code": "A5", "name": "Fried Chicken Wings", "price": 8.75, "category": "Appetizers", "spicy": False, "desc": "Malaysian style, tender wings with lemongrass flavor."},
    {"code": "A6", "name": "Malaysia Satay", "price": 9.95, "category": "Appetizers", "spicy": False, "desc": "Marinated chicken or beef on skewers served with peanut sauce."},
    {"code": "A7", "name": "Malaysia Fried Wonton", "price": 8.25, "category": "Appetizers", "spicy": False, "desc": "Wontons sauteed."},
    {"code": "A8", "name": "Cheese Wonton with Real Crabmeat", "price": 9.25, "category": "Appetizers", "spicy": False, "desc": "Cheese wonton with real crabmeat."},
    {"code": "A9", "name": "Sesame Dumplings in Hot Sauce", "price": 8.75, "category": "Appetizers", "spicy": True, "desc": "Sesame dumplings in hot sauce."},
    {"code": "A10", "name": "Cold Noodle with Sesame Sauce", "price": 11.25, "category": "Appetizers", "spicy": False, "desc": "Cold noodle with sesame sauce."},
    {"code": "A11", "name": "Minced Chicken in Lettuce Wrap", "price": 11.25, "category": "Appetizers", "spicy": False, "desc": "Minced chicken in lettuce wrap."},
    {"code": "A12", "name": "Sesame Vegetable Dumplings in Hot Sauce", "price": 8.75, "category": "Appetizers", "spicy": True, "desc": "Sesame vegetable dumplings in hot sauce."},
    {"code": "A13", "name": "Coconut Prawns (Four Prawns)", "price": 11.75, "category": "Appetizers", "spicy": False, "desc": "Coconut prawns, four prawns."},
    {"code": "A14", "name": "Steamed Chicken Dumplings", "price": 8.75, "category": "Appetizers", "spicy": False, "desc": "Steamed chicken dumplings."},
    {"code": "A15", "name": "Steamed Pork Dumplings", "price": 8.75, "category": "Appetizers", "spicy": False, "desc": "Steamed pork dumplings."},
    {"code": "A16", "name": "Seafood Dumplings", "price": 9.75, "category": "Appetizers", "spicy": False, "desc": "Seafood dumplings."},
]


SOUPS = [
    {"code": "S1", "name": "Wonton Soup", "price": 3.75, "category": "Soup", "spicy": False, "desc": "Small $3.75, large +$1.50."},
    {"code": "S2", "name": "Hot and Sour Soup", "price": 3.75, "category": "Soup", "spicy": True, "desc": "Small $3.75, large +$1.50."},
    {"code": "S3", "name": "Egg Drop Soup", "price": 3.75, "category": "Soup", "spicy": False, "desc": "Small $3.75, large +$1.50."},
    {"code": "S4", "name": "Chicken Noodle Soup", "price": 3.75, "category": "Soup", "spicy": False, "desc": "Small $3.75, large +$1.50."},
    {"code": "S5", "name": "Vegetable with Tofu Soup", "price": 8.25, "category": "Soup", "spicy": False, "desc": "Vegetable with tofu soup."},
    {"code": "S6", "name": "Chicken and Corn Soup", "price": 8.25, "category": "Soup", "spicy": False, "desc": "Chicken and corn soup."},
    {"code": "S7", "name": "Steamed Dumpling Soup", "price": 8.25, "category": "Soup", "spicy": False, "desc": "Steamed dumpling soup."},
    {"code": "S8", "name": "Tom Yum Soup", "price": 10.75, "category": "Soup", "spicy": True, "desc": "Seafood and vegetables, Thai style."},
    {"code": "S9", "name": "Steamed Vegetable Dumpling Soup", "price": 8.25, "category": "Soup", "spicy": False, "desc": "Steamed vegetable dumpling soup."},
    {"code": "S10", "name": "Vegetable Hot and Sour Soup", "price": 8.25, "category": "Soup", "spicy": True, "desc": "Vegetable hot and sour soup."},
]


POULTRY = [
    {"code": "PL1", "name": "Sliced Chicken with Broccoli", "price": 13.75, "category": "Poultry", "spicy": False, "desc": "Sliced chicken with broccoli."},
    {"code": "PL2", "name": "Shredded Chicken with Garlic Sauce", "price": 13.75, "category": "Poultry", "spicy": True, "desc": "Shredded chicken with garlic sauce."},
    {"code": "PL3", "name": "Diced Chicken with Cashew or Walnuts", "price": 13.75, "category": "Poultry", "spicy": False, "desc": "Diced chicken with cashew or walnuts."},
    {"code": "PL4", "name": "Tangy and Spicy Diced Chicken", "price": 13.75, "category": "Poultry", "spicy": True, "desc": "Tangy and spicy diced chicken."},
    {"code": "PL5", "name": "Sweet and Sour Chicken", "price": 13.75, "category": "Poultry", "spicy": False, "desc": "Sweet and sour chicken."},
    {"code": "PL6", "name": "Sesame Chicken", "price": 14.25, "category": "Poultry", "spicy": False, "desc": "Regular $14.25, white meat +$1.50."},
    {"code": "PL7", "name": "General Tso's Chicken", "price": 14.25, "category": "Poultry", "spicy": True, "desc": "Regular $14.25, white meat +$1.50."},
    {"code": "PL8", "name": "Sliced Chicken with Mix Vegetables", "price": 14.25, "category": "Poultry", "spicy": False, "desc": "Sliced chicken with mixed vegetables."},
    {"code": "PL9", "name": "Moo Shu Chicken (with Two Pancakes)", "price": 14.25, "category": "Poultry", "spicy": False, "desc": "Includes two pancakes. Extra pancakes are $0.30 each."},
    {"code": "PL10", "name": "Orange Chicken", "price": 15.75, "category": "Poultry", "spicy": True, "desc": "Orange chicken."},
    {"code": "PL11", "name": "Lover's Chicken", "price": 15.75, "category": "Poultry", "spicy": True, "desc": "Sliced white meat chicken with fresh pineapple, red bell peppers, and onions in black bean sauce."},
    {"code": "PL12", "name": "Golden Ginger Chicken", "price": 15.75, "category": "Poultry", "spicy": False, "desc": "Golden white meat chicken with young ginger and string beans in a light tangy sauce."},
    {"code": "PL13", "name": "Curry Chicken", "price": 15.75, "category": "Poultry", "spicy": True, "desc": "Boneless white meat chicken with vegetables."},
    {"code": "PL14", "name": "Basil Chicken", "price": 16.25, "category": "Poultry", "spicy": True, "desc": "Basil chicken."},
    {"code": "PL15", "name": "Spicy Diced Chicken and Shrimp", "price": 16.25, "category": "Poultry", "spicy": True, "desc": "Spicy diced chicken and shrimp."},
    {"code": "PL16", "name": "House Special Roast Duck (Half)", "price": 19.75, "category": "Poultry", "spicy": False, "desc": "House special roast duck, half duck."},
    {"code": "PL17", "name": "Oriental Duck", "price": 20.95, "category": "Poultry", "spicy": False, "desc": "Homemade boneless duck served with garden vegetables."},
]


MENU = (
    SPECIALS
    + LUNCHEON_SPECIALS
    + NOODLES
    + NOODLE_SOUPS
    + RICES
    + CHOW_MEIN
    + SPECIAL_DIET
    + FISH
    + VEGETABLE_TOFU
    + SIZZLING_PLATTER
    + BEEF
    + PORK
    + SEAFOOD
    + APPETIZERS
    + SOUPS
    + POULTRY
)


def _normalize(text: str) -> str:
    """Normalize text for code/name matching."""
    text = text.lower().replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return " ".join(text.split())


def _register_alias(lookup: dict[str, dict], alias: str, item: dict) -> None:
    normalized = _normalize(alias)
    if normalized:
        lookup[normalized] = item


_ITEM_LOOKUP: dict[str, dict] = {}
for _item in MENU:
    _register_alias(_ITEM_LOOKUP, _item["code"], _item)
    _register_alias(_ITEM_LOOKUP, _item["name"], _item)

    # Help the matcher with shortened names like "sesame chicken" or "roast duck".
    if "(" in _item["name"]:
        _register_alias(_ITEM_LOOKUP, _item["name"].split("(", 1)[0].strip(), _item)
    if " or " in _item["name"]:
        for _part in _item["name"].split(" or "):
            _register_alias(_ITEM_LOOKUP, _part.strip(), _item)


def find_item(query: str) -> list[dict]:
    """
    Find menu items matching a query. Returns menu hits sorted by relevance.

    Behavior mirrors the KiKKO menu module:
    - exact code match returns immediately
    - exact normalized name match returns immediately
    - substring match next
    - fuzzy matching last
    """
    norm_query = _normalize(query)
    if not norm_query:
        return []

    if norm_query in _ITEM_LOOKUP:
        return [_ITEM_LOOKUP[norm_query]]

    exact_name_matches = [item for item in MENU if _normalize(item["name"]) == norm_query]
    if exact_name_matches:
        return exact_name_matches[:1]

    substring_matches = []
    for item in MENU:
        norm_name = _normalize(item["name"])
        if norm_query in norm_name or norm_name in norm_query:
            substring_matches.append(item)
    if len(substring_matches) == 1:
        return substring_matches

    scored: list[tuple[dict, float]] = []
    query_words = set(norm_query.split())
    for item in MENU:
        norm_name = _normalize(item["name"])
        name_words = set(norm_name.split())
        common_words = query_words & name_words
        if common_words:
            score = len(common_words) / max(len(query_words), len(name_words))
            scored.append((item, score))
            continue

        similarity = SequenceMatcher(None, norm_query, norm_name).ratio()
        if similarity > 0.5:
            scored.append((item, similarity))

    scored.sort(key=lambda pair: pair[1], reverse=True)
    if not scored:
        return []
    if len(scored) == 1:
        return [scored[0][0]]

    best_score = scored[0][1]
    return [item for item, score in scored if score >= best_score - 0.2 and score > 0.4]


def get_choices_for_item(code: str) -> list[dict]:
    """Get required choices for a menu item by code."""
    return CHOICE_REQUIREMENTS.get(code.upper(), [])


def is_ramen(code: str) -> bool:
    """Compatibility helper for KiKKO-style ramen checks."""
    return code.upper() in RAMEN_CODES


def format_popular_menu() -> str:
    """Format a short menu summary for help text / SMS fallback."""
    return (
        "Meima Popular Items:\n\n"
        "SPECIALS:\n"
        "SP3 Mango Chicken or Mango Shrimp - from $13.95\n"
        "SP10 Spicy Sambal Chicken & Crispy Prawns - $22.95\n"
        "SP11 Sesame Crusted Salmon Fillets - $20.95\n\n"
        "LUNCHEON SPECIALS (Tue-Sat 11:30AM-3:30PM, except holidays):\n"
        "LS13 Sesame Chicken - $9.55\n"
        "LS14 General Tso's Chicken - $9.55\n"
        "LS24 Roast Duck Over Rice - $11.25\n\n"
        "NOODLES:\n"
        "N1 Fried Kway Teow - $12.95\n"
        "N6 Singapore Chow Mei Fun - $12.95\n"
        "N7 Pad Thai - $12.95\n\n"
        "APPETIZERS:\n"
        "A6 Malaysia Satay - $9.95\n"
        "A10 Cold Noodle with Sesame Sauce - $11.25\n"
        "A16 Seafood Dumplings - $9.75\n\n"
        "HOUSE FAVORITES:\n"
        "PL6 Sesame Chicken - $14.25\n"
        "PL7 General Tso's Chicken - $14.25\n"
        "B1 Beef with Broccoli - $15.25\n"
        "SF1 Golden Ginger Prawns - $18.55\n\n"
        "Reply with the item name or code to start your order.\n"
        "(Full menu at www.meemahnj.com)"
    )
