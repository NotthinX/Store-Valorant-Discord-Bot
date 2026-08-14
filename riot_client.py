"""
riot_client.py
--------------
Handles Riot RSO authentication and Valorant storefront requests.

Flow:
  1. login_from_redirect_url() -> RiotSession
  2. get_storefront()          -> fetch the daily shop

Riot ID:
  The Riot /userinfo endpoint returns account information inside:

    "acct": {
        "game_name": "Syntax",
        "tag_line": "401"
    }

  This module stores it as:

    riot_id = "Syntax#401"
"""

from __future__ import annotations

import base64
import json
import re
import time
from dataclasses import dataclass

import aiohttp


# ===========================================================================
# Riot Client Configuration
# ===========================================================================

CLIENT_PLATFORM = base64.b64encode(
    json.dumps({
        "platformType": "PC",
        "platformOS": "Windows",
        "platformOSVersion": "10.0.19042.1.256.64bit",
        "platformChipset": "Unknown",
    }).encode()
).decode()


AUTH_BASE = "https://auth.riotgames.com"

ENTITLEMENTS_URL = (
    "https://entitlements.auth.riotgames.com/api/token/v1"
)

USERINFO_URL = (
    "https://auth.riotgames.com/userinfo"
)

GEO_URL = (
    "https://riot-geo.pas.si.riotgames.com/pas/v1/product/valorant"
)

VERSION_URL = (
    "https://valorant-api.com/v1/version"
)


# ===========================================================================
# Riot Authorization URL
# ===========================================================================

AUTHORIZE_URL = (
    "https://auth.riotgames.com/authorize"
    "?redirect_uri=http://localhost/redirect"
    "&client_id=riot-client"
    "&response_type=token%20id_token"
    "&nonce=1"
    "&scope=openid"
)


# ===========================================================================
# Exceptions
# ===========================================================================

class RiotAuthError(Exception):
    """
    Raised when something goes wrong during Riot authentication.
    """
    pass


# ===========================================================================
# Riot Session
# ===========================================================================

@dataclass
class RiotSession:
    """
    Everything needed to call Valorant APIs for one player.
    """

    access_token: str
    entitlements_token: str
    id_token: str

    # Riot account PUUID
    puuid: str

    # Valorant region
    region: str

    # Riot ID
    # Example:
    #   Syntax#401
    riot_id: str | None = None

    # Unix timestamp
    expires_at: float = 0.0

    # -----------------------------------------------------------------------
    # Session Expiration
    # -----------------------------------------------------------------------

    def is_expired(self) -> bool:
        """
        Consider the session expired 60 seconds before the actual
        expiration time.
        """

        return time.time() > self.expires_at - 60

    # -----------------------------------------------------------------------
    # Save Session
    # -----------------------------------------------------------------------

    def to_dict(self) -> dict:
        """
        Convert session to dictionary for storage.
        """

        return {
            "access_token": self.access_token,
            "entitlements_token": self.entitlements_token,
            "id_token": self.id_token,
            "puuid": self.puuid,
            "region": self.region,
            "riot_id": self.riot_id,
            "expires_at": self.expires_at,
        }

    # -----------------------------------------------------------------------
    # Load Session
    # -----------------------------------------------------------------------

    @classmethod
    def from_dict(
        cls,
        data: dict
    ) -> "RiotSession":

        # รองรับ session เก่าที่ไม่มี riot_id
        data = dict(data)

        data.setdefault(
            "riot_id",
            None
        )

        return cls(
            **data
        )


# ===========================================================================
# Extract Tokens
# ===========================================================================

def _extract_tokens_from_uri(
    uri: str
) -> tuple[str, str, int]:

    """
    Pull access_token / id_token / expires_in out of the pasted
    redirect URL.
    """

    access_token = re.search(
        r"access_token=([^&]+)",
        uri
    )

    id_token = re.search(
        r"id_token=([^&]+)",
        uri
    )

    expires_in = re.search(
        r"expires_in=([^&]+)",
        uri
    )

    if not access_token or not id_token:

        raise RiotAuthError(
            "That doesn't look like a valid redirect URL. "
            "Make sure you copied the *entire* address bar contents "
            "after Riot redirected you to the "
            "'can't reach this page' localhost screen."
        )

    return (
        access_token.group(1),
        id_token.group(1),
        int(
            expires_in.group(1)
        )
        if expires_in
        else 3600
    )


# ===========================================================================
# Build Riot Authorization URL
# ===========================================================================

def build_authorize_url() -> str:

    """
    Returns the Riot authorization URL.

    The user logs in directly on Riot's website.
    The bot never receives the user's Riot password.
    """

    return AUTHORIZE_URL


# ===========================================================================
# Login From Redirect URL
# ===========================================================================

