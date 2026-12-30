"""Story Mode item catalog and drop rolls (game_mechanics_items_specification)."""
from dataclasses import dataclass
import random

import settings


@dataclass(frozen=True)
class ItemDef:
    key: str
    name: str
    category: str
    rarity: str
    effect: str
    short: str
    heal: int = 0
    passive: bool = False


CATALOG = (
    ItemDef("cookie", "Cookie", "Healing", "Common", "Restore 5 HP.", "Heal 5 HP", heal=5),
    ItemDef("apple", "Apple", "Healing", "Common", "Restore 7 HP.", "Heal 7 HP", heal=7),
    ItemDef("ice_cream", "Ice cream", "Healing", "Common", "Restore 10 HP.", "Heal 10 HP", heal=10),
    ItemDef("bad_apple", "Bad apple", "Direct Damage", "Common",
            "Deal 4 dmg to the opponent; 80% chance for +2 dmg.", "4 dmg (80%: +2)"),
    ItemDef("calculus_test", "Calculus test", "Direct Damage", "Common",
            "Deal 10 dmg to BOTH sides (unblockable).", "10 dmg to BOTH"),
    ItemDef("cheat_sheet", "Cheat sheet", "Defensive", "Epic",
            "Passive: refuse death once (consumed).", "Passive: cheat death",
            passive=True),
    ItemDef("mu_jersey", "MU Jersey", "Direct Damage", "Epic",
            "Deal 20 dmg to a random side (opponent or user).", "20 dmg random side"),
    ItemDef("shield", "Shield", "Defensive", "Common",
            "Block the opponent's first attack during their next turn.", "Block next attack"),
    ItemDef("holy_water", "Holy water", "Defensive", "Common",
            "Reduce incoming damage by 2 until the end of your next turn.", "-2 dmg taken"),
    ItemDef("calculator", "Calculator", "Board Manipulation", "Common",
            "Erase 1 random stone from the board.", "Erase 1 random cell"),
    ItemDef("lock", "Lock", "Support", "Common",
            "Lock the opponent's next move (they can still use items).", "Lock next move"),
    ItemDef("dark_lock", "Dark lock", "Support", "Exclusive",
            "Lock the opponent's entire next turn (no move, no items).", "Skip next turn"),
    ItemDef("chocolate_bar", "Chocolate bar", "Support", "Epic",
            "Clear all active item effects and block new ones until the end of your next turn.",
            "Clear + block items"),
)

ITEMS_BY_KEY = {item.key: item for item in CATALOG}

EPIC_ITEMS = ("cheat_sheet", "mu_jersey", "chocolate_bar")
HEAL_ITEMS = ("cookie", "apple", "ice_cream")
OTHER_ITEMS = (
    "bad_apple",
    "calculus_test",
    "shield",
    "holy_water",
    "calculator",
    "lock",
    "dark_lock",
)


def roll_item(rng=None, story=True, pool=None):
    """Roll one item using the Epic/Heal/Other drop weights from settings."""
    rng = rng or random
    if pool is not None:
        allowed = set(pool)
        epic = tuple(k for k in EPIC_ITEMS if k in allowed)
        heal = tuple(k for k in HEAL_ITEMS if k in allowed)
        other = tuple(k for k in OTHER_ITEMS if k in allowed)
    else:
        # Story Mode random drops never grant final-boss-exclusive Dark lock
        # or Phase-2-only Chocolate bar.
        epic = (
            tuple(k for k in EPIC_ITEMS if k != "chocolate_bar")
            if story else EPIC_ITEMS
        )
        heal = HEAL_ITEMS
        other = tuple(k for k in OTHER_ITEMS if k != "dark_lock")

    groups = [
        (name, items)
        for name, items in (("epic", epic), ("heal", heal), ("other", other))
        if items
    ]
    if not groups:
        return rng.choice(HEAL_ITEMS)

    weights = settings.STORY_DROP_WEIGHTS
    total = sum(weights[name] for name, _ in groups)
    roll = rng.random() * total
    picked = groups[-1][1]
    for name, items in groups:
        weight = weights[name]
        if roll < weight:
            picked = items
            break
        roll -= weight
    return rng.choice(picked)


def roll_starting_items(rng=None, count=None, story=True, pool=None):
    """Fill independent item slots with random drops (duplicates allowed)."""
    count = settings.STORY_ITEM_SLOTS if count is None else count
    return [roll_item(rng, story=story, pool=pool) for _ in range(count)]
