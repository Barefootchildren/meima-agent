"""
KiKKO Ramen & Poke — Fuzzy Vocabulary Mapping

STT 发音错误对照表 + 上下文感知匹配。
数据来源：真实通话记录的 STT 错误 + 常见口音变体。

用法：
    from kikko_fuzzy_vocab import resolve_menu_text
    result = resolve_menu_text("sous vide", context="base")
    # → {"match": "sushi rice", "confidence": 0.95, "source": "alias"}
"""

# ═══════════════════════════════════════════════════════════════════════════════
# POKE BOWL 选项词库
# ═══════════════════════════════════════════════════════════════════════════════

POKE_BASE = {
    "sushi rice": ["sous vide", "sue she", "su shi", "sushi", "soushi", "sushi rise",
                   "two c no ice", "soushy", "debit",  # call_d31ec: "Debit" → base (sushi rice)
                   "sous", "sou she"],
    "brown rice": ["brown", "braun", "brown rise", "brow rice"],
    "salad": ["sala", "solid", "salat", "side salad"],
}

POKE_PROTEIN = {
    "ahi tuna": ["aci tuna", "ah see tuna", "ah she tuna", "raw tuna", "ahi",
                 "a he tuna", "tuna", "too na", "to na"],
    "spicy tuna": ["spicy tuna", "spicy to na"],
    "salmon": ["saw mon", "sam in", "sam on", "samon", "salmon"],
    "spicy salmon": ["spicy salmon", "spicy saw mon"],
    "chicken": ["chicken", "chick in"],
    "tofu": ["toe foo", "to foo", "tofu", "toe fu", "two foo"],
    "shrimp": ["shrimp"],  # plain shrimp is a separate protein from shrimp tempura
    "shrimp tempura": ["shrimp tempura", "shrimp ten pura", "tempura shrimp",
                       "shrimp temp"],
    "crab": ["crab", "crap", "crab meat"],
}

POKE_MIXIN = {
    "edamame": ["edda mommy", "etta mommy", "emma mommy", "ada mommy",
                "edamame", "head a mommy"],
    "cucumber": ["characters", "character", "care actors", "cue cumber",
                 "q cumber", "cool cumber", "cucumber",
                 "lactose character"],  # call_b1a1aa: "lactose character" → cucumber (or lettuce+cucumber)
    "mango": ["man go", "mongo", "mango", "mon go"],
    "pineapple": ["three code", "tree code", "pine apple", "pineapple",
                  "pine app"],
    "cilantro": ["see lan tro", "salon throw", "cilantro", "sea lawn tro"],
    "jalapeño": ["holla pen yo", "hall a pain yo", "jalapeno", "jalapeño",
                 "hollow pen yo"],
    "spinach": ["spin itch", "spinach", "spin edge"],
    "lettuce": ["letters", "let us", "lattice", "lettuce", "let ice",
                "lactose", "lack toes"],  # "lactose" alone = lettuce
    "carrot": ["carrot", "care it", "carrots", "character", "characters",
               "cats", "ricotta"],  # "character"/"cats" can also be carrot; "ricotta" = carrot
    "sweet corn": ["sweet corn", "corn"],
    "purple onion": ["purple onion", "red onion"],
    "sweet onion": ["sweet onion", "onion"],
}

POKE_SAUCE = {
    "spicy mayo": ["spicy mayo", "spy see my oh", "spicy my oh", "spicy mail"],
    "eel sauce": ["he'll sauce", "heal sauce", "meal sauce", "eel sauce",
                  "hill sauce", "eal sauce", "eel",
                  "neosauce", "neo sauce",  # call_1906aae: "Neosauce" → eel sauce
                  "lio sauce",  # call_b27817: "Lio sauce" → eel sauce
                  "pio sauce"],  # call_b27817: "Pio sauce" → eel sauce
    "sesame ponzu": ["sesame ponzu", "pon zoo", "pon sue", "ponzu",
                     "says me ponzu"],
    "yummy sauce": ["yo sauce", "your sauce", "yummy sauce", "yummy",
                    "yellow sauce", "lio sauce", "pio sauce", "you sauce"],
    "umami shoyu": ["umami shoyu", "show you", "shoyu", "ooh mommy show you"],
    "sriracha aioli": ["sriracha aioli", "sir rocha", "see ra cha",
                       "sriracha", "sri rocha"],
    "sweet chili": ["sweet chili", "sweet chilly", "sweet chile"],
    "wasabi aioli": ["wasabi aioli", "wasabi", "wah sah bee", "wasa bee"],
    "spicy ginger": ["spicy ginger", "spicy gin jer"],
}