async def login_from_redirect_url(
    pasted_url: str
) -> RiotSession:

    """
    Finish login using the localhost URL the user copied from
    their browser after completing Riot's login page.
    """

    # -----------------------------------------------------------------------
    # Extract tokens
    # -----------------------------------------------------------------------

    (
        access_token,
        id_token,
        expires_in
    ) = _extract_tokens_from_uri(
        pasted_url
    )

    headers = {
        "Authorization": f"Bearer {access_token}"
    }

    # -----------------------------------------------------------------------
    # Riot API Session
    # -----------------------------------------------------------------------

    async with aiohttp.ClientSession() as session:

        # ===================================================================
        # Entitlements
        # ===================================================================

        async with session.post(
            ENTITLEMENTS_URL,
            headers=headers,
            json={}
        ) as resp:

            if resp.status != 200:

                raise RiotAuthError(
                    "That link has expired — please /login again "
                    "and paste the URL quickly."
                )

            ent_data = await resp.json()

            entitlements_token = ent_data[
                "entitlements_token"
            ]

        # ===================================================================
        # User Info
        # ===================================================================

        async with session.get(
            USERINFO_URL,
            headers=headers
        ) as resp:

            if resp.status != 200:

                print(
                    f"[Riot] USERINFO HTTP {resp.status}"
                )

                raise RiotAuthError(
                    "Failed to retrieve Riot account information."
                )

            user_data = await resp.json()

        # -------------------------------------------------------------------
        # DEBUG
        # -------------------------------------------------------------------
        #
        # แสดงข้อมูลที่ Riot ส่งกลับมา
        #
        # ไม่แสดง token เพราะ token ไม่ได้อยู่ใน userinfo response
        #
        # -------------------------------------------------------------------

        print()
        print("=" * 80)
        print("[Riot] USERINFO RESPONSE")
        print("=" * 80)

        print(
            json.dumps(
                user_data,
                indent=4,
                ensure_ascii=False
            )
        )

        print("=" * 80)
        print()

        # ===================================================================
        # PUUID
        # ===================================================================

        puuid = user_data.get(
            "sub"
        )

        if not puuid:

            raise RiotAuthError(
                "Riot account PUUID was not found."
            )

        # ===================================================================
        # Riot ID
        # ===================================================================
        #
        # จาก response ของคุณ:
        #
        # "acct": {
        #     "type": 0,
        #     "state": "ENABLED",
        #     "adm": false,
        #     "game_name": "Syntax",
        #     "tag_line": "401"
        # }
        #
        # ดังนั้นต้องอ่าน:
        #
        # user_data["acct"]["game_name"]
        # user_data["acct"]["tag_line"]
        #
        # ===================================================================

        account_info = user_data.get(
            "acct",
            {}
        )

        game_name = account_info.get(
            "game_name"
        )

        tag_line = account_info.get(
            "tag_line"
        )

        riot_id = None

        if game_name and tag_line:

            riot_id = (
                f"{game_name}#{tag_line}"
            )

            print(
                f"[Riot] Riot ID: {riot_id}"
            )

        else:

            print(
                "[Riot] Warning: "
                "GameName/TagLine was not found in userinfo."
            )

        # ===================================================================
        # Region
        # ===================================================================

        async with session.put(
            GEO_URL,
            headers=headers,
            json={
                "id_token": id_token
            }
        ) as resp:

            if resp.status != 200:

                print(
                    f"[Riot] GEO HTTP {resp.status}"
                )

                raise RiotAuthError(
                    "Failed to determine your VALORANT region."
                )

            geo_data = await resp.json()

            region = geo_data[
                "affinities"
            ][
                "live"
            ]

        print(
            f"[Riot] Region: {region}"
        )

    # =========================================================================
    # Create Session
    # =========================================================================

    return RiotSession(
        access_token=access_token,
        entitlements_token=entitlements_token,
        id_token=id_token,
        puuid=puuid,
        region=region,
        riot_id=riot_id,
        expires_at=time.time() + expires_in,
    )


# ===========================================================================
# Get Riot Client Version
# ===========================================================================

async def get_client_version() -> str:

    async with aiohttp.ClientSession() as session:

        async with session.get(
            VERSION_URL
        ) as resp:

            if resp.status != 200:

                raise RiotAuthError(
                    "Failed to retrieve Riot client version."
                )

            data = await resp.json()

            return data[
                "data"
            ][
                "riotClientVersion"
            ]


# ===========================================================================
# Get Valorant Storefront
# ===========================================================================

async def get_storefront(
    rsession: RiotSession
) -> dict:

    """
    Fetch the raw daily-store JSON for this player.
    """

    # -----------------------------------------------------------------------
    # Check session
    # -----------------------------------------------------------------------

    if rsession.is_expired():

        raise RiotAuthError(
            "Session expired — please /login again."
        )

    # -----------------------------------------------------------------------
    # Get current Riot client version
    # -----------------------------------------------------------------------

    version = await get_client_version()

    # -----------------------------------------------------------------------
    # Headers
    # -----------------------------------------------------------------------

    headers = {
        "Authorization": (
            f"Bearer {rsession.access_token}"
        ),

        "X-Riot-Entitlements-JWT": (
            rsession.entitlements_token
        ),

        "X-Riot-ClientVersion": (
            version
        ),

        "X-Riot-ClientPlatform": (
            CLIENT_PLATFORM
        ),

        "Content-Type": (
            "application/json"
        ),
    }

    # -----------------------------------------------------------------------
    # Storefront URL
    # -----------------------------------------------------------------------

    url = (
        f"https://pd."
        f"{rsession.region}"
        f".a.pvp.net/store/v3/storefront/"
        f"{rsession.puuid}"
    )

    # -----------------------------------------------------------------------
    # Request
    # -----------------------------------------------------------------------

    async with aiohttp.ClientSession() as session:

        async with session.post(
            url,
            headers=headers,
            json={}
        ) as resp:

            if resp.status in (
                400,
                401
            ):

                raise RiotAuthError(
                    "Session expired — please /login again."
                )

            if resp.status == 403:

                raise RiotAuthError(
                    "Riot rejected the request. "
                    "Please try /login again."
                )

            resp.raise_for_status()

            return await resp.json()