"""
assets.py
---------
Caches skin/bundle names, images, content-tier (rarity) colors, and
weapon icons from the free public valorant-api.com dataset so we don't
have to ship this data ourselves. Loaded once at bot startup.
"""

import aiohttp

SKINS_URL = "https://valorant-api.com/v1/weapons/skins"
TIERS_URL = "https://valorant-api.com/v1/contenttiers"
BUNDLES_URL = "https://valorant-api.com/v1/bundles"

# The currency UUID Riot uses for Valorant Points in storefront "Cost" dicts.
VP_CURRENCY_ID = "85ad13f7-3d1b-5128-9eb2-7cd8ee0b5741"

_skin_cache: dict[str, dict] = {}     # keyed by skin LEVEL uuid (what offers reference)
_tier_cache: dict[str, dict] = {}     # keyed by content-tier uuid
_bundle_cache: dict[str, dict] = {}


async def load_assets() -> None:
    """Populate the in-memory caches. Call once when the bot starts."""
    async with aiohttp.ClientSession() as session:
        async with session.get(TIERS_URL) as resp:
            data = await resp.json()
            for tier in data["data"]:
                # highlightColor is an 8-char RRGGBBAA hex string.
                hex_rgb = (tier.get("highlightColor") or "FFFFFFFF")[:6]
                _tier_cache[tier["uuid"]] = {
                    "name": tier.get("displayName", "Unknown Tier"),
                    "color": int(hex_rgb, 16),
                    "icon": tier.get("displayIcon"),
                }

        async with session.get(SKINS_URL) as resp:
            data = await resp.json()
            for skin in data["data"]:
                tier = _tier_cache.get(
                    skin.get("contentTierUuid"),
                    {"name": "Standard", "color": 0x5A5A5A, "icon": None},
                )
                for level in skin.get("levels", []):
                    _skin_cache[level["uuid"]] = {
                        "name": level.get("displayName") or skin.get("displayName", "Unknown Skin"),
                        "icon": level.get("displayIcon") or skin.get("displayIcon"),
                        "tier_name": tier["name"],
                        "tier_color": tier["color"],
                        "tier_icon": tier["icon"],
                    }

        async with session.get(BUNDLES_URL) as resp:
            data = await resp.json()
            for item in data["data"]:
                _bundle_cache[item["uuid"]] = {
                    "name": item.get("displayName", "Unknown Bundle"),
                    "icon": item.get("displayIcon"),
                }


def get_skin(uuid: str) -> dict:
    return _skin_cache.get(uuid, {
        "name": "Unknown Skin",
        "icon": None,
        "tier_name": "Standard",
        "tier_color": 0x5A5A5A,
        "tier_icon": None,
    })


def get_bundle(uuid: str) -> dict:
    return _bundle_cache.get(uuid, {"name": "Unknown Bundle", "icon": None})