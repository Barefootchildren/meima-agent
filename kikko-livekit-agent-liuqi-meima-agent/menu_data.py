"""
KiKKO Ramen & Poke — Menu Data
================================
Complete menu, choice requirements, poke bowl options, and helper functions
for the LiveKit voice agent.
"""

from __future__ import annotations

import difflib
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

# ---------------------------------------------------------------------------
# MENU
# Each item: code, name, price (float), category (str), spicy (bool), desc (str)
# ---------------------------------------------------------------------------

MENU: list[dict[str, Any]] = [
    # ------------------------------------------------------------------
    # APPETIZERS
    # ------------------------------------------------------------------
    {
        "code": "A1",
        "name": "Edamame",
        "price": 4.95,
        "category": "Appetizers",
        "spicy": False,
        "desc": "Steamed salted edamame.",
    },
    {
        "code": "A2",
        "name": "Spicy Grilled Edamame",
        "price": 5.95,
        "category": "Appetizers",
        "spicy": True,
        "desc": "Grilled edamame tossed in spicy seasoning.",
    },
    {
        "code": "A3",
        "name": "Spring Roll",
        "price": 4.25,
        "category": "Appetizers",
        "spicy": False,
        "desc": "3 pieces of crispy vegetable spring rolls.",
    },
    {
        "code": "A4",
        "name": "Egg Roll",
        "price": 3.95,
        "category": "Appetizers",
        "spicy": False,
        "desc": "2 pieces of classic egg rolls.",
    },
    {
        "code": "A5",
        "name": "Crab Puff",
        "price": 6.95,
        "category": "Appetizers",
        "spicy": False,
        "desc": "5 pieces of crispy crab puffs.",
    },
    {
        "code": "A6",
        "name": "Gyoza",
        "price": 7.95,
        "category": "Appetizers",
        "spicy": True,
        "desc": "5 pieces of pork and veggie dumplings. Choice of steamed or pan fried.",
    },
    {
        "code": "A7",
        "name": "Agedashi Tofu",
        "price": 6.95,
        "category": "Appetizers",
        "spicy": False,
        "desc": "Lightly battered and deep-fried tofu in dashi broth.",
    },
    {
        "code": "A8",
        "name": "Jalapeno Bomb",
        "price": 8.95,
        "category": "Appetizers",
        "spicy": True,
        "desc": "4 pieces of stuffed jalapenos, deep fried.",
    },
    {
        "code": "A9",
        "name": "Takoyaki Octopus Ball",
        "price": 8.95,
        "category": "Appetizers",
        "spicy": False,
        "desc": "5 pieces of Japanese octopus balls topped with bonito flakes and sauce.",
    },
    {
        "code": "A10",
        "name": "Crispy Calamari",
        "price": 8.95,
        "category": "Appetizers",
        "spicy": False,
        "desc": "Lightly battered and fried calamari.",
    },
    {
        "code": "A11",
        "name": "Popcorn Chicken",
        "price": 7.95,
        "category": "Appetizers",
        "spicy": False,
        "desc": "Bite-sized crispy fried chicken pieces.",
    },
    {
        "code": "A12",
        "name": "Fried Shrimp Shumai",
        "price": 6.95,
        "category": "Appetizers",
        "spicy": False,
        "desc": "6 pieces of fried shrimp shumai dumplings.",
    },
    {
        "code": "A13",
        "name": "Pork or Chicken Katsu",
        "price": 7.95,
        "category": "Appetizers",
        "spicy": False,
        "desc": "Panko-breaded katsu cutlet. Choice of pork or chicken.",
    },
    {
        "code": "A14",
        "name": "Kimchi Fries",
        "price": 7.95,
        "category": "Appetizers",
        "spicy": True,
        "desc": "Fries loaded with kimchi and spicy toppings.",
    },
    {
        "code": "A15",
        "name": "Yummy Chashu Bun",
        "price": 6.95,
        "category": "Appetizers",
        "spicy": False,
        "desc": "2 pieces of fluffy steamed buns filled with chashu pork.",
    },
    {
        "code": "A16",
        "name": "Tempura Asparagus",
        "price": 8.95,
        "category": "Appetizers",
        "spicy": True,
        "desc": "Lightly battered tempura asparagus with spicy seasoning.",
    },
    {
        "code": "A17",
        "name": "Tempura Vegetable",
        "price": 7.95,
        "category": "Appetizers",
        "spicy": False,
        "desc": "Assorted vegetables in light tempura batter.",
    },
    {
        "code": "A18",
        "name": "Tempura Sweet Potato",
        "price": 7.95,
        "category": "Appetizers",
        "spicy": False,
        "desc": "Sweet potato in light tempura batter.",
    },
    {
        "code": "A19",
        "name": "Tempura Shrimp",
        "price": 9.99,
        "category": "Appetizers",
        "spicy": False,
        "desc": "5 pieces of shrimp in light tempura batter.",
    },
    # ------------------------------------------------------------------
    # RAMEN
    # ------------------------------------------------------------------
    {
        "code": "R1",
        "name": "Tonkotsu Ramen",
        "price": 13.95,
        "category": "Ramen",
        "spicy": False,
        "desc": "Rich and creamy pork bone broth ramen.",
    },
    {
        "code": "R2",
        "name": "Yummy Chicken Ramen",
        "price": 13.95,
        "category": "Ramen",
        "spicy": True,
        "desc": "Spicy chicken broth ramen.",
    },
    {
        "code": "R3",
        "name": "Miso Ramen",
        "price": 13.95,
        "category": "Ramen",
        "spicy": False,
        "desc": "Savory miso broth ramen. Choice of pork or chicken broth, spicy or nonspicy.",
    },
    {
        "code": "R4",
        "name": "Korean Seafood Ramen",
        "price": 15.95,
        "category": "Ramen",
        "spicy": True,
        "desc": "Spicy Korean-style broth with mixed seafood.",
    },
    {
        "code": "R5",
        "name": "Kikko Special Ramen",
        "price": 15.95,
        "category": "Ramen",
        "spicy": False,
        "desc": "Chef's signature ramen with premium toppings.",
    },
    {
        "code": "R6",
        "name": "Wonton Ramen",
        "price": 13.95,
        "category": "Ramen",
        "spicy": False,
        "desc": "Classic broth ramen with pork wontons.",
    },
    {
        "code": "R7",
        "name": "Curry Ramen",
        "price": 13.95,
        "category": "Ramen",
        "spicy": True,
        "desc": "Spicy curry broth ramen. Choice of pork or chicken.",
    },
    {
        "code": "R8",
        "name": "Vegetable Ramen",
        "price": 13.95,
        "category": "Ramen",
        "spicy": False,
        "desc": "Light vegetable broth ramen with assorted vegetables.",
    },
    {
        "code": "R9",
        "name": "Tan Tan Ramen",
        "price": 13.95,
        "category": "Ramen",
        "spicy": False,
        "desc": "Japanese-style dan dan noodles in sesame and pork broth.",
    },
    {
        "code": "R10",
        "name": "Beef Ramen",
        "price": 15.95,
        "category": "Ramen",
        "spicy": False,
        "desc": "Hearty beef broth ramen with braised beef.",
    },
    {
        "code": "R11",
        "name": "Kimchi Ramen",
        "price": 14.95,
        "category": "Ramen",
        "spicy": True,
        "desc": "Bold and spicy kimchi-based broth ramen.",
    },
    # ------------------------------------------------------------------
    # RAMEN TOPPINGS
    # ------------------------------------------------------------------
    {
        "code": "T1",
        "name": "Green Onion",
        "price": 1.95,
        "category": "Ramen Toppings",
        "spicy": False,
        "desc": "Add-on: fresh green onion.",
    },
    {
        "code": "T2",
        "name": "Nori",
        "price": 1.95,
        "category": "Ramen Toppings",
        "spicy": False,
        "desc": "Add-on: dried seaweed sheet.",
    },
    {
        "code": "T3",
        "name": "Bamboo Shoot",
        "price": 1.95,
        "category": "Ramen Toppings",
        "spicy": False,
        "desc": "Add-on: marinated bamboo shoots.",
    },
    {
        "code": "T4",
        "name": "Corn",
        "price": 1.95,
        "category": "Ramen Toppings",
        "spicy": False,
        "desc": "Add-on: sweet corn kernels.",
    },
    {
        "code": "T5",
        "name": "Mushroom",
        "price": 1.95,
        "category": "Ramen Toppings",
        "spicy": False,
        "desc": "Add-on: sliced mushrooms.",
    },
    {
        "code": "T6",
        "name": "Bean Sprout",
        "price": 1.95,
        "category": "Ramen Toppings",
        "spicy": False,
        "desc": "Add-on: fresh bean sprouts.",
    },
    {
        "code": "T7",
        "name": "Tofu",
        "price": 1.95,
        "category": "Ramen Toppings",
        "spicy": False,
        "desc": "Add-on: soft tofu.",
    },
    {
        "code": "T8",
        "name": "Butter",
        "price": 1.95,
        "category": "Ramen Toppings",
        "spicy": False,
        "desc": "Add-on: pat of butter.",
    },
    {
        "code": "T9",
        "name": "Egg",
        "price": 1.95,
        "category": "Ramen Toppings",
        "spicy": False,
        "desc": "Add-on: soft-boiled marinated egg.",
    },
    {
        "code": "T10",
        "name": "Kimchi",
        "price": 2.50,
        "category": "Ramen Toppings",
        "spicy": True,
        "desc": "Add-on: fermented kimchi.",
    },
    {
        "code": "T11",
        "name": "Chashu Pork",
        "price": 2.50,
        "category": "Ramen Toppings",
        "spicy": False,
        "desc": "Add-on: braised chashu pork slices.",
    },
    {
        "code": "T12",
        "name": "Chicken",
        "price": 2.50,
        "category": "Ramen Toppings",
        "spicy": False,
        "desc": "Add-on: sliced chicken.",
    },
    {
        "code": "T13",
        "name": "Wonton",
        "price": 2.50,
        "category": "Ramen Toppings",
        "spicy": False,
        "desc": "Add-on: pork wontons.",
    },
    {
        "code": "T14",
        "name": "Fish Cake",
        "price": 2.50,
        "category": "Ramen Toppings",
        "spicy": False,
        "desc": "Add-on: sliced Japanese fish cake (narutomaki).",
    },
    {
        "code": "T15",
        "name": "Squid",
        "price": 2.50,
        "category": "Ramen Toppings",
        "spicy": False,
        "desc": "Add-on: tender squid.",
    },
    {
        "code": "T16",
        "name": "Crab Meat",
        "price": 2.50,
        "category": "Ramen Toppings",
        "spicy": False,
        "desc": "Add-on: crab meat.",
    },
    {
        "code": "T17",
        "name": "Shrimp",
        "price": 6.00,
        "category": "Ramen Toppings",
        "spicy": False,
        "desc": "Add-on: 4 pieces of shrimp.",
    },
    {
        "code": "T18",
        "name": "Beef Brisket",
        "price": 6.00,
        "category": "Ramen Toppings",
        "spicy": False,
        "desc": "Add-on: braised beef brisket.",
    },
    # ------------------------------------------------------------------
    # FRIED RICE
    # ------------------------------------------------------------------
    {
        "code": "F1",
        "name": "Chicken Fried Rice",
        "price": 11.95,
        "category": "Fried Rice & Yaki Udon",
        "spicy": False,
        "desc": "Wok-fried rice with chicken.",
    },
    {
        "code": "F2",
        "name": "Beef Fried Rice",
        "price": 12.95,
        "category": "Fried Rice & Yaki Udon",
        "spicy": False,
        "desc": "Wok-fried rice with beef.",
    },
    {
        "code": "F3",
        "name": "Shrimp Fried Rice",
        "price": 12.95,
        "category": "Fried Rice & Yaki Udon",
        "spicy": False,
        "desc": "Wok-fried rice with shrimp.",
    },
    {
        "code": "F4",
        "name": "Veggie Fried Rice",
        "price": 10.95,
        "category": "Fried Rice & Yaki Udon",
        "spicy": False,
        "desc": "Wok-fried rice with assorted vegetables.",
    },
    {
        "code": "F5",
        "name": "Pork Chashu Fried Rice",
        "price": 11.95,
        "category": "Fried Rice & Yaki Udon",
        "spicy": False,
        "desc": "Wok-fried rice with braised chashu pork.",
    },
    {
        "code": "F6",
        "name": "Combo Fried Rice",
        "price": 12.95,
        "category": "Fried Rice & Yaki Udon",
        "spicy": False,
        "desc": "Wok-fried rice with chicken, beef, and shrimp.",
    },
    # ------------------------------------------------------------------
    # YAKI UDON
    # ------------------------------------------------------------------
    {
        "code": "F7",
        "name": "Chicken Yaki Udon",
        "price": 13.95,
        "category": "Fried Rice & Yaki Udon",
        "spicy": False,
        "desc": "Stir-fried thick udon noodles with chicken.",
    },
    {
        "code": "F8",
        "name": "Beef Yaki Udon",
        "price": 14.95,
        "category": "Fried Rice & Yaki Udon",
        "spicy": False,
        "desc": "Stir-fried thick udon noodles with beef.",
    },
    {
        "code": "F9",
        "name": "Shrimp Yaki Udon",
        "price": 14.95,
        "category": "Fried Rice & Yaki Udon",
        "spicy": False,
        "desc": "Stir-fried thick udon noodles with shrimp.",
    },
    {
        "code": "F10",
        "name": "Veggie Yaki Udon",
        "price": 13.95,
        "category": "Fried Rice & Yaki Udon",
        "spicy": False,
        "desc": "Stir-fried thick udon noodles with vegetables.",
    },
    {
        "code": "F11",
        "name": "Combo Yaki Udon",
        "price": 14.95,
        "category": "Fried Rice & Yaki Udon",
        "spicy": False,
        "desc": "Stir-fried thick udon noodles with chicken, beef, and shrimp.",
    },
    # ------------------------------------------------------------------
    # DINNER SPECIALS (with soup + salad + rice)
    # ------------------------------------------------------------------
    {
        "code": "D1",
        "name": "Teriyaki Chicken Dinner",
        "price": 17.95,
        "category": "Dinner Specials",
        "spicy": False,
        "desc": "Grilled teriyaki chicken. Served with soup, salad, and rice. Choice of white or fried rice (+$1.25).",
    },
    {
        "code": "D2",
        "name": "Teriyaki Salmon Dinner",
        "price": 18.95,
        "category": "Dinner Specials",
        "spicy": False,
        "desc": "Grilled teriyaki salmon. Served with soup, salad, and rice. Choice of white or fried rice (+$1.25).",
    },
    {
        "code": "D3",
        "name": "Teriyaki Shrimp Dinner",
        "price": 18.95,
        "category": "Dinner Specials",
        "spicy": False,
        "desc": "Grilled teriyaki shrimp. Served with soup, salad, and rice. Choice of white or fried rice (+$1.25).",
    },
    {
        "code": "D4",
        "name": "Teriyaki Veggie Dinner",
        "price": 15.95,
        "category": "Dinner Specials",
        "spicy": False,
        "desc": "Grilled teriyaki mixed vegetables. Served with soup, salad, and rice. Choice of white or fried rice (+$1.25).",
    },
    {
        "code": "D5",
        "name": "Beef Gyudon Dinner",
        "price": 17.95,
        "category": "Dinner Specials",
        "spicy": False,
        "desc": "Savory beef gyudon over rice. Served with soup and salad. Choice of white or fried rice (+$1.25).",
    },
    {
        "code": "D6",
        "name": "Chicken Katsu Dinner",
        "price": 15.95,
        "category": "Dinner Specials",
        "spicy": False,
        "desc": "Panko-breaded chicken cutlet. Served with soup, salad, and rice. Choice of white or fried rice (+$1.25).",
    },
    {
        "code": "D7",
        "name": "Pork Katsu Dinner",
        "price": 15.95,
        "category": "Dinner Specials",
        "spicy": False,
        "desc": "Panko-breaded pork cutlet. Served with soup, salad, and rice. Choice of white or fried rice (+$1.25).",
    },
    {
        "code": "D8",
        "name": "Curry Chicken Dinner",
        "price": 15.95,
        "category": "Dinner Specials",
        "spicy": False,
        "desc": "Japanese curry with chicken. Served with soup, salad, and rice. Choice of white or fried rice (+$1.25).",
    },
    {
        "code": "D9",
        "name": "Yakiniku Beef Dinner",
        "price": 17.95,
        "category": "Dinner Specials",
        "spicy": False,
        "desc": "Grilled Japanese BBQ beef. Served with soup, salad, and rice. Choice of white or fried rice (+$1.25).",
    },
    {
        "code": "D10",
        "name": "Tempura Shrimp Dinner",
        "price": 17.95,
        "category": "Dinner Specials",
        "spicy": False,
        "desc": "Light tempura shrimp. Served with soup, salad, and rice. Choice of white or fried rice (+$1.25).",
    },
    {
        "code": "D11",
        "name": "Unagi Don Dinner",
        "price": 21.95,
        "category": "Dinner Specials",
        "spicy": False,
        "desc": "Grilled eel over rice. Served with soup and salad. Choice of white or fried rice (+$1.25).",
    },
    # ------------------------------------------------------------------
    # LUNCH BENTO (Mon-Fri 11AM-3PM only)
    # includes side choice (miso soup or house salad) + rice choice
    # ------------------------------------------------------------------
    {
        "code": "L1",
        "name": "Teriyaki Chicken Bento",
        "price": 11.95,
        "category": "Lunch Bento",
        "spicy": False,
        "desc": "Teriyaki chicken bento. Mon-Fri 11AM-3PM only. Includes side and rice. Fried rice +$1.25.",
    },
    {
        "code": "L2",
        "name": "Teriyaki Salmon Bento",
        "price": 12.95,
        "category": "Lunch Bento",
        "spicy": False,
        "desc": "Teriyaki salmon bento. Mon-Fri 11AM-3PM only. Includes side and rice. Fried rice +$1.25.",
    },
    {
        "code": "L3",
        "name": "Chicken Katsu Bento",
        "price": 11.95,
        "category": "Lunch Bento",
        "spicy": False,
        "desc": "Chicken katsu bento. Mon-Fri 11AM-3PM only. Includes side and rice. Fried rice +$1.25.",
    },
    {
        "code": "L4",
        "name": "Pork Katsu Bento",
        "price": 11.95,
        "category": "Lunch Bento",
        "spicy": False,
        "desc": "Pork katsu bento. Mon-Fri 11AM-3PM only. Includes side and rice. Fried rice +$1.25.",
    },
    {
        "code": "L5",
        "name": "Curry Bento",
        "price": 11.95,
        "category": "Lunch Bento",
        "spicy": False,
        "desc": "Japanese curry bento. Mon-Fri 11AM-3PM only. Choice of chicken or pork. Includes side and rice. Fried rice +$1.25.",
    },
    {
        "code": "L6",
        "name": "Beef Gyudon Bento",
        "price": 12.95,
        "category": "Lunch Bento",
        "spicy": False,
        "desc": "Beef gyudon bento. Mon-Fri 11AM-3PM only. Includes side and rice. Fried rice +$1.25.",
    },
    {
        "code": "L7",
        "name": "Yakiniku Beef Bento",
        "price": 12.95,
        "category": "Lunch Bento",
        "spicy": False,
        "desc": "Yakiniku beef bento. Mon-Fri 11AM-3PM only. Includes side and rice. Fried rice +$1.25.",
    },
    {
        "code": "L8",
        "name": "Teriyaki Shrimp Bento",
        "price": 12.95,
        "category": "Lunch Bento",
        "spicy": False,
        "desc": "Teriyaki shrimp bento. Mon-Fri 11AM-3PM only. Includes side and rice. Fried rice +$1.25.",
    },
    {
        "code": "L9",
        "name": "Tempura Shrimp Bento",
        "price": 12.95,
        "category": "Lunch Bento",
        "spicy": False,
        "desc": "Tempura shrimp bento. Mon-Fri 11AM-3PM only. Includes side and rice. Fried rice +$1.25.",
    },
    {
        "code": "L10",
        "name": "Teriyaki Veggie Bento",
        "price": 11.95,
        "category": "Lunch Bento",
        "spicy": False,
        "desc": "Teriyaki vegetable bento. Mon-Fri 11AM-3PM only. Includes side and rice. Fried rice +$1.25.",
    },
    # ------------------------------------------------------------------
    # POKE BOWL
    # ------------------------------------------------------------------
    {
        "code": "PK1",
        "name": "Poke Bowl Regular",
        "price": 13.95,
        "category": "Poke Bowl",
        "spicy": False,
        "desc": "Regular poke bowl with 2 protein scoops. Choose base, proteins, mixins, sauce, toppings, and crunch.",
    },
    {
        "code": "PK2",
        "name": "Poke Bowl Large",
        "price": 15.95,
        "category": "Poke Bowl",
        "spicy": False,
        "desc": "Large poke bowl with 3 protein scoops. Choose base, proteins, mixins, sauce, toppings, and crunch.",
    },
    # ------------------------------------------------------------------
    # SOUP & SALAD
    # ------------------------------------------------------------------
    {
        "code": "S1",
        "name": "Miso Soup",
        "price": 2.95,
        "category": "Soup & Salad",
        "spicy": False,
        "desc": "Traditional Japanese miso soup with tofu and wakame.",
    },
    {
        "code": "S2",
        "name": "House Salad",
        "price": 3.95,
        "category": "Soup & Salad",
        "spicy": False,
        "desc": "Fresh house salad with ginger dressing.",
    },
    {
        "code": "S3",
        "name": "Seaweed Salad",
        "price": 4.95,
        "category": "Soup & Salad",
        "spicy": False,
        "desc": "Japanese-style seasoned seaweed salad.",
    },
    {
        "code": "S4",
        "name": "Spicy Cucumber Salad",
        "price": 4.95,
        "category": "Soup & Salad",
        "spicy": True,
        "desc": "Sliced cucumber in spicy sesame dressing.",
    },
    {
        "code": "S5",
        "name": "Kimchi",
        "price": 3.95,
        "category": "Soup & Salad",
        "spicy": True,
        "desc": "House fermented kimchi.",
    },
    # ------------------------------------------------------------------
    # KIDS MENU
    # ------------------------------------------------------------------
    {
        "code": "K1",
        "name": "Kids Chicken Teriyaki",
        "price": 7.95,
        "category": "Kids Menu",
        "spicy": False,
        "desc": "Kids portion teriyaki chicken with rice.",
    },
    {
        "code": "K2",
        "name": "Kids Chicken Katsu",
        "price": 7.95,
        "category": "Kids Menu",
        "spicy": False,
        "desc": "Kids portion chicken katsu with rice.",
    },
    {
        "code": "K3",
        "name": "Kids Fried Rice",
        "price": 6.95,
        "category": "Kids Menu",
        "spicy": False,
        "desc": "Kids portion chicken fried rice.",
    },
    {
        "code": "K4",
        "name": "Kids Ramen",
        "price": 7.95,
        "category": "Kids Menu",
        "spicy": False,
        "desc": "Kids portion mild chicken ramen.",
    },
    {
        "code": "K5",
        "name": "Kids Udon",
        "price": 7.95,
        "category": "Kids Menu",
        "spicy": False,
        "desc": "Kids portion plain udon noodle soup.",
    },
    # ------------------------------------------------------------------
    # BUBBLE TEA
    # ------------------------------------------------------------------
    {
        "code": "BT1",
        "name": "Bubble Tea - Original",
        "price": 5.95,
        "category": "Bubble Tea",
        "spicy": False,
        "desc": "Original bubble tea. Add boba +$1.00.",
    },
    {
        "code": "BT3",
        "name": "Bubble Tea - Brown Sugar",
        "price": 5.95,
        "category": "Bubble Tea",
        "spicy": False,
        "desc": "Brown sugar bubble tea. Add boba +$1.00.",
    },
    {
        "code": "BT4",
        "name": "Bubble Tea - Taro",
        "price": 5.95,
        "category": "Bubble Tea",
        "spicy": False,
        "desc": "Taro bubble tea. Add boba +$1.00.",
    },
    {
        "code": "BT5",
        "name": "Bubble Tea - Mango",
        "price": 5.95,
        "category": "Bubble Tea",
        "spicy": False,
        "desc": "Mango bubble tea. Add boba +$1.00.",
    },
    {
        "code": "BT6",
        "name": "Bubble Tea - Cookies & Cream",
        "price": 5.95,
        "category": "Bubble Tea",
        "spicy": False,
        "desc": "Cookies & cream bubble tea. Add boba +$1.00.",
    },
    {
        "code": "BT7",
        "name": "Bubble Tea - Coffee",
        "price": 5.95,
        "category": "Bubble Tea",
        "spicy": False,
        "desc": "Coffee bubble tea. Add boba +$1.00.",
    },
    {
        "code": "BT8",
        "name": "Bubble Tea - Coconut",
        "price": 5.95,
        "category": "Bubble Tea",
        "spicy": False,
        "desc": "Coconut bubble tea. Add boba +$1.00.",
    },
    {
        "code": "BT9",
        "name": "Bubble Tea - Strawberry",
        "price": 5.95,
        "category": "Bubble Tea",
        "spicy": False,
        "desc": "Strawberry bubble tea. Add boba +$1.00.",
    },
    {
        "code": "BT10",
        "name": "Bubble Tea - Thai Tea",
        "price": 5.95,
        "category": "Bubble Tea",
        "spicy": False,
        "desc": "Thai tea bubble tea. Add boba +$1.00.",
    },
    {
        "code": "BT11",
        "name": "Bubble Tea - Avocado Tea",
        "price": 5.95,
        "category": "Bubble Tea",
        "spicy": False,
        "desc": "Avocado tea bubble tea. Add boba +$1.00.",
    },
    # ------------------------------------------------------------------
    # DESSERTS
    # ------------------------------------------------------------------
    {
        "code": "DT1",
        "name": "Mochi Ice Cream",
        "price": 5.95,
        "category": "Desserts",
        "spicy": False,
        "desc": "Soft mochi wrapped ice cream. Choice of green tea, vanilla, strawberry, or chocolate.",
    },
    {
        "code": "DT2",
        "name": "Fried Ice Cream",
        "price": 5.95,
        "category": "Desserts",
        "spicy": False,
        "desc": "Crispy fried ice cream ball.",
    },
    {
        "code": "DT3",
        "name": "Tempura Cheesecake",
        "price": 6.95,
        "category": "Desserts",
        "spicy": False,
        "desc": "Lightly battered and fried cheesecake.",
    },
    {
        "code": "DT4",
        "name": "Ice Cream 3 Scoops",
        "price": 5.95,
        "category": "Desserts",
        "spicy": False,
        "desc": "3 scoops of ice cream. Choose 3 flavors: green tea, vanilla, strawberry, or chocolate.",
    },
    # ------------------------------------------------------------------
    # BEVERAGES
    # ------------------------------------------------------------------
    {
        "code": "B2",
        "name": "Coke",
        "price": 2.95,
        "category": "Beverages",
        "spicy": False,
        "desc": "Coca-Cola.",
    },
    {
        "code": "B3",
        "name": "Diet Coke",
        "price": 2.95,
        "category": "Beverages",
        "spicy": False,
        "desc": "Diet Coca-Cola.",
    },
    {
        "code": "B4",
        "name": "Sprite",
        "price": 2.95,
        "category": "Beverages",
        "spicy": False,
        "desc": "Lemon-lime soda.",
    },
    {
        "code": "B5",
        "name": "Orange Juice",
        "price": 2.95,
        "category": "Beverages",
        "spicy": False,
        "desc": "Fresh orange juice.",
    },
    {
        "code": "B6",
        "name": "Lemonade",
        "price": 2.95,
        "category": "Beverages",
        "spicy": False,
        "desc": "House lemonade.",
    },
    {
        "code": "B7",
        "name": "Green Tea",
        "price": 2.95,
        "category": "Beverages",
        "spicy": False,
        "desc": "Hot or iced green tea.",
    },
    {
        "code": "B8",
        "name": "Hot Tea",
        "price": 2.95,
        "category": "Beverages",
        "spicy": False,
        "desc": "Hot Japanese green tea.",
    },
    {
        "code": "B9",
        "name": "Ramune Soda",
        "price": 3.95,
        "category": "Beverages",
        "spicy": False,
        "desc": "Japanese marble soda. Choice of strawberry, lychee, peach, or original.",
    },
]

