"""
Meima Restaurant — Fuzzy Vocabulary Mapping

Initial version rules:
1. Each dish has 2-3 common spoken aliases (no STT errors yet — add from real calls)
2. Each dish has item code aliases (LS1, ls1, ell ess one, l s 1)
3. Includes _normalize_spoken_code() for spoken number normalization
4. No invented STT errors — only real transcription errors from actual calls

Usage:
    from meima_vocab import resolve_menu_text, CONTEXT_VOCAB, MENU_ITEMS
    result = resolve_menu_text("ell ess twenty four", context="menu")
    # → {"matches": [{"item": "roast duck over rice (lunch special)", ...}]}
"""

from __future__ import annotations

import difflib
import re
import string

try:
    from .meima_menu import (
        MENU, LUNCHEON_SPECIALS, NOODLES, NOODLE_SOUPS, RICES,
        CHOW_MEIN, SPECIAL_DIET, FISH, VEGETABLE_TOFU, SIZZLING_PLATTER,
        BEEF, PORK, SEAFOOD, APPETIZERS, SOUPS, POULTRY, SPECIALS,
    )
except ImportError:  # pragma: no cover
    from meima_menu import (
        MENU, LUNCHEON_SPECIALS, NOODLES, NOODLE_SOUPS, RICES,
        CHOW_MEIN, SPECIAL_DIET, FISH, VEGETABLE_TOFU, SIZZLING_PLATTER,
        BEEF, PORK, SEAFOOD, APPETIZERS, SOUPS, POULTRY, SPECIALS,
    )


SOUP_CHOICES = {
    "wonton soup": ["wonton soup", "wonton"],
    "hot and sour soup": ["hot and sour soup", "hot and sour"],
    "chicken noodle soup": ["chicken noodle soup", "chicken noodle"],
    "egg drop soup": ["egg drop soup", "egg drop"],
    "salad": ["salad", "house salad"],
}

RICE_CHOICES = {
    "pork fried rice": ["pork fried rice"],
    "steamed white rice": ["steamed white rice", "white rice"],
    "steamed brown rice": ["steamed brown rice", "brown rice"],
    "fried rice": ["fried rice"],
}

NOODLE_TYPES = {
    "mei fun": ["mei fun"],
    "chow fun": ["chow fun"],
    "lo mein": ["lo mein"],
}

NUT_CHOICES = {
    "cashew": ["cashew"],
    "walnut": ["walnut"],
}

MEAT_TYPES = {
    "regular": ["regular"],
    "white meat": ["white meat"],
}

SIDE_CHOICES = {
    "choy sum": ["choy sum"],
    "tofu": ["tofu"],
}

SPICY_LEVELS = {
    "mild": ["mild"],
    "medium": ["medium"],
    "spicy": ["spicy"],
    "extra spicy": ["extra spicy"],
    "less spicy": ["less spicy"],
    "not spicy": ["not spicy"],
}

ORDERING_INTENT = {
    "order": ["order", "i want to order"],
    "reservation": ["reservation", "make a reservation"],
    "manager": ["manager", "speak to manager"],
    "phone": ["phone"],
    "text": ["text"],
}


# ═══════════════════════════════════════════════════════════════════
# CURATED MENU ALIASES — Common spoken variations for Meima Restaurant
# Format: "canonical_name": ["alias1", "alias2", "alias3"]
# Rules:
#   - 2-3 common spoken aliases per dish (no invented STT errors)
#   - Include shortened names customers actually use
#   - Include "lunch X" and "X lunch" variants for lunch specials
# ═══════════════════════════════════════════════════════════════════