POKE_TOPPING = {
    "masago": ["moss ah go", "ma sago", "masago", "masa go"],
    "oshinko": ["oh shin ko", "ocean ko", "oshinko", "oh sheen ko"],
    "sesame seeds": ["sesame seeds", "sesame", "says me seeds"],
    "seaweed salad": ["seaweed salad", "see weed", "seaweed"],
    "avocado": ["avocado", "avo", "avacado"],
    "cream cheese": ["cream cheese", "crim cheese", "cream", "creme cheese"],
    "crab salad": ["crab salad", "crap salad"],
    "wasabi": ["wasabi", "wah sah bee"],
    "pickled ginger": ["pickled ginger", "ginger"],
    "green onion": ["green onion", "scallion"],
    "tomato": ["tomato", "to mah toe"],
}

POKE_CRUNCH = {
    "garlic crisps": ["garlic crisps", "garlic crisp", "garlic", "garlic chips",
                      "garlic onion",
                      "crease",  # call_c75cd1: "crease" → crisps
                      "garlic crease"],
    "wonton crisps": ["wonton crisps", "won ton", "one ton", "wonton chips",
                      "wonton crisp"],
    "onion crisps": ["onion crisps", "onion crisp", "onion chips"],
    "shredded nori": ["shredded nori", "nori", "no ree", "seaweed"],
}

# ═══════════════════════════════════════════════════════════════════════════════
# 主菜单项（非 Poke）
# ═══════════════════════════════════════════════════════════════════════════════