# ---------------------------------------------------------------------------
# CODE SETS FOR CATEGORY HELPERS
# ---------------------------------------------------------------------------

RAMEN_CODES: list[str] = ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10", "R11"]

LUNCH_BENTO_CODES: list[str] = ["L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8", "L9", "L10"]

# ---------------------------------------------------------------------------
# RAMEN UPGRADE
# Mapping from add-on description → (topping code, surcharge price)
# ---------------------------------------------------------------------------

RAMEN_UPGRADE: dict[str, dict[str, Any]] = {
    "green_onion":  {"code": "T1",  "price": 1.95},
    "nori":         {"code": "T2",  "price": 1.95},
    "bamboo_shoot": {"code": "T3",  "price": 1.95},
    "corn":         {"code": "T4",  "price": 1.95},
    "mushroom":     {"code": "T5",  "price": 1.95},
    "bean_sprout":  {"code": "T6",  "price": 1.95},
    "tofu":         {"code": "T7",  "price": 1.95},
    "butter":       {"code": "T8",  "price": 1.95},
    "egg":          {"code": "T9",  "price": 1.95},
    "kimchi":       {"code": "T10", "price": 2.50},
    "chashu_pork":  {"code": "T11", "price": 2.50},
    "chicken":      {"code": "T12", "price": 2.50},
    "wonton":       {"code": "T13", "price": 2.50},
    "fish_cake":    {"code": "T14", "price": 2.50},
    "squid":        {"code": "T15", "price": 2.50},
    "crab_meat":    {"code": "T16", "price": 2.50},
    "shrimp":       {"code": "T17", "price": 6.00},
    "beef_brisket": {"code": "T18", "price": 6.00},
}