CURATED_MENU_ALIASES = {
    # ─── Luncheon Specials (LS1-LS30) ──────────────────────────────
    "sauteed mixed vegetables (lunch special)": [
        "mixed vegetables lunch", "lunch mixed vegetables",
    ],
    "eggplant with garlic sauce (lunch special)": [
        "eggplant lunch", "lunch eggplant",
    ],
    "dried sauteed string beans (lunch special)": [
        "string beans lunch", "green beans lunch",
    ],
    "shredded pork with garlic sauce (lunch special)": [
        "shredded pork lunch", "garlic pork lunch",
    ],
    "beef with broccoli (lunch special)": [
        "beef broccoli lunch", "lunch beef broccoli",
    ],
    "pepper steak (lunch special)": [
        "pepper steak lunch", "lunch pepper steak",
    ],
    "shredded beef with garlic sauce (lunch special)": [
        "shredded beef lunch", "garlic beef lunch",
    ],
    "chicken chow mein (lunch special)": [
        "chow mein lunch", "lunch chow mein",
    ],
    "chicken with broccoli (lunch special)": [
        "chicken broccoli lunch", "lunch chicken broccoli",
    ],
    "sweet and sour chicken (lunch special)": [
        "sweet sour chicken lunch", "sweet and sour lunch",
    ],
    "chicken with garlic sauce (lunch special)": [
        "garlic chicken lunch", "chicken garlic sauce lunch",
    ],
    "chicken with cashew or walnut (lunch special)": [
        "cashew chicken lunch", "walnut chicken lunch",
    ],
    "sesame chicken (lunch special)": [
        "sesame chicken lunch", "lunch sesame chicken",
    ],
    "general tso's chicken (lunch special)": [
        "general tso lunch", "general tso chicken lunch",
    ],
    "shrimp with broccoli and cauliflower (lunch special)": [
        "shrimp broccoli lunch", "shrimp cauliflower lunch",
    ],
    "shrimp with garlic sauce (lunch special)": [
        "garlic shrimp lunch", "shrimp garlic lunch",
    ],
    "shrimp with cashew or walnut (lunch special)": [
        "cashew shrimp lunch", "walnut shrimp lunch",
    ],
    "shrimp with black bean sauce (lunch special)": [
        "black bean shrimp lunch", "shrimp black bean lunch",
    ],
    "jumbo shrimp with lobster sauce (lunch special)": [
        "lobster sauce shrimp lunch", "shrimp lobster sauce lunch",
    ],
    "scallops with black bean sauce (lunch special)": [
        "black bean scallops lunch", "scallops black bean lunch",
    ],
    "scallops with garlic sauce (lunch special)": [
        "garlic scallops lunch", "scallops garlic lunch",
    ],
    "curry chicken (lunch special)": [
        "curry chicken lunch", "lunch curry chicken",
    ],
    "mei fun, chow fun or lo mein (lunch special)": [
        "noodle lunch", "lunch noodles",
    ],
    "roast duck over rice (lunch special)": [
        "roast duck lunch", "duck rice lunch",
    ],
    "seafood with choy sum (lunch special)": [
        "seafood choy sum lunch", "choy sum seafood lunch",
    ],
    "shredded beef with string beans (lunch special)": [
        "beef string beans lunch", "shredded beef beans lunch",
    ],
    "beef with ginger and scallions (lunch special)": [
        "ginger beef lunch", "beef ginger scallion lunch",
    ],
    "salmon fillets with ginger and scallions (lunch special)": [
        "salmon ginger lunch", "salmon scallion lunch",
    ],
    "salmon fillets with choy sum or tofu (lunch special)": [
        "salmon choy sum lunch", "salmon tofu lunch",
    ],
    "salmon fillets with eggplant (lunch special)": [
        "salmon eggplant lunch", "lunch salmon eggplant",
    ],

    # ─── Noodles ───────────────────────────────────────────────────
    "fried kway teow": ["kway teow", "fried flat noodles"],
    "seafood chow fun (cantonese style)": ["seafood chow fun", "chow fun cantonese"],
    "chow fun": ["chow fun"],
    "mei fun": ["mei fun"],
    "lo mein": ["lo mein"],
    "singapore chow mei fun": ["singapore noodles", "singapore mei fun"],
    "pad thai": ["pad thai", "thai noodles"],
    "seafood pan fried noodles": ["pan fried seafood noodles", "crispy seafood noodles"],
    "pan fried noodles": ["pan fried noodles", "crispy noodles"],
    "vegetable pan fried noodles": ["vegetable crispy noodles", "pan fried veggie noodles"],

    # ─── Noodle Soups ──────────────────────────────────────────────
    "tom yum seafood mei fun soup": ["tom yum soup", "tom yum seafood"],
    "seafood curry noodle soup": ["curry noodle soup", "seafood curry soup"],
    "seafood noodle soup": ["seafood soup noodles"],
    "roast duck noodle soup": ["duck noodle soup"],
    "steamed dumpling noodle soup": ["dumpling noodle soup"],

    # ─── Rice ──────────────────────────────────────────────────────
    "house special fried rice": ["house fried rice", "special fried rice"],
    "yang chow fried rice": ["yang chow rice", "young chow fried rice"],
    "vegetable fried rice": ["veggie fried rice", "vegetable rice"],
    "fried rice": ["fried rice"],
    "salt fish with chicken fried rice": ["salt fish chicken rice", "chicken salt fish rice"],

    # ─── Chow Mein ─────────────────────────────────────────────────
    "chicken chow mein": ["chicken mein", "chow mein chicken"],
    "shrimp chow mein": ["shrimp mein", "chow mein shrimp"],
    "subgum chow mein": ["sub gum chow mein", "subgum"],

    # ─── Special Diet ──────────────────────────────────────────────
    "steamed mixed garden vegetables": ["steamed vegetables", "mixed vegetables"],
    "steamed string beans, broccoli and zucchini": ["steamed veggies", "string beans broccoli"],
    "steamed white meat chicken with broccoli and cauliflower": [
        "steamed chicken broccoli", "white meat chicken lunch",
    ],
    "steamed jumbo shrimp with broccoli and cauliflower": [
        "steamed shrimp broccoli", "shrimp cauliflower",
    ],
    "steamed broccoli with tofu": ["tofu broccoli", "steamed tofu vegetables"],
    "steamed sliced chicken with mixed vegetables": [
        "steamed chicken vegetables", "chicken mixed veggies",
    ],
    "steamed jumbo shrimp and white meat chicken with string beans, carrots, cauliflower and broccoli": [
        "shrimp chicken combo", "surf and turf steamed",
    ],
    "steamed jumbo shrimp, scallop with mixed vegetables": [
        "steamed seafood combo", "shrimp scallop vegetables",
    ],

    # ─── Fish ──────────────────────────────────────────────────────
    "salmon fillet with mix vegetables": ["salmon vegetables", "salmon fillet plate"],
    "fish fillet thai style": ["thai fish fillet", "thai style fish"],
    "house special fish fillet": ["house fish fillet", "special fish fillet"],
    "fish fillet with black bean sauce": ["black bean fish", "fish black bean sauce"],

    # ─── Vegetable/Tofu ────────────────────────────────────────────
    "sauteed mix vegetable": ["mixed vegetables", "sauteed veggies"],
    "broccoli with garlic sauce": ["garlic broccoli", "broccoli garlic sauce"],
    "dried sauteed string beans": ["string beans", "dried green beans"],
    "sauteed chinese broccoli with fresh garlic": ["chinese broccoli garlic"],
    "chinese eggplant with garlic sauce": ["garlic eggplant", "chinese eggplant"],
    "sauteed chinese broccoli with salt fish": ["chinese broccoli salt fish"],
    "chinese eggplant belacan": ["belacan eggplant", "malaysian eggplant"],
    "string beans belacan": ["belacan string beans", "malaysian green beans"],
    "\"lady finger\" belacan": ["lady finger okra", "okra belacan"],
    "kang-kung belacan": ["kang kong belacan", "water spinach belacan"],
    "malaysian buddhist delight": ["buddhist delight", "buddha's delight"],
    "curry vegetable": ["curry veggies", "vegetables curry"],
    "tofu home style": ["home style tofu"],
    "house special tofu": ["special tofu", "house tofu"],
    "ma po tofu": ["mapo tofu", "ma po bean curd"],
    "tofu with shiitake mushroom": ["shiitake tofu", "mushroom tofu"],

    # ─── Sizzling Platter ──────────────────────────────────────────
    "jumbo shrimp and beef": ["shrimp beef sizzling", "beef and shrimp plate"],
    "jumbo shrimp with fresh mushroom": ["shrimp mushroom sizzling"],
    "tofu with vegetables": ["tofu veggie sizzling", "sizzling tofu vegetables"],
    "scallop and chicken": ["scallop chicken sizzling", "chicken scallops plate"],
    "salmon fillet with pineapple and vegetables": ["salmon pineapple sizzling", "pineapple salmon plate"],

    # ─── Beef ──────────────────────────────────────────────────────
    "beef with broccoli": ["beef broccoli", "stir fried beef broccoli"],
    "shredded beef with garlic sauce": ["shredded beef garlic", "beef shreds garlic"],
    "pepper steak": ["pepper steak", "steak with peppers"],
    "shredded beef with hot chili peppers": ["spicy beef shreds", "hot chili beef"],
    "orange beef": ["orange beef", "citrus beef"],
    "sesame beef": ["sesame beef"],
    "shredded beef with chinese broccoli": ["beef chinese broccoli"],
    "crispy beef with pineapple": ["crispy beef pineapple", "pineapple beef"],
    "basil beef": ["basil beef", "thai basil beef"],

    # ─── Pork ──────────────────────────────────────────────────────
    "moo shu pork (with two pancakes)": ["moo shu pork", "moo shoo pork"],
    "shredded pork with garlic sauce": ["shredded pork garlic", "pork shreds garlic"],
    "shredded pork szechuan style": ["szechuan pork", "sichuan pork shreds"],
    "boneless pork chops peking style": ["peking pork chops", "peking style pork"],
    "boneless pork chops with peppercorns and chili peppers": [
        "peppercorn pork", "spicy pork chops",
    ],
    "shredded pork with string beans": ["pork string beans", "pork green beans"],

    # ─── Seafood ───────────────────────────────────────────────────
    "golden ginger prawns": ["ginger prawns", "golden prawns ginger"],
    "jumbo shrimp with okra": ["shrimp okra", "jumbo shrimp okra"],
    "shrimp with garlic sauce": ["garlic shrimp", "shrimp garlic sauce"],
    "shrimp with cashew or walnuts": ["cashew shrimp", "walnut shrimp"],
    "shrimp with black bean sauce": ["black bean shrimp", "shrimp black bean"],
    "jumbo shrimp with lobster sauce": ["lobster sauce shrimp", "shrimp lobster sauce"],
    "jumbo shrimp with broccoli/cauliflower": ["shrimp broccoli cauliflower", "shrimp mixed vegetables"],
    "jumbo shrimp with ginger/scallion": ["ginger scallion shrimp", "shrimp ginger scallion"],
    "lover's prawns": ["lovers prawns", "sweet and sour prawns"],
    "aromatic prawns": ["aromatic shrimp", "crispy fruit shrimp"],
    "sesame crispy prawn": ["sesame prawns", "crispy sesame shrimp"],
    "house special crispy squid": ["crispy squid", "house squid"],
    "fried squid with peppercorn and chili pepper": ["peppercorn squid", "spicy fried squid"],
    "scallop with black bean sauce": ["black bean scallops", "scallops black bean"],
    "scallop with garlic sauce": ["garlic scallops", "scallops garlic sauce"],
    "spicy sambal squid": ["sambal squid", "sambal squid malaysian"],
    "seafood trio": ["seafood combo", "shrimp scallop squid"],

    # ─── Appetizers ────────────────────────────────────────────────
    "egg roll": ["egg roll"],
    "vegetable roll": ["veggie roll", "vegetable spring roll"],
    "bbq spareribs": ["bbq ribs", "barbecue spareribs"],
    "boneless spareribs": ["boneless ribs"],
    "fried chicken wings": ["chicken wings"],
    "malaysia satay": ["malaysian satay", "satay skewers"],
    "malaysia fried wonton": ["malaysian wonton", "fried wontons"],
    "cheese wonton with real crabmeat": ["crab wonton", "cheese crab wonton"],
    "sesame dumplings in hot sauce": ["sesame dumplings", "hot sauce dumplings"],
    "cold noodle with sesame sauce": ["sesame noodles", "cold sesame noodles"],
    "minced chicken in lettuce wrap": ["lettuce wrap chicken", "chicken lettuce cups"],
    "sesame vegetable dumplings in hot sauce": ["vegetable dumplings", "veggie dumplings hot sauce"],
    "coconut prawns (four prawns)": ["coconut shrimp", "coconut prawns"],
    "steamed chicken dumplings": ["chicken dumplings", "steamed dumplings chicken"],
    "steamed pork dumplings": ["pork dumplings", "steamed dumplings pork"],
    "seafood dumplings": ["seafood dumplings", "mixed seafood dumplings"],

    # ─── Soups ─────────────────────────────────────────────────────
    "wonton soup": ["wonton soup"],
    "hot and sour soup": ["hot and sour soup", "hot and sour"],
    "egg drop soup": ["egg drop soup", "egg drop"],
    "chicken noodle soup": ["chicken noodle soup", "chicken noodle"],
    "vegetable with tofu soup": ["tofu vegetable soup", "veggie tofu soup"],
    "chicken and corn soup": ["chicken corn soup", "corn chicken soup"],
    "steamed dumpling soup": ["dumpling soup"],
    "tom yum soup": ["tom yum", "tom yum seafood"],
    "steamed vegetable dumpling soup": ["veggie dumpling soup"],
    "vegetable hot and sour soup": ["veggie hot sour soup"],

    # ─── Poultry ───────────────────────────────────────────────────
    "sliced chicken with broccoli": ["chicken broccoli", "sliced chicken broccoli"],
    "shredded chicken with garlic sauce": ["shredded chicken garlic", "chicken garlic sauce"],
    "diced chicken with cashew or walnuts": ["cashew chicken", "walnut chicken"],
    "tangy and spicy diced chicken": ["tangy chicken", "spicy diced chicken"],
    "sweet and sour chicken": ["sweet sour chicken", "sweet and sour"],
    "sesame chicken": ["sesame chicken"],
    "general tso's chicken": ["general tso chicken", "general tso"],
    "sliced chicken with mix vegetables": ["chicken mixed vegetables", "chicken veggies"],
    "moo shu chicken (with two pancakes)": ["moo shu chicken", "moo shoo chicken"],
    "orange chicken": ["orange chicken", "tangerine chicken"],
    "lover's chicken": ["lovers chicken", "pineapple chicken black bean"],
    "golden ginger chicken": ["ginger chicken", "golden chicken ginger"],
    "curry chicken": ["curry chicken", "chicken curry"],
    "basil chicken": ["basil chicken", "thai basil chicken"],
    "spicy diced chicken and shrimp": ["chicken shrimp spicy", "diced chicken shrimp"],
    "house special roast duck (half)": ["roast duck half", "house roast duck"],
    "oriental duck": ["oriental duck", "duck special"],

    # ─── Specials ──────────────────────────────────────────────────
    "steamed seafood dumplings": ["seafood dumplings special", "steamed dumplings special"],
    "crispy crabmeat wontons": ["crab wontons special", "crispy crab wontons"],
    "mango chicken or mango shrimp": ["mango chicken", "mango shrimp"],
    "beef & scallops with choy sam": ["beef scallops choy sum", "beef and scallops vegetables"],
    "wok-glazed ginger beef": ["ginger beef", "wok ginger beef"],
    "thai basil eggplant": ["thai eggplant", "basil eggplant"],
    "meemah triple delight": ["meima triple delight", "triple delight"],
    "crispy prawns": ["crispy shrimp", "prawns crispy"],
    "spicy sambal chicken & crispy prawns": ["sambal chicken prawns", "sambal chicken crispy shrimp"],
    "sesame crusted salmon fillets": ["sesame salmon", "sesame crusted salmon"],
    "spicy mongolian beef": ["mongolian beef", "spicy mongolian steak"],
    "basil chicken and scallops": ["basil chicken scallops", "chicken scallops basil"],
    "golden ginger tofu": ["ginger tofu", "golden tofu"],
    "spicy thai kway teow chicken, shrimp or beef": [
        "thai kway teow", "thai flat noodles",
    ],
}