MENU_ITEMS = {
    # Item codes (STT may hear "L10" as "el ten", "R1" as "are one", etc.)
    "tonkotsu ramen": ["tonkotsu", "tonk oh tsu", "tonk a sue", "pork ramen",
                        "r1", "are one", "r one", "r 1"],
    "miso ramen": ["miso", "me so", "meeso", "r3", "are three", "r three"],
    "yummy chicken": ["yummy chicken", "yummy", "r2", "r two", "are two"],
    "korean seafood ramen": ["korean seafood", "korean ramen", "seafood ramen", "r4", "r four", "are four"],
    "kikko special ramen": ["kikko special", "kiko special", "special ramen", "r5", "r five", "are five"],
    "wonton ramen": ["wonton ramen", "won ton ramen", "r6", "r six", "are six"],
    "curry ramen": ["curry ramen", "curry", "r7", "r seven", "are seven"],
    "vegetable ramen": ["vegetable ramen", "veggie ramen", "r8", "r eight", "are eight"],
    "tan tan ramen": ["tan tan", "tantan", "r9", "r nine", "are nine"],
    "beef ramen": ["beef ramen", "beef", "r10", "r ten", "are ten"],
    "kimchi ramen": ["kimchi ramen", "kimchi", "r11", "r eleven", "are eleven"],

    # Appetizers
    "gyoza": ["gyoza", "gyoh zah", "gee oh zah", "jee oh zah", "dumplings",
              "yuzu", "a6", "a six", "a 6"],
    "edamame": ["edamame", "edda mommy"],
    "crab puff": ["crab puff", "crap puff", "a5", "a five", "a five"],
    "takoyaki": ["takoyaki", "octopus ball", "tako yaki", "a9", "a nine", "a nine"],
    "pork katsu": ["pork katsu", "pork cut sue", "pork kat soo", "d7", "d seven", "dee seven", "l5", "l five", "el five"],
    "chicken katsu": ["chicken katsu", "chicken cut sue", "chicken kat soo", "a13", "d6", "d six", "dee six"],
    "tempura shrimp": ["tempura shrimp", "shrimp tempura", "tempura", "a19", "d10", "d ten", "dee ten", "l9", "l nine", "el nine"],
    "popcorn chicken": ["popcorn chicken", "popcorn", "a11", "a eleven", "a eleven"],
    "chashu bun": ["chashu bun", "cha shoe bun", "pork bun", "a15"],
    "spring roll": ["spring roll", "spring rolls", "a3", "a three", "a three"],
    "egg roll": ["egg roll", "egg rolls", "a4", "a four", "a four"],

    # Dinner Special
    "teriyaki chicken": ["teriyaki chicken", "terry yucky chicken", "tear icky chicken",
                         "teh dee ah key chicken",
                         "d1", "d one", "l1", "el one", "l one"],  # D1=dinner, L1=lunch bento
    "teriyaki salmon": ["teriyaki salmon", "terry yucky salmon", "d2", "d two", "dee two", "l2", "l two", "el two"],
    "teriyaki shrimp": ["teriyaki shrimp", "d3", "d three", "dee three", "l4", "l four", "el four"],
    "yakiniku beef": ["yakiniku beef", "yah key nee koo beef", "yakiniku", "d9", "d nine", "dee nine", "l8", "l eight", "el eight"],
    "unagi don": ["unagi don", "oo nah gee don", "eel don", "unagi",
                  "d11", "d eleven", "t eleven", "t11", "t 11",  # D often heard as T
                  "l10", "el ten", "l ten", "l 10"],
    "beef gyudon": ["gyudon", "gee don", "diato", "diatom", "kia", "giado",
                    "gyaru", "keaton", "toyota", "he auto", "keep on", "keto",
                    "gyado", "pizza",
                    "d5", "d five", "l6", "el six", "l six", "l 6"],

    # Poke bowl (整体)
    "poke bowl": ["poke bowl", "pork bowl", "pokka bowl", "poko", "pokeball",
                  "poke", "pokey bowl",
                  "pokbo",   # call_c5a341: "pokbo" → poke bowl
                  "poker",   # call_90e5ca: "poker" → poke
                  "pork",    # call_2bf6ce + others: "pork" alone → poke bowl
                  "pk1", "pk2"],

    # Bubble Tea — each flavor is a separate item
    "bubble tea - original": ["original bubble tea", "original boba", "plain bubble tea", "plain boba", "bt1"],
    "bubble tea - strawberry": ["strawberry bubble tea", "strawberry boba", "strawberry boba tea", "bt9"],
    "bubble tea - taro": ["taro bubble tea", "taro boba", "taro boba tea", "taro", "bt4"],
    "bubble tea - mango": ["mango bubble tea", "mango boba", "mango boba tea", "bt5"],
    "bubble tea - thai tea": ["thai tea bubble tea", "thai tea boba", "thai tea",
                              "tie tea", "thai boba", "bt10"],
    "bubble tea - brown sugar": ["brown sugar bubble tea", "brown sugar boba",
                                  "brown sugar boba tea", "brown sugar", "bt3"],
    "bubble tea - coffee": ["coffee bubble tea", "coffee boba", "coffee boba tea", "bt7"],
    "bubble tea - coconut": ["coconut bubble tea", "coconut boba", "coconut boba tea", "bt8"],
    "bubble tea - cookies & cream": ["cookies and cream bubble tea", "cookies and cream boba",
                                      "cookies cream boba", "oreo bubble tea", "oreo boba", "bt6"],
    "bubble tea - avocado tea": ["avocado tea", "avocado bubble tea", "avocado boba", "bt11"],
    "bubble tea": ["bubble tea", "boba tea", "boba"],  # generic, no flavor specified
    "matcha": ["matcha", "ma cha", "green tea"],

    # Sides
    "miso soup": ["miso soup", "me so soup", "s1", "s one", "s one"],
    "house salad": ["house salad", "s3", "s three", "s three"],
    "kimchi": ["kimchi", "kim chi", "a14", "s5", "s five", "s five"],

    # Rice choices (for dinner/lunch)
    "white rice": ["white rice", "white", "regular rice"],
    "fried rice": ["fried rice", "fry rice", "buy life", "my life",
                   "bye bye", "fri rice"],

    # Fried Rice / Yaki Udon as standalone dishes
    "chicken fried rice": ["chicken fried rice", "f1", "f one"],
    "beef fried rice": ["beef fried rice", "f2", "f two"],
    "shrimp fried rice": ["shrimp fried rice", "f3", "f three"],
    "vegetable fried rice": ["vegetable fried rice", "veggie fried rice", "f4", "f four"],
    "combo fried rice": ["combo fried rice", "f6", "f six"],
    "chicken yaki udon": ["chicken yaki udon", "chicken udon", "f7", "f seven"],
    "beef yaki udon": ["beef yaki udon", "beef udon", "f8", "f eight"],
    "shrimp yaki udon": ["shrimp yaki udon", "shrimp udon", "f9", "f nine"],
    "vegetable yaki udon": ["vegetable yaki udon", "veggie udon", "f10", "f ten"],
    "combo yaki udon": ["combo yaki udon", "combo udon", "f11", "f eleven"],
    # ── Missing codes: Appetizers ──
    "edamame": ["edamame", "edamami", "anime", "adam on me", "a1"],
    "spicy grilled edamame": ["spicy edamame", "grilled edamame", "a2"],
    "agedashi tofu": ["agedashi tofu", "agedashi", "aged dashi", "tofu appetizer", "a7"],
    "jalapeno bomb": ["jalapeno bomb", "jalapeno bombs", "a8"],
    "crispy calamari": ["crispy calamari", "calamari", "a10"],
    "fried shrimp shumai": ["shumai", "shrimp shumai", "fried shumai", "a12"],
    "tempura asparagus": ["tempura asparagus", "asparagus", "a16"],
    "tempura vegetable": ["tempura vegetable", "tempura veggies", "tempura veggie", "a17"],
    "tempura sweet potato": ["tempura sweet potato", "sweet potato tempura", "a18"],
    # ── Missing codes: Beverages ──
    "softdrink": ["softdrink", "soft drink", "soda", "coke", "sprite", "b2"],
    "ice tea": ["ice tea", "iced tea", "b3"],
    "hot tea": ["hot tea", "b4"],
    "bottle water": ["bottle water", "water", "bottled water", "b5"],
    "orange juice": ["orange juice", "oj", "b6"],
    "apple juice": ["apple juice", "b7"],
    "perrier water": ["perrier", "perrier water", "sparkling water", "b8"],
    "japanese soda": ["japanese soda", "ramune", "b9"],
    # ── Missing codes: Dinner ──
    "teriyaki veggie with fried tofu": ["teriyaki veggie", "teriyaki vegetable", "veggie dinner", "d4"],
    "curry chicken": ["curry chicken dinner", "d8"],
    # ── Missing codes: Desserts ──
    "fried ice cream": ["fried ice cream", "dt1"],
    "cheese cake": ["cheesecake", "cheese cake", "dt2"],
    "tempura cheese cake": ["tempura cheesecake", "tempura cheese cake", "dt3"],
    "mochi ice cream combo": ["mochi", "mochi ice cream", "dt4"],
    # ── Missing codes: Fried Rice ──
    "pork chashu fried rice": ["pork chashu fried rice", "chashu fried rice", "f5"],
    # ── Missing codes: Kids ──
    "chicken nugget": ["chicken nuggets", "nuggets", "k1"],
    "fantail shrimp": ["fantail shrimp", "shrimp and fries", "k2"],
    "tempura veggies steamed rice": ["tempura veggies kids", "kids tempura", "k3"],
    "french fries": ["french fries", "fries", "k4"],
    "kid chicken ramen": ["kid ramen", "kids ramen", "kid chicken ramen", "k5"],
    # ── Missing codes: Lunch Bento ──
    "teriyaki tofu lunch": ["teriyaki tofu bento", "tofu bento", "tofu lunch", "l3"],
    "curry chicken lunch": ["curry chicken bento", "curry chicken lunch", "l7"],
    # ── Missing codes: Soup/Salad ──
    "chicken wonton soup": ["chicken wonton soup", "wonton soup", "s2"],
    "seaweed salad": ["seaweed salad", "s4"],
    # ── Missing codes: Ramen Toppings ──
    "green onion": ["green onion", "scallion", "t1"],
    "fried onion": ["fried onion", "crispy onion", "t2"],
    "sweet corn topping": ["sweet corn topping", "corn topping", "t3"],
    "broccoli topping": ["broccoli topping", "t4"],
    "kikurage": ["kikurage", "wood ear mushroom", "wood ear", "t5"],
    "bamboo shoots": ["bamboo shoots", "bamboo", "t6"],
    "dried seaweed nori": ["nori", "dried seaweed", "seaweed nori", "t7"],
    "fish cake": ["fish cake", "narutomaki", "naruto", "t8"],
    "spinach topping": ["spinach topping", "t9"],
    "seasoned egg": ["seasoned egg", "ramen egg", "soft boiled egg", "ajitama", "t10"],
    "pork chashu topping": ["pork chashu", "chashu", "extra chashu", "t12"],
    "wonton topping": ["wonton", "chicken wonton", "t13"],
    "shrimp topping": ["shrimp topping", "extra shrimp", "t14"],
    "noodles refill": ["noodle refill", "extra noodles", "t15"],
    "extra soup": ["extra soup", "extra broth", "t16"],
    "beef briskets": ["beef brisket", "brisket", "t17"],
    "crab meat topping": ["crab meat", "extra crab", "t18"],
}