# ---------------------------------------------------------------------------
# POKE BOWL OPTIONS
# ---------------------------------------------------------------------------

POKE_BOWL_OPTIONS: dict[str, list[dict[str, Any]]] = {
    "bases": [
        {"name": "Sushi Rice",  "price_extra": 0.0},
        {"name": "Brown Rice",  "price_extra": 0.0},
        {"name": "Salad",       "price_extra": 0.0},
    ],
    "proteins": [
        {"name": "Ahi Tuna",        "price_extra": 0.0},
        {"name": "Salmon",          "price_extra": 0.0},
        {"name": "Shrimp",          "price_extra": 0.0},
        {"name": "Spicy Tuna",      "price_extra": 0.0},
        {"name": "Spicy Salmon",    "price_extra": 0.0},
        {"name": "Chicken",         "price_extra": 0.0},
        {"name": "Tofu",            "price_extra": 0.0},
        {"name": "Shrimp Tempura",  "price_extra": 0.0},
    ],
    "mixins": [
        {"name": "Edamame",      "price_extra": 0.0},
        {"name": "Cucumber",     "price_extra": 0.0},
        {"name": "Mango",        "price_extra": 0.0},
        {"name": "Pineapple",    "price_extra": 0.0},
        {"name": "Cilantro",     "price_extra": 0.0},
        {"name": "Jalapeno",     "price_extra": 0.0},
        {"name": "Spinach",      "price_extra": 0.0},
        {"name": "Lettuce",      "price_extra": 0.0},
        {"name": "Carrot",       "price_extra": 0.0},
        {"name": "Sweet Corn",   "price_extra": 0.0},
        {"name": "Purple Onion", "price_extra": 0.0},
        {"name": "Sweet Onion",  "price_extra": 0.0},
    ],
    "sauces": [
        {"name": "Spicy Mayo",      "price_extra": 0.0},
        {"name": "Eel Sauce",       "price_extra": 0.0},
        {"name": "Sesame Ponzu",    "price_extra": 0.0},
        {"name": "Yummy Sauce",     "price_extra": 0.0},
        {"name": "Umami Shoyu",     "price_extra": 0.0},
        {"name": "Sriracha Aioli",  "price_extra": 0.0},
        {"name": "Sweet Chili",     "price_extra": 0.0},
        {"name": "Wasabi Aioli",    "price_extra": 0.0},
        {"name": "Spicy Ginger",    "price_extra": 0.0},
    ],
    "toppings": [
        {"name": "Masago",          "price_extra": 0.0},
        {"name": "Oshinko",         "price_extra": 0.0},
        {"name": "Sesame Seeds",    "price_extra": 0.0},
        {"name": "Seaweed Salad",   "price_extra": 0.0},
        {"name": "Avocado",         "price_extra": 1.00},
        {"name": "Cream Cheese",    "price_extra": 1.00},
        {"name": "Crab Salad",      "price_extra": 1.00},
        {"name": "Wasabi",          "price_extra": 0.0},
        {"name": "Pickled Ginger",  "price_extra": 0.0},
        {"name": "Green Onion",     "price_extra": 0.0},
        {"name": "Tomato",          "price_extra": 0.0},
    ],
    "crunch": [
        {"name": "Garlic Crisps",  "price_extra": 0.0},
        {"name": "Wonton Crisps",  "price_extra": 0.0},
        {"name": "Onion Crisps",   "price_extra": 0.0},
        {"name": "Shredded Nori",  "price_extra": 0.0},
    ],
}