def _normalize(text: str) -> str:
    """Lowercase, strip whitespace, and remove punctuation."""
    text = text.lower().strip().replace("&", " and ")
    text = text.translate(str.maketrans("", "", string.punctuation))
    return " ".join(text.split())


_ONES = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
}
_TEENS = {
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
}
_TENS = {"twenty": 20, "thirty": 30}

_VALID_PREFIXES = {
    "".join(ch for ch in item["code"].lower() if ch.isalpha())
    for item in MENU
}

_PREFIX_ALIASES = {
    "a": ["a"],
    "b": ["b"],
    "n": ["n"],
    "p": ["p"],
    "r": ["r"],
    "s": ["s"],
    "v": ["v"],
    "cm": ["cm"],
    "fi": ["fi"],
    "ls": ["ls"],
    "ns": ["ns"],
    "pl": ["pl"],
    "sd": ["sd"],
    "sf": ["sf"],
    "sp": ["sp"],
    "sz": ["sz"],
}


def _parse_number_phrase(text: str) -> str | None:
    text = " ".join(text.strip().split())
    if not text:
        return None
    if text.isdigit():
        return str(int(text))
    if text in _ONES:
        return str(_ONES[text])
    if text in _TEENS:
        return str(_TEENS[text])
    if text in _TENS:
        return str(_TENS[text])

    words = text.split()
    if len(words) == 2 and words[0] in _TENS and words[1] in _ONES:
        return str(_TENS[words[0]] + _ONES[words[1]])
    return None