# ═══════════════════════════════════════════════════════════════════════════════
# Poke 尺寸
# ═══════════════════════════════════════════════════════════════════════════════

POKE_SIZE = {
    "regular": ["regular", "small", "normal", "two scoops", "2 scoops",
                "two proteins", "2 proteins", "two spoons", "2 spoons"],
    "large": ["large", "big", "three scoops", "3 scoops",
              "three proteins", "3 proteins", "the big one",
              "three spoons", "3 spoons",
              "three spoons of", "3 spoons of",  # "three spoons of tofu" 开头
              "root three",
              "large root three"],
}

# ═══════════════════════════════════════════════════════════════════════════════
# 非菜单词映射（ordering intent, text/phone choice）
# ═══════════════════════════════════════════════════════════════════════════════

ORDERING_INTENT = {
    "text": ["text", "tax", "pet", "tat", "tech", "tacks",
             "message", "massage", "mess age",
             "text message", "text order", "by text", "sms"],
    "phone": ["phone", "talk", "speak", "voice", "call",
              "over the phone", "by phone"],
    "order": ["order", "place an order", "i want to order"],
    "reservation": ["reservation", "reserve", "book a table", "table for"],
    "manager": ["manager", "speak to manager", "talk to someone"],
}

# ═══════════════════════════════════════════════════════════════════════════════
# 上下文 → 词库映射
# ═══════════════════════════════════════════════════════════════════════════════