# ---------------------------------------------------------------------------
# CHOICE REQUIREMENTS
# Each value is a list of choice dicts:
#   {
#     "key":     internal identifier,
#     "prompt":  what the agent should ask,
#     "options": list of valid option strings,
#     "price_extra": optional dict mapping option → surcharge (0.0 if none),
#   }
# ---------------------------------------------------------------------------

CHOICE_REQUIREMENTS: dict[str, list[dict[str, Any]]] = {
    # ---- Appetizers ----
    "A6": [
        {
            "key": "cooking_method",
            "prompt": "Would you like that steamed or pan fried?",
            "options": ["steamed", "pan fried"],
            "price_extra": {"steamed": 0.0, "pan fried": 0.0},
        }
    ],
    "A13": [
        {
            "key": "protein",
            "prompt": "Would you like pork katsu or chicken katsu?",
            "options": ["pork", "chicken"],
            "price_extra": {"pork": 0.0, "chicken": 0.0},
        }
    ],
    # ---- Ramen ----
    "R3": [
        {
            "key": "protein",
            "prompt": "For the miso ramen, would you like pork or chicken broth?",
            "options": ["pork", "chicken"],
            "price_extra": {"pork": 0.0, "chicken": 0.0},
        },
        {
            "key": "spice",
            "prompt": "And would you like it spicy or nonspicy?",
            "options": ["spicy", "nonspicy"],
            "price_extra": {"spicy": 0.0, "nonspicy": 0.0},
        },
    ],
    "R7": [
        {
            "key": "protein",
            "prompt": "For the curry ramen, would you like pork or chicken?",
            "options": ["pork", "chicken"],
            "price_extra": {"pork": 0.0, "chicken": 0.0},
        }
    ],
    # ---- Dinner Specials ----
    **{
        code: [
            {
                "key": "rice",
                "prompt": "Would you like white rice or fried rice? Fried rice is an extra $1.25.",
                "options": ["white rice", "fried rice"],
                "price_extra": {"white rice": 0.0, "fried rice": 1.25},
            }
        ]
        for code in ["D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8", "D9", "D10", "D11"]
    },
    # ---- Lunch Bento (no protein choice) ----
    **{
        code: [
            {
                "key": "side",
                "prompt": "For your bento side, would you like miso soup or house salad?",
                "options": ["miso soup", "house salad"],
                "price_extra": {"miso soup": 0.0, "house salad": 0.0},
            },
            {
                "key": "rice",
                "prompt": "Would you like white rice or fried rice? Fried rice is an extra $1.25.",
                "options": ["white rice", "fried rice"],
                "price_extra": {"white rice": 0.0, "fried rice": 1.25},
            },
        ]
        for code in ["L1", "L2", "L3", "L4", "L6", "L7", "L8", "L9", "L10"]
    },
    # ---- Lunch Bento L5 (protein + side + rice) ----
    "L5": [
        {
            "key": "protein",
            "prompt": "For the curry bento, would you like chicken or pork?",
            "options": ["chicken", "pork"],
            "price_extra": {"chicken": 0.0, "pork": 0.0},
        },
        {
            "key": "side",
            "prompt": "For your bento side, would you like miso soup or house salad?",
            "options": ["miso soup", "house salad"],
            "price_extra": {"miso soup": 0.0, "house salad": 0.0},
        },
        {
            "key": "rice",
            "prompt": "Would you like white rice or fried rice? Fried rice is an extra $1.25.",
            "options": ["white rice", "fried rice"],
            "price_extra": {"white rice": 0.0, "fried rice": 1.25},
        },
    ],
    # ---- Desserts ----
    "DT1": [
        {
            "key": "flavor",
            "prompt": "What flavor of mochi ice cream would you like? We have green tea, vanilla, strawberry, or chocolate.",
            "options": ["green tea", "vanilla", "strawberry", "chocolate"],
            "price_extra": {"green tea": 0.0, "vanilla": 0.0, "strawberry": 0.0, "chocolate": 0.0},
        }
    ],
    "DT4": [
        {
            "key": "flavor_1",
            "prompt": "What's your first flavor? We have green tea, vanilla, strawberry, or chocolate.",
            "options": ["green tea", "vanilla", "strawberry", "chocolate"],
            "price_extra": {"green tea": 0.0, "vanilla": 0.0, "strawberry": 0.0, "chocolate": 0.0},
        },
        {
            "key": "flavor_2",
            "prompt": "What's your second flavor?",
            "options": ["green tea", "vanilla", "strawberry", "chocolate"],
            "price_extra": {"green tea": 0.0, "vanilla": 0.0, "strawberry": 0.0, "chocolate": 0.0},
        },
        {
            "key": "flavor_3",
            "prompt": "And your third flavor?",
            "options": ["green tea", "vanilla", "strawberry", "chocolate"],
            "price_extra": {"green tea": 0.0, "vanilla": 0.0, "strawberry": 0.0, "chocolate": 0.0},
        },
    ],
    # ---- Beverages ----
    "B9": [
        {
            "key": "flavor",
            "prompt": "What flavor Ramune soda? We have strawberry, lychee, peach, or original.",
            "options": ["strawberry", "lychee", "peach", "original"],
            "price_extra": {"strawberry": 0.0, "lychee": 0.0, "peach": 0.0, "original": 0.0},
        }
    ],
    # ---- Bubble Tea (boba add-on) ----
    **{
        code: [
            {
                "key": "boba",
                "prompt": "Would you like to add boba for an extra $1.00?",
                "options": ["yes", "no"],
                "price_extra": {"yes": 1.00, "no": 0.0},
            }
        ]
        for code in ["BT1", "BT2", "BT3", "BT4", "BT5", "BT6", "BT7", "BT8", "BT9", "BT10"]
    },
}