def _normalize_spoken_code(text: str) -> str:
    """
    Convert spoken item codes to standard form.

    Examples:
    - "ell ess twenty four" -> "ls24"
    - "ess pee fifteen" -> "sp15"
    - "see em one" -> "cm1"
    """
    t = " ".join(text.lower().strip().split())
    compact = t.replace(" ", "")

    match = re.fullmatch(r"([a-z]{1,2})(\d{1,2})", compact)
    if match and match.group(1) in _VALID_PREFIXES:
        return compact

    for prefix in sorted(_VALID_PREFIXES, key=len, reverse=True):
        raw_variants = {prefix}
        raw_variants.update(_PREFIX_ALIASES.get(prefix, []))
        for variant in raw_variants:
            if not t.startswith(variant + " "):
                continue
            remainder = t[len(variant):].strip()
            parsed = _parse_number_phrase(remainder)
            if parsed is not None:
                return f"{prefix}{parsed}"

    return text


def _generate_code_aliases(code: str) -> list[str]:
    """
    Generate spoken aliases for an item code.
    E.g. "LS24" -> ["ls24", "l s 24"]
    """
    # Split letters and numbers
    match = re.match(r'([A-Z]+)(\d+)', code.upper())
    if not match:
        return [code.lower()]
    
    letters, number = match.groups()
    
    # Letter pronunciation aliases (simple version for initial)
    letter_variants = []
    if len(letters) == 1:
        letter_variants = [letters.lower()]
    elif len(letters) == 2:
        l1, l2 = letters[0], letters[1]
        letter_variants = [
            f"{l1.lower()} {l2.lower()}",
            f"{l1.lower()}{l2.lower()}",
        ]
    else:
        letter_variants = [''.join(l.lower() for l in letters)]
    
    # Number pronunciation
    num_str = str(int(number))
    num_variants = [num_str]
    
    # Combine letters and numbers
    aliases = []
    for lv in letter_variants:
        for nv in num_variants:
            aliases.append(f"{lv} {nv}")
            aliases.append(f"{lv}{nv}")
    
    # Add compact form
    aliases.append(f"{letters.lower()}{number}")
    
    return list(set(aliases))