CONTEXT_VOCAB = {
    "base": POKE_BASE,
    "protein": POKE_PROTEIN,
    "mixin": POKE_MIXIN,
    "sauce": POKE_SAUCE,
    "topping": POKE_TOPPING,
    "crunch": POKE_CRUNCH,
    "size": POKE_SIZE,
    "menu": MENU_ITEMS,
    "intent": ORDERING_INTENT,
}

# ═══════════════════════════════════════════════════════════════════════════════
# 多词组合映射（客户一句话里包含多个选项）
# ═══════════════════════════════════════════════════════════════════════════════

# 当 STT 把多个词糊在一起时的拆分映射
COMPOUND_ALIASES = {
    "lactose character": ["lettuce", "cucumber"],          # call_b1a1aa
    "character and letters": ["cucumber", "lettuce"],      # call_92a9b9
    "characters and letters": ["cucumber", "lettuce"],
    "black shoes": ["edamame"],                            # call_92a9b9 (unconfirmed but likely)
    "bathroom street": ["large"],                          # call_92a9b9: customer meant "large"
    "ten chicken large": ["teriyaki chicken", "large"],    # call_34b88b
}

# ═══════════════════════════════════════════════════════════════════════════════
# RESOLVE FUNCTION
# ═══════════════════════════════════════════════════════════════════════════════