# ---------------------------------------------------------------------------
# BUSINESS HOURS
# key: ISO weekday (1=Monday … 7=Sunday)
# value: (open_hour, open_minute, close_hour, close_minute)  24-hour clock
# ---------------------------------------------------------------------------

BUSINESS_HOURS: dict[int, tuple[int, int, int, int]] = {
    1: (11, 0, 21, 30),  # Monday
    2: (11, 0, 21, 30),  # Tuesday
    3: (11, 0, 21, 30),  # Wednesday
    4: (11, 0, 21, 30),  # Thursday
    5: (11, 0, 22, 0),   # Friday
    6: (11, 0, 22, 0),   # Saturday
    7: (11, 0, 21, 30),  # Sunday
}

_CHICAGO_TZ = ZoneInfo("America/Chicago")

# ---------------------------------------------------------------------------
# INTERNAL LOOKUP TABLE (built once at import time)
# ---------------------------------------------------------------------------

_MENU_BY_CODE: dict[str, dict[str, Any]] = {item["code"]: item for item in MENU}

# ---------------------------------------------------------------------------
# PUBLIC HELPER FUNCTIONS
# ---------------------------------------------------------------------------


def is_open(at: datetime | None = None) -> bool:
    """Return True if the restaurant is currently open (America/Chicago time).

    Parameters
    ----------
    at:
        Optional datetime to check. Defaults to now. If naive, it is treated
        as America/Chicago local time.
    """
    if at is None:
        now = datetime.now(_CHICAGO_TZ)
    elif at.tzinfo is None:
        now = at.replace(tzinfo=_CHICAGO_TZ)
    else:
        now = at.astimezone(_CHICAGO_TZ)

    weekday = now.isoweekday()  # 1 = Monday, 7 = Sunday
    hours = BUSINESS_HOURS.get(weekday)
    if hours is None:
        return False

    open_h, open_m, close_h, close_m = hours
    open_minutes = open_h * 60 + open_m
    close_minutes = close_h * 60 + close_m
    current_minutes = now.hour * 60 + now.minute

    return open_minutes <= current_minutes < close_minutes