def _menu_aliases_for_item(item: dict) -> set[str]:
    """
    Generate aliases for a menu item.
    Includes:
    - Item code (lowercase)
    - Item code spoken variants (e.g. "ls 24" for LS24)
    - Stripped name (without parentheses)
    - Lunch variants for lunch specials
    - "special X" for SP items
    - Curated aliases from CURATED_MENU_ALIASES
    """
    name = item["name"].lower()
    code = item["code"].lower()
    aliases = {code}
    
    # Add item code spoken variants (Rule 2: item code aliases)
    code_aliases = _generate_code_aliases(item["code"])
    aliases.update(code_aliases)
    
    # Strip parenthetical content
    stripped = re.sub(r"\s*\([^)]*\)", "", name).strip()
    if stripped and stripped != name:
        aliases.add(stripped)
    
    # Lunch special variants
    if name.endswith("(lunch special)"):
        base = name.replace(" (lunch special)", "")
        aliases.update({
            base,
            f"lunch {base}",
            f"{base} lunch",
        })
    # Special items
    elif item["code"].startswith("SP"):
        aliases.add(f"special {stripped or name}")
    
    # Add curated aliases
    aliases.update(CURATED_MENU_ALIASES.get(name, []))
    
    return {alias for alias in aliases if alias}


def _build_menu_items() -> dict[str, list[str]]:
    vocab: dict[str, list[str]] = {}
    for item in MENU:
        canonical = item["name"].lower()
        vocab[canonical] = sorted(_menu_aliases_for_item(item))
    return vocab