import difflib
import re
import string


def _normalize(text: str) -> str:
    """Lowercase, strip whitespace, remove punctuation."""
    text = text.lower().strip()
    text = text.translate(str.maketrans("", "", string.punctuation))
    return text


import re as _re_mod

# Spoken number → digit mapping
_SPOKEN_NUMS = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
    "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
    "eleven": "11", "twelve": "12", "thirteen": "13", "fourteen": "14",
    "fifteen": "15", "sixteen": "16", "seventeen": "17", "eighteen": "18",
    "nineteen": "19",
}

# Spoken letter → code prefix mapping (STT variants)
_SPOKEN_LETTERS = {
    "are": "r", "our": "r",
    "dee": "d", "de": "d",
    "el": "l", "elle": "l", "ale": "l",
    "ay": "a", "eh": "a", "hey": "a",
    "ef": "f",
    "es": "s",
    "kay": "k",
    "be": "b", "bee": "b",
}

# Two-letter prefix spoken variants
_SPOKEN_TWO_LETTER = {
    "bee tee": "bt", "b t": "bt", "beet": "bt",
    "dee tee": "dt", "d t": "dt",
}

# Valid code prefixes in the menu
_VALID_PREFIXES = {"r", "d", "l", "a", "f", "k", "s", "b", "bt", "dt"}


def _normalize_spoken_code(text: str) -> str:
    """Convert spoken item codes to standard format.
    'r five' → 'r5', 'are five' → 'r5', 'dee two' → 'd2', 'bee tee nine' → 'bt9'
    Only converts when the result is a valid menu code prefix.
    """
    t = text.strip().lower()

    # 1. Two-letter prefixes first (bee tee, d t, etc.)
    for spoken, prefix in _SPOKEN_TWO_LETTER.items():
        pattern = _re_mod.compile(
            r'^' + _re_mod.escape(spoken) + r'\s*(\d+|' +
            '|'.join(_SPOKEN_NUMS.keys()) + r')$'
        )
        m = pattern.match(t)
        if m:
            num_part = m.group(1)
            num = _SPOKEN_NUMS.get(num_part, num_part)
            return f"{prefix}{num}"

    # 2. Single-letter spoken variants (are, dee, el, etc.)
    for spoken, letter in _SPOKEN_LETTERS.items():
        pattern = _re_mod.compile(
            r'^' + _re_mod.escape(spoken) + r'\s+(\d+|' +
            '|'.join(_SPOKEN_NUMS.keys()) + r')$'
        )
        m = pattern.match(t)
        if m and letter in _VALID_PREFIXES:
            num_part = m.group(1)
            num = _SPOKEN_NUMS.get(num_part, num_part)
            return f"{letter}{num}"

    # 3. Single letter + number word (r five, d two, l three)
    pattern = _re_mod.compile(
        r'^([a-z])\s+(\d+|' + '|'.join(_SPOKEN_NUMS.keys()) + r')$'
    )
    m = pattern.match(t)
    if m:
        letter = m.group(1)
        if letter in _VALID_PREFIXES:
            num_part = m.group(2)
            num = _SPOKEN_NUMS.get(num_part, num_part)
            return f"{letter}{num}"

    return text