def is_lunch_bento_available(at: datetime | None = None) -> bool:
    """Return True if lunch bento is currently available (Mon-Fri 11AM-3PM Chicago time)."""
    if at is None:
        now = datetime.now(_CHICAGO_TZ)
    elif at.tzinfo is None:
        now = at.replace(tzinfo=_CHICAGO_TZ)
    else:
        now = at.astimezone(_CHICAGO_TZ)

    if now.isoweekday() >= 6:  # Saturday or Sunday
        return False

    current_minutes = now.hour * 60 + now.minute
    return (11 * 60) <= current_minutes < (15 * 60)


def is_ramen(code: str) -> bool:
    """Return True if the item code is a ramen bowl."""
    return code.upper() in RAMEN_CODES


def is_lunch_bento(code: str) -> bool:
    """Return True if the item code is a lunch bento item."""
    return code.upper() in LUNCH_BENTO_CODES


def get_choices_for_item(code: str) -> list[dict[str, Any]]:
    """Return the list of required choice dicts for the given item code.

    Returns an empty list when no choices are required.
    """
    return CHOICE_REQUIREMENTS.get(code.upper(), [])


def find_item(query: str) -> dict[str, Any] | None:
    """Fuzzy-search the menu and return the best matching item dict, or None.

    Search priority:
    1. Exact code match (case-insensitive)  e.g. "r1", "R1"
    2. Exact name match (case-insensitive)
    3. Substring match on name
    4. Fuzzy scoring via difflib.SequenceMatcher (threshold 0.4)

    Returns the single best match, or None if nothing scores above the
    fuzzy threshold.
    """
    q = query.strip()
    q_upper = q.upper()
    q_lower = q.lower()

    # 1. Exact code match
    if q_upper in _MENU_BY_CODE:
        return _MENU_BY_CODE[q_upper]

    # 2. Exact name match (case-insensitive)
    for item in MENU:
        if item["name"].lower() == q_lower:
            return item

    # 3. Substring match — collect all candidates, return first (by menu order)
    substring_matches: list[dict[str, Any]] = [
        item for item in MENU if q_lower in item["name"].lower()
    ]
    if len(substring_matches) == 1:
        return substring_matches[0]
    if len(substring_matches) > 1:
        # Return the shortest-name match (most specific)
        return min(substring_matches, key=lambda x: len(x["name"]))

    # 4. Fuzzy scoring
    best_item: dict[str, Any] | None = None
    best_score: float = 0.0

    for item in MENU:
        name_lower = item["name"].lower()

        # Score against full name
        score = difflib.SequenceMatcher(None, q_lower, name_lower).ratio()

        # Also score against each word in the name for short queries
        for word in name_lower.split():
            word_score = difflib.SequenceMatcher(None, q_lower, word).ratio()
            score = max(score, word_score * 0.85)  # slight penalty for word-only match

        if score > best_score:
            best_score = score
            best_item = item

    if best_score >= 0.4:
        return best_item

    return None