MENU_ITEMS = _build_menu_items()

COMPOUND_ALIASES: dict[str, list[str]] = {}

CONTEXT_VOCAB = {
    "soup": SOUP_CHOICES,
    "rice": RICE_CHOICES,
    "noodle_type": NOODLE_TYPES,
    "nut_choice": NUT_CHOICES,
    "meat_type": MEAT_TYPES,
    "side_choice": SIDE_CHOICES,
    "spicy_level": SPICY_LEVELS,
    "menu": MENU_ITEMS,
    "intent": ORDERING_INTENT,
}


def _best_ratio(needle: str, aliases: list[str]) -> float:
    best = 0.0
    for alias in aliases:
        ratio = difflib.SequenceMatcher(None, needle, _normalize(alias)).ratio()
        if ratio > best:
            best = ratio
    return best


def _search_vocab(needle: str, vocab: dict[str, list[str]], threshold: float) -> dict | None:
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
    Resolve STT text to menu items or choices.
    """
    raw_input = text
    normalized = _normalize_spoken_code(_normalize(text))

    if normalized in {_normalize(key): key for key in COMPOUND_ALIASES}:
        for key, items in COMPOUND_ALIASES.items():
            if _normalize(key) == normalized:
                return {
                    "matches": [{"item": item, "confidence": 1.0, "source": "compound"} for item in items],
                    "raw_input": raw_input,
                    "context": context,
                }

    if options:
        normalized_options = {_normalize(opt): opt for opt in options}
        if normalized in normalized_options:
            return {
                "matches": [{"item": normalized_options[normalized], "confidence": 1.0, "source": "alias"}],
                "raw_input": raw_input,
                "context": context,
            }

        best_item: str | None = None
        best_ratio = 0.0
        for norm_opt, orig_opt in normalized_options.items():
            ratio = difflib.SequenceMatcher(None, normalized, norm_opt).ratio()
            if ratio > best_ratio:
                best_ratio = ratio
                best_item = orig_opt

        matches = []
        if best_item is not None and best_ratio > 0.70:
            matches = [{"item": best_item, "confidence": round(best_ratio, 4), "source": "options"}]
        return {"matches": matches, "raw_input": raw_input, "context": context}

    context_vocab = CONTEXT_VOCAB.get(context) if context else None
    search_vocabs = [context_vocab] if context_vocab is not None else list(CONTEXT_VOCAB.values())

    exact_matches = []
    for vocab in search_vocabs:
        for canonical, aliases in vocab.items():
            all_aliases = [_normalize(value) for value in [canonical] + aliases]
            if normalized in all_aliases:
                exact_matches.append({"item": canonical, "confidence": 1.0, "source": "alias"})

    if len(exact_matches) == 1:
        return {"matches": exact_matches, "raw_input": raw_input, "context": context}
    elif len(exact_matches) > 1:
        # Multiple exact matches - don't guess, let LLM ask
        return {"matches": [], "raw_input": raw_input, "context": context}

    if context_vocab is not None:
        result = _search_vocab(normalized, context_vocab, threshold=0.75)
        if result:
            return {"matches": [result], "raw_input": raw_input, "context": context}

    if strict_context:
        return {"matches": [], "raw_input": raw_input, "context": context}

    best_match: dict | None = None
    best_confidence = 0.0
    for vocab in CONTEXT_VOCAB.values():
        result = _search_vocab(normalized, vocab, threshold=0.80)
        if result and result["confidence"] > best_confidence:
            best_match = result
            best_confidence = result["confidence"]

    return {
        "matches": [best_match] if best_match else [],
        "raw_input": raw_input,
        "context": context,
    }


if __name__ == "__main__":
    """
    Test the vocabulary resolver with Meima-specific test cases.
    Run: python -m meima_vocab or python meima_vocab.py
    """
    tests = [
        # ─── Lunch Specials with Item Codes ──────────────────────────
        (dict(text="ls24", context="menu"), "roast duck over rice (lunch special)"),
        (dict(text="roast duck lunch", context="menu"), "roast duck over rice (lunch special)"),
        
        # ─── Lunch Special with Choices ──────────────────────────────
        (dict(text="ls13", context="menu"), "sesame chicken (lunch special)"),
        (dict(text="sesame chicken lunch", context="menu"), "sesame chicken (lunch special)"),
        (dict(text="general tso lunch", context="menu"), "general tso's chicken (lunch special)"),
        
        # ─── Noodles ─────────────────────────────────────────────────
        (dict(text="mei fun", context="menu"), "mei fun"),
        (dict(text="n4", context="menu"), "mei fun"),
        (dict(text="chow fun", context="menu"), "chow fun"),
        (dict(text="n3", context="menu"), "chow fun"),
        (dict(text="lo mein", context="menu"), "lo mein"),
        (dict(text="n5", context="menu"), "lo mein"),
        (dict(text="pad thai", context="menu"), "pad thai"),
        (dict(text="n7", context="menu"), "pad thai"),
        
        # ─── Rice ────────────────────────────────────────────────────
        (dict(text="r1", context="menu"), "house special fried rice"),
        (dict(text="house fried rice", context="menu"), "house special fried rice"),
        (dict(text="yang chow rice", context="menu"), "yang chow fried rice"),
        
        # ─── Chow Mein ───────────────────────────────────────────────
        (dict(text="cm1", context="menu"), "chicken chow mein"),
        (dict(text="chicken mein", context="menu"), "chicken chow mein"),
        
        # ─── Specials ────────────────────────────────────────────────
        (dict(text="sp3", context="menu"), "mango chicken or mango shrimp"),
        (dict(text="mango chicken", context="menu"), "mango chicken or mango shrimp"),
        (dict(text="triple delight", context="menu"), "meemah triple delight"),
        (dict(text="sp7", context="menu"), "meemah triple delight"),
        
        # ─── Protein/Vegetable ───────────────────────────────────────
        (dict(text="white meat", context="meat_type"), "white meat"),
        (dict(text="regular", context="meat_type"), "regular"),
        (dict(text="cashew", context="nut_choice"), "cashew"),
        (dict(text="walnut", context="nut_choice"), "walnut"),
        
        # ─── Soup/Rice Choices ───────────────────────────────────────
        (dict(text="wonton soup", context="soup"), "wonton soup"),
        (dict(text="hot and sour soup", context="soup"), "hot and sour soup"),
        (dict(text="fried rice", context="rice"), "fried rice"),
        (dict(text="white rice", context="rice"), "steamed white rice"),
        (dict(text="brown rice", context="rice"), "steamed brown rice"),
        
        # ─── Noodle Type ─────────────────────────────────────────────
        (dict(text="mei fun", context="noodle_type"), "mei fun"),
        (dict(text="chow fun", context="noodle_type"), "chow fun"),
        (dict(text="lo mein", context="noodle_type"), "lo mein"),
        
        # ─── Seafood ─────────────────────────────────────────────────
        (dict(text="garlic shrimp", context="menu"), "shrimp with garlic sauce"),
        (dict(text="black bean shrimp", context="menu"), "shrimp with black bean sauce"),
        
        # ─── Poultry ─────────────────────────────────────────────────
        (dict(text="pl6", context="menu"), "sesame chicken"),
        (dict(text="general tso chicken", context="menu"), "general tso's chicken"),
        (dict(text="general tso", context="menu"), "general tso's chicken"),
        (dict(text="orange chicken", context="menu"), "orange chicken"),
        (dict(text="pl10", context="menu"), "orange chicken"),
        
        # ─── Vegetable/Tofu ──────────────────────────────────────────
        (dict(text="garlic broccoli", context="menu"), "broccoli with garlic sauce"),
        (dict(text="mapo tofu", context="menu"), "ma po tofu"),
        (dict(text="garlic eggplant", context="menu"), "chinese eggplant with garlic sauce"),
        
        # ─── Intent ──────────────────────────────────────────────────
        (dict(text="i want to order", context="intent"), "order"),
        (dict(text="make a reservation", context="intent"), "reservation"),
        (dict(text="speak to manager", context="intent"), "manager"),
    ]

    all_passed = True
    for kwargs, expected in tests:
        result = resolve_menu_text(**kwargs)
        got = result["matches"][0]["item"] if result["matches"] else None
        passed = got == expected
        all_passed = all_passed and passed
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"[{status}] {kwargs['text']} ({kwargs.get('context', 'any')}) -> {got}")
        if not passed:
            print(f"       expected: {expected!r}")
            if result["matches"]:
                print(f"       got:      {got!r} (confidence: {result['matches'][0].get('confidence', 'N/A')})")
            else:
                print(f"       result:   {result}")

    print()
    if all_passed:
        print("🎉 All tests passed!")
    else:
        print("⚠️  Some tests FAILED.")
    print()
    
    # Print alias examples
    print("=" * 60)
    print("Sample Item Code Aliases:")
    print("=" * 60)
    sample_codes = ["LS1", "LS24", "N3", "SP7"]
    for code in sample_codes:
        aliases = _generate_code_aliases(code)
        print(f"  {code}: {aliases[:5]}")