def _best_ratio(needle: str, aliases: list[str]) -> float:
    """Return the highest SequenceMatcher ratio between needle and any alias."""
    best = 0.0
    for alias in aliases:
        ratio = difflib.SequenceMatcher(None, needle, _normalize(alias)).ratio()
        if ratio > best:
            best = ratio
    return best


def _search_vocab(
    needle: str,
    vocab: dict[str, list[str]],
    threshold: float,
) -> dict | None:
    """
    Search a single vocab dict.  Return the best match above threshold, or None.

    Returns {"item": <canonical>, "confidence": <ratio>, "source": "levenshtein"}.
    """
    best_item: str | None = None
    best_ratio = 0.0

    for canonical, aliases in vocab.items():
        ratio = _best_ratio(needle, [canonical] + aliases)
        if ratio > best_ratio:
            best_ratio = ratio
            best_item = canonical

    if best_item is not None and best_ratio >= threshold:
        return {"item": best_item, "confidence": round(best_ratio, 4), "source": "levenshtein"}
    return None


def resolve_menu_text(
    text: str,
    context: str | None = None,
    options: list[str] | None = None,
    strict_context: bool = False,
) -> dict:
    """
    Resolve STT text to menu items using a 3-layer matching strategy.

    Args:
        text:    Raw STT text from the customer.
        context: Current ordering step — one of "base", "protein", "mixin",
                 "sauce", "topping", "crunch", "size", "menu", "intent".
                 When supplied, Layer 2 searches only that context's vocab
                 before falling back to the full vocab.
        options: If provided, restrict matching to exactly these options
                 (e.g. ["sushi rice", "brown rice", "salad"] after the agent
                 asked "which base would you like?").  Overrides context vocab.

    Returns:
        {
            "matches": [
                {
                    "item":       <canonical name or raw option string>,
                    "confidence": <0.0–1.0>,
                    "source":     "alias" | "levenshtein" | "compound" | "options",
                }
            ],
            "raw_input": <original text>,
            "context":   <context argument as passed in>,
        }

        matches is empty when nothing exceeds the confidence threshold.

    Matching order
    --------------
    0. COMPOUND_ALIASES pre-check — exact key match returns all mapped items.
    1. Layer 1 (exact alias) — exact normalized match in context (or all) vocab.
    2. Layer 2 (contextual Levenshtein) — best alias ratio > 0.55 within context.
    3. Layer 3 (full-vocab Levenshtein fallback) — best alias ratio > 0.60 across
       all vocabs (only when context produced no result).

    When `options` is provided layers 1–3 operate exclusively on those strings.
    """
    raw_input = text
    normalized = _normalize(text)

    # ── Pre-check: Spoken item code normalizer ──────────────────────────────────
    # Converts "r five" → "r5", "dee two" → "d2", "bt nine" → "bt9", etc.
    # Runs before any other matching so item codes always resolve correctly.
    normalized = _normalize_spoken_code(normalized)

    # ── Pre-check: COMPOUND_ALIASES (exact key match) ──────────────────────────
    if normalized in {_normalize(k): k for k in COMPOUND_ALIASES}:
        # Recover the original key to look up the value (keys are already clean).
        for key, items in COMPOUND_ALIASES.items():
            if _normalize(key) == normalized:
                return {
                    "matches": [
                        {"item": item, "confidence": 1.0, "source": "compound"}
                        for item in items
                    ],
                    "raw_input": raw_input,
                    "context": context,
                }

    # ── options mode: restrict matching to an explicit list ───────────────────
    if options:
        normalized_options = {_normalize(opt): opt for opt in options}

        # Layer 1 inside options — exact match
        if normalized in normalized_options:
            canonical = normalized_options[normalized]
            return {
                "matches": [{"item": canonical, "confidence": 1.0, "source": "alias"}],
                "raw_input": raw_input,
                "context": context,
            }

        # Levenshtein over options
        best_item: str | None = None
        best_ratio = 0.0
        for norm_opt, orig_opt in normalized_options.items():
            ratio = difflib.SequenceMatcher(None, normalized, norm_opt).ratio()
            if ratio > best_ratio:
                best_ratio = ratio
                best_item = orig_opt

        matches = []
        if best_item is not None and best_ratio > 0.55:
            matches = [{"item": best_item, "confidence": round(best_ratio, 4), "source": "options"}]
        return {"matches": matches, "raw_input": raw_input, "context": context}

    # ── Build search order ─────────────────────────────────────────────────────
    context_vocab: dict[str, list[str]] | None = CONTEXT_VOCAB.get(context) if context else None

    # ── Layer 1: exact alias match (collect ALL matches, not just first) ────────
    search_vocabs = [context_vocab] if context_vocab else list(CONTEXT_VOCAB.values())
    layer1_matches = []
    for vocab in search_vocabs:
        for canonical, aliases in vocab.items():
            all_aliases = [_normalize(a) for a in [canonical] + aliases]
            if normalized in all_aliases:
                layer1_matches.append({"item": canonical, "confidence": 1.0, "source": "alias"})
    if layer1_matches:
        return {
            "matches": layer1_matches,
            "raw_input": raw_input,
            "context": context,
        }

    # ── Layer 2: contextual Levenshtein ───────────────────────────────────────
    if context_vocab is not None:
        result = _search_vocab(normalized, context_vocab, threshold=0.55)
        if result:
            return {
                "matches": [result],
                "raw_input": raw_input,
                "context": context,
            }

    # ── Layer 3: full-vocab Levenshtein fallback ──────────────────────────────
    # Skip Layer 3 when strict_context is True (used by parse_full_order to avoid cross-category noise)
    if strict_context:
        return {"matches": [], "raw_input": raw_input, "context": context}

    best_match: dict | None = None
    best_confidence = 0.0
    for vocab in CONTEXT_VOCAB.values():
        result = _search_vocab(normalized, vocab, threshold=0.6)
        if result and result["confidence"] > best_confidence:
            best_match = result
            best_confidence = result["confidence"]

    matches = [best_match] if best_match else []
    return {"matches": matches, "raw_input": raw_input, "context": context}


# ═══════════════════════════════════════════════════════════════════════════════
# QUICK SMOKE TESTS
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    tests = [
        # (description, kwargs, expected_item_or_items)
        (
            'resolve_menu_text("sous vide", context="base") -> sushi rice',
            dict(text="sous vide", context="base"),
            "sushi rice",
        ),
        (
            'resolve_menu_text("yo sauce", context="sauce") -> yummy sauce',
            dict(text="yo sauce", context="sauce"),
            "yummy sauce",
        ),
        (
            'resolve_menu_text("characters", context="mixin") -> cucumber',
            dict(text="characters", context="mixin"),
            "cucumber",
        ),
        (
            'resolve_menu_text("pork bowl") -> poke bowl',
            dict(text="pork bowl"),
            "poke bowl",
        ),
        (
            'resolve_menu_text("lactose character") -> [lettuce, cucumber] (compound)',
            dict(text="lactose character"),
            ["lettuce", "cucumber"],
        ),
        (
            'resolve_menu_text("sous vide", options=["sushi rice","brown rice","salad"]) -> sushi rice',
            dict(text="sous vide", options=["sushi rice", "brown rice", "salad"]),
            "sushi rice",
        ),
    ]

    all_passed = True
    for description, kwargs, expected in tests:
        result = resolve_menu_text(**kwargs)
        matches = result["matches"]
        if isinstance(expected, list):
            got = [m["item"] for m in matches]
            passed = got == expected
        else:
            got = matches[0]["item"] if matches else None
            passed = got == expected

        status = "PASS" if passed else "FAIL"
        if not passed:
            all_passed = False
        print(f"[{status}] {description}")
        if not passed:
            print(f"       expected: {expected!r}")
            print(f"       got:      {got!r}")
            print(f"       full result: {result}")

    print()
    print("All tests passed." if all_passed else "Some tests FAILED.")
