"""
bot.py
------
Discord bot that lets each user check their own Valorant daily shop.

Commands:
  /login   - log in via Riot's official login flow
  /store   - show your current daily store
  /logout  - forget your saved session

Run:
  pip install -r requirements.txt
  pip install Pillow aiohttp
  python bot.py
"""

import io
import os

import aiohttp
from PIL import Image, ImageDraw, ImageFont, ImageFilter

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

import assets
import riot_client
import storage
from riot_client import RiotAuthError, RiotSession


# ===========================================================================
# Environment
# ===========================================================================

load_dotenv()

DISCORD_TOKEN = os.environ["DISCORD_TOKEN"]
ENCRYPTION_KEY = os.environ["ENCRYPTION_KEY"]

# ห้องที่อนุญาตให้ใช้คำสั่ง Bot
BOT_CHANNEL_ID = int(os.environ["DISCORD_CHANNEL_ID"])


intents = discord.Intents.default()

bot = commands.Bot(
    command_prefix="!",
    intents=intents
)


# ===========================================================================
# Bot Channel Check
# ===========================================================================

async def _check_bot_channel(
    interaction: discord.Interaction
) -> bool:

    if interaction.channel_id != BOT_CHANNEL_ID:

        await interaction.response.send_message(
            "❌ Please use bot commands in the designated bot channel.",
            ephemeral=True
        )

        return False

    return True


# ===========================================================================
# Riot Session
# ===========================================================================

async def _get_valid_session(
    discord_id: int
) -> RiotSession:

    data = storage.load_session(
        discord_id
    )

    if not data:

        raise RiotAuthError(
            "You're not logged in. Run `/login` first."
        )

    session = RiotSession.from_dict(
        data
    )

    if session.is_expired():

        raise RiotAuthError(
            "Your session expired. Run `/login` again to refresh it."
        )

    return session


# ===========================================================================
# Login Flow
# ===========================================================================

class PasteUrlModal(
    discord.ui.Modal,
    title="🔐 Riot Login"
):

    redirect_url = discord.ui.TextInput(
        label="Paste the redirect URL",
        style=discord.TextStyle.paragraph,
        placeholder="http://localhost/redirect#access_token=...",
        required=True,
        min_length=20
    )

    async def on_submit(
        self,
        interaction: discord.Interaction
    ):

        # ---------------------------------------------------------------
        # Modal interaction -> ตอบครั้งเดียว
        # ---------------------------------------------------------------

        await interaction.response.defer(
            ephemeral=True,
            thinking=True
        )

        try:

            session = await riot_client.login_from_redirect_url(
                str(self.redirect_url)
            )

        except RiotAuthError as e:

            embed = discord.Embed(
                title="❌ Login Failed",
                description=str(e),
                color=discord.Color.from_rgb(
                    255,
                    70,
                    85
                )
            )

            embed.set_footer(
                text="Please try /login again"
            )

            await interaction.followup.send(
                embed=embed,
                ephemeral=True
            )

            return

        except Exception as e:

            print(
                f"[Login Error] {e}"
            )

            embed = discord.Embed(
                title="❌ Login Failed",
                description=(
                    "An unexpected error occurred while logging in.\n\n"
                    "Please try `/login` again."
                ),
                color=discord.Color.from_rgb(
                    255,
                    70,
                    85
                )
            )

            embed.set_footer(
                text="VALORANT Daily Store"
            )

            await interaction.followup.send(
                embed=embed,
                ephemeral=True
            )

            return

        # ---------------------------------------------------------------
        # Save Riot session
        # ---------------------------------------------------------------

        storage.save_session(
            interaction.user.id,
            session.to_dict()
        )

        # ---------------------------------------------------------------
        # Login Success Embed
        # ---------------------------------------------------------------

        embed = discord.Embed(
            title="✅ Riot Account Connected",
            description=(
                "Your Riot account has been successfully connected!\n\n"
                "Your account is now ready to use with "
                "**VALORANT Daily Store**."
            ),
            color=discord.Color.from_rgb(
                70,
                220,
                140
            )
        )

        embed.add_field(
            name="🎮 Riot ID",
            value=(
                f"**{session.riot_id or 'Unknown'}**"
            ),
            inline=False
        )

        embed.add_field(
            name="🛒 Daily Store",
            value=(
                "Press **Store** below to view your current "
                "VALORANT Daily Store."
            ),
            inline=False
        )

        embed.add_field(
            name="🔓 Account",
            value=(
                "Press **Logout** if you want to disconnect "
                "your Riot account."
            ),
            inline=False
        )

        embed.set_footer(
            text="Your Riot session is securely stored"
        )

        await interaction.followup.send(
            embed=embed,
            view=AccountView(),
            ephemeral=True
        )


# ===========================================================================
# Login View
# ===========================================================================

class LoginView(
    discord.ui.View
):

    def __init__(self):

        super().__init__(
            timeout=300
        )

        # -------------------------------------------------------------------
        # Button 1 - Riot Login
        # -------------------------------------------------------------------

        login_button = discord.ui.Button(
            label="1. Log in on Riot's site",
            style=discord.ButtonStyle.link,
            url=riot_client.build_authorize_url(),
            emoji="🔐",
            row=0
        )

        self.add_item(
            login_button
        )

        # -------------------------------------------------------------------
        # Button 2 - Paste URL
        # -------------------------------------------------------------------

        paste_button = discord.ui.Button(
            label="2. Paste the URL",
            style=discord.ButtonStyle.primary,
            emoji="📋",
            row=0
        )

        async def paste_callback(
            interaction: discord.Interaction
        ):

            await interaction.response.send_modal(
                PasteUrlModal()
            )

        paste_button.callback = paste_callback

        self.add_item(
            paste_button
        )


# ===========================================================================
# Account View
# ===========================================================================

class AccountView(
    discord.ui.View
):

    def __init__(self):

        super().__init__(
            timeout=300
        )

    # -----------------------------------------------------------------------
    # Store Button
    # -----------------------------------------------------------------------

    @discord.ui.button(
        label="Store",
        emoji="🛒",
        style=discord.ButtonStyle.primary,
        row=0
    )
    async def store_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):

        await send_store(
            interaction
        )

    # -----------------------------------------------------------------------
    # Logout Button
    # -----------------------------------------------------------------------

    @discord.ui.button(
        label="Logout",
        emoji="🔓",
        style=discord.ButtonStyle.secondary,
        row=0
    )
    async def logout_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):

        storage.delete_session(
            interaction.user.id
        )

        embed = discord.Embed(
            title="🔓 Logged Out",
            description=(
                "Your Riot account has been disconnected.\n\n"
                "Your saved Riot session has been removed."
            ),
            color=discord.Color.from_rgb(
                155,
                159,
                172
            )
        )

        embed.set_footer(
            text="VALORANT Daily Store"
        )

        await interaction.response.edit_message(
            embed=embed,
            view=None
        )


# ===========================================================================
# /login
# ===========================================================================

@bot.tree.command(
    name="login",
    description="Log in with your Riot account via Riot's own login page"
)
async def login_cmd(
    interaction: discord.Interaction
):

    if not await _check_bot_channel(
        interaction
    ):
        return

    # -----------------------------------------------------------------------
    # Login Embed
    # -----------------------------------------------------------------------

    embed = discord.Embed(
        title="🔴 RIOT ACCOUNT",
        description=(
            "### Connect your Riot account\n"
            "Sign in securely through Riot Games to access "
            "your **VALORANT Daily Store**.\n\n"
            "🔒 **Your Riot password is never shared with this bot.**"
        ),
        color=discord.Color.from_rgb(
            255,
            70,
            85
        )
    )

    embed.add_field(
        name="How it works",
        value=(
            "**1.** Open Riot's official login page\n"
            "**2.** Log in normally\n"
            "**3.** Copy the full redirect URL\n"
            "**4.** Paste it using the button below"
        ),
        inline=False
    )

    embed.add_field(
        name="🔐 Secure Login",
        value=(
            "Authentication is handled through Riot's official "
            "authorization page.\n\n"
            "Your Riot password is never entered into Discord."
        ),
        inline=False
    )

    embed.set_footer(
        text="VALORANT Daily Store • Riot Account"
    )

    # -----------------------------------------------------------------------
    # ตอบ Interaction ครั้งเดียว
    # -----------------------------------------------------------------------

    await interaction.response.send_message(
        embed=embed,
        view=LoginView(),
        ephemeral=True
    )


# ===========================================================================
# /logout
# ===========================================================================

@bot.tree.command(
    name="logout",
    description="Forget your saved Riot session"
)
async def logout_cmd(
    interaction: discord.Interaction
):

    if not await _check_bot_channel(
        interaction
    ):
        return

    storage.delete_session(
        interaction.user.id
    )

    embed = discord.Embed(
        title="🔓 Logged Out",
        description=(
            "Your saved Riot session has been removed.\n\n"
            "You can use `/login` again whenever you want to reconnect."
        ),
        color=discord.Color.from_rgb(
            155,
            159,
            172
        )
    )

    embed.set_footer(
        text="VALORANT Daily Store"
    )

    await interaction.response.send_message(
        embed=embed,
        ephemeral=True
    )


# ===========================================================================
# Shop Configuration
# ===========================================================================

VP_EMOJI = "💠"

SHOP_WIDTH = 1200
SHOP_HEIGHT = 900

BACKGROUND_COLOR = (
    10,
    11,
    16
)

HEADER_COLOR = (
    17,
    19,
    27
)

CARD_COLOR = (
    22,
    24,
    33
)

CARD_INNER = (
    27,
    29,
    39
)

TEXT_COLOR = (
    245,
    245,
    248
)

SECONDARY_TEXT = (
    155,
    159,
    172
)

MUTED_TEXT = (
    105,
    109,
    122
)

ACCENT_COLOR = (
    255,
    70,
    85
)

CARD_GAP = 20

CARD_WIDTH = 570
CARD_HEIGHT = 320

IMAGE_WIDTH = 520
IMAGE_HEIGHT = 210


# ===========================================================================
# Fonts
# ===========================================================================

def _load_font(
    size: int,
    bold: bool = False
):

    if bold:

        possible_fonts = [
            "C:/Windows/Fonts/arialbd.ttf",
            "C:/Windows/Fonts/segoeuib.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]

    else:

        possible_fonts = [
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]

    for path in possible_fonts:

        if os.path.exists(path):

            try:

                return ImageFont.truetype(
                    path,
                    size
                )

            except Exception:
                pass

    return ImageFont.load_default()


FONT_TITLE = _load_font(
    34,
    True
)

FONT_USERNAME = _load_font(
    22,
    True
)

FONT_TIMER = _load_font(
    22,
    False
)

FONT_SKIN_NAME = _load_font(
    24,
    True
)

FONT_TIER = _load_font(
    16,
    False
)

FONT_PRICE = _load_font(
    21,
    True
)

FONT_FOOTER = _load_font(
    15,
    False
)


# ===========================================================================
# Image Utilities
# ===========================================================================

async def _download_image(
    url: str | None
) -> Image.Image | None:

    if not url:
        return None

    try:

        timeout = aiohttp.ClientTimeout(
            total=10
        )

        async with aiohttp.ClientSession(
            timeout=timeout
        ) as session:

            async with session.get(
                url
            ) as response:

                if response.status != 200:
                    return None

                data = await response.read()

        image = Image.open(
            io.BytesIO(data)
        ).convert(
            "RGBA"
        )

        return image

    except Exception as e:

        print(
            f"[Image] Failed to download {url}: {e}"
        )

        return None


async def _download_avatar(
    url: str | None
) -> Image.Image | None:

    image = await _download_image(
        url
    )

    if image is None:
        return None

    size = min(
        image.width,
        image.height
    )

    left = (
        image.width - size
    ) // 2

    top = (
        image.height - size
    ) // 2

    image = image.crop(
        (
            left,
            top,
            left + size,
            top + size
        )
    )

    image = image.resize(
        (
            56,
            56
        ),
        Image.Resampling.LANCZOS
    )

    mask = Image.new(
        "L",
        (
            56,
            56
        ),
        0
    )

    mask_draw = ImageDraw.Draw(
        mask
    )

    mask_draw.ellipse(
        (
            0,
            0,
            55,
            55
        ),
        fill=255
    )

    result = Image.new(
        "RGBA",
        (
            56,
            56
        ),
        (
            0,
            0,
            0,
            0
        )
    )

    result.paste(
        image,
        (
            0,
            0
        ),
        mask
    )

    return result


def _fit_image(
    image: Image.Image,
    width: int,
    height: int
) -> Image.Image:

    image = image.copy()

    image.thumbnail(
        (
            width,
            height
        ),
        Image.Resampling.LANCZOS
    )

    canvas = Image.new(
        "RGBA",
        (
            width,
            height
        ),
        (
            0,
            0,
            0,
            0
        )
    )

    x = (
        width - image.width
    ) // 2

    y = (
        height - image.height
    ) // 2

    canvas.alpha_composite(
        image,
        (
            x,
            y
        )
    )

    return canvas


def _rounded_rectangle(
    draw,
    xy,
    radius,
    fill,
    outline=None,
    width=1
):

    draw.rounded_rectangle(
        xy,
        radius=radius,
        fill=fill,
        outline=outline,
        width=width
    )


def _text_center(
    draw,
    xy,
    text,
    font,
    fill
):

    bbox = draw.textbbox(
        (
            0,
            0
        ),
        text,
        font=font
    )

    width = (
        bbox[2] - bbox[0]
    )

    height = (
        bbox[3] - bbox[1]
    )

    x = (
        xy[0] - width / 2
    )

    y = (
        xy[1] - height / 2
    )

    draw.text(
        (
            x,
            y
        ),
        text,
        font=font,
        fill=fill
    )


def _truncate_text(
    draw,
    text,
    font,
    max_width
):

    if draw.textbbox(
        (
            0,
            0
        ),
        text,
        font=font
    )[2] <= max_width:

        return text

    while len(text) > 3:

        text = text[:-1]

        test = text + "..."

        bbox = draw.textbbox(
            (
                0,
                0
            ),
            test,
            font=font
        )

        if bbox[2] <= max_width:
            return test

    return "..."


def _draw_soft_shadow(
    canvas: Image.Image,
    box,
    radius=18,
    alpha=90
):

    x1, y1, x2, y2 = box

    shadow = Image.new(
        "RGBA",
        canvas.size,
        (
            0,
            0,
            0,
            0
        )
    )

    shadow_draw = ImageDraw.Draw(
        shadow
    )

    shadow_draw.rounded_rectangle(
        (
            x1 + 4,
            y1 + 7,
            x2 + 4,
            y2 + 7
        ),
        radius=radius,
        fill=(
            0,
            0,
            0,
            alpha
        )
    )

    shadow = shadow.filter(
        ImageFilter.GaussianBlur(
            12
        )
    )

    canvas.alpha_composite(
        shadow
    )


# ===========================================================================
# Shop Data
# ===========================================================================

def _extract_offers(
    store_data: dict
) -> list[dict]:

    panel = store_data.get(
        "SkinsPanelLayout",
        {}
    )

    offers = []

    rich_offers = panel.get(
        "SingleItemStoreOffers"
    )

    if rich_offers:

        for offer in rich_offers:

            rewards = offer.get(
                "Rewards",
                []
            )

            if not rewards:
                continue

            skin_id = rewards[0].get(
                "ItemID"
            )

            if not skin_id:
                continue

            price = offer.get(
                "Cost",
                {}
            ).get(
                assets.VP_CURRENCY_ID,
                0
            )

            offers.append(
                {
                    "skin_id": skin_id,
                    "price": price
                }
            )

    else:

        for skin_id in panel.get(
            "SingleItemOffers",
            []
        ):

            offers.append(
                {
                    "skin_id": skin_id,
                    "price": None
                }
            )

    return offers[:4]


# ===========================================================================
# Draw Skin Card
# ===========================================================================

async def _create_skin_card(
    offer: dict,
    width: int = CARD_WIDTH,
    height: int = CARD_HEIGHT
) -> Image.Image:

    skin = assets.get_skin(
        offer["skin_id"]
    )

    card = Image.new(
        "RGBA",
        (
            width,
            height
        ),
        (
            0,
            0,
            0,
            0
        )
    )

    draw = ImageDraw.Draw(
        card
    )

    # -----------------------------------------------------------------------
    # Card Shadow
    # -----------------------------------------------------------------------

    _draw_soft_shadow(
        card,
        (
            2,
            2,
            width - 2,
            height - 2
        ),
        radius=18,
        alpha=100
    )

    # -----------------------------------------------------------------------
    # Main Card
    # -----------------------------------------------------------------------

    _rounded_rectangle(
        draw,
        (
            0,
            0,
            width - 1,
            height - 1
        ),
        18,
        fill=CARD_COLOR + (
            255,
        ),
        outline=None
    )

    # -----------------------------------------------------------------------
    # Skin Image Area
    # -----------------------------------------------------------------------

    image = await _download_image(
        skin.get("icon")
    )

    image_area_x = 20
    image_area_y = 18

    image_area_w = width - 40
    image_area_h = IMAGE_HEIGHT

    _rounded_rectangle(
        draw,
        (
            image_area_x,
            image_area_y,
            image_area_x + image_area_w,
            image_area_y + image_area_h
        ),
        14,
        fill=CARD_INNER + (
            255,
        )
    )

    if image:

        fitted = _fit_image(
            image,
            IMAGE_WIDTH,
            IMAGE_HEIGHT - 8
        )

        # เอียงปืนไปทางขวาเล็กน้อย
        fitted = fitted.rotate(
            -8,
            resample=Image.Resampling.BICUBIC,
            expand=False
        )

        # -------------------------------------------------------------------
        # Soft shadow behind weapon
        # -------------------------------------------------------------------

        image_shadow = Image.new(
            "RGBA",
            (
                IMAGE_WIDTH + 30,
                IMAGE_HEIGHT + 30
            ),
            (
                0,
                0,
                0,
                0
            )
        )

        shadow_draw = ImageDraw.Draw(
            image_shadow
        )

        shadow_draw.ellipse(
            (
                10,
                12,
                IMAGE_WIDTH + 20,
                IMAGE_HEIGHT + 20
            ),
            fill=(
                0,
                0,
                0,
                85
            )
        )

        image_shadow = image_shadow.filter(
            ImageFilter.GaussianBlur(
                14
            )
        )

        card.alpha_composite(
            image_shadow,
            (
                image_area_x - 15,
                image_area_y - 5
            )
        )

        card.alpha_composite(
            fitted,
            (
                image_area_x + (
                    image_area_w - fitted.width
                ) // 2,
                image_area_y + (
                    image_area_h - fitted.height
                ) // 2
            )
        )

    # -----------------------------------------------------------------------
    # Bottom Information Row
    # -----------------------------------------------------------------------

    info_y = (
        image_area_y
        + image_area_h
        + 18
    )

    # -----------------------------------------------------------------------
    # Tier Logo
    # -----------------------------------------------------------------------

    tier_icon = await _download_image(
        skin.get("tier_icon")
    )

    logo_size = 24

    if tier_icon:

        tier_icon = _fit_image(
            tier_icon,
            logo_size,
            logo_size
        )

        logo_y = info_y + 2

        card.alpha_composite(
            tier_icon,
            (
                24,
                logo_y
            )
        )

        name_x = 55

    else:

        name_x = 24

    # -----------------------------------------------------------------------
    # Skin Name
    # -----------------------------------------------------------------------

    skin_name = skin.get(
        "name",
        "Unknown Skin"
    )

    price = offer.get(
        "price"
    )

    if price is not None:

        price_text = f"{price:,} VP"

    else:

        price_text = "— VP"

    price_bbox = draw.textbbox(
        (
            0,
            0
        ),
        price_text,
        font=FONT_PRICE
    )

    price_width = (
        price_bbox[2]
        - price_bbox[0]
    )

    max_name_width = (
        width
        - name_x
        - price_width
        - 65
    )

    skin_name = _truncate_text(
        draw,
        skin_name,
        FONT_SKIN_NAME,
        max_name_width
    )

    draw.text(
        (
            name_x,
            info_y
        ),
        skin_name,
        font=FONT_SKIN_NAME,
        fill=TEXT_COLOR
    )

    # -----------------------------------------------------------------------
    # Price
    # -----------------------------------------------------------------------

    price_x = (
        width
        - 25
        - price_width
    )

    draw.text(
        (
            price_x,
            info_y + 2
        ),
        price_text,
        font=FONT_PRICE,
        fill=TEXT_COLOR
    )

    # -----------------------------------------------------------------------
    # VP Diamond
    # -----------------------------------------------------------------------

    diamond_x = (
        price_x - 22
    )

    diamond_y = (
        info_y + 14
    )

    diamond = [
        (
            diamond_x + 6,
            diamond_y - 6
        ),
        (
            diamond_x + 12,
            diamond_y
        ),
        (
            diamond_x + 6,
            diamond_y + 6
        ),
        (
            diamond_x,
            diamond_y
        )
    ]

    draw.polygon(
        diamond,
        fill=(
            115,
            203,
            255,
            255
        )
    )

    return card


# ===========================================================================
# Create Daily Store Image
# ===========================================================================

async def _build_shop_image(
    store_data: dict,
    username: str,
    avatar_url: str | None = None
) -> io.BytesIO:

    panel = store_data.get(
        "SkinsPanelLayout",
        {}
    )

    remaining = panel.get(
        "SingleItemOffersRemainingDurationInSeconds",
        0
    )

    hours, rem = divmod(
        int(remaining),
        3600
    )

    minutes = rem // 60

    offers = _extract_offers(
        store_data
    )

    # -----------------------------------------------------------------------
    # Canvas
    # -----------------------------------------------------------------------

    canvas = Image.new(
        "RGBA",
        (
            SHOP_WIDTH,
            SHOP_HEIGHT
        ),
        BACKGROUND_COLOR + (
            255,
        )
    )

    draw = ImageDraw.Draw(
        canvas
    )

    # -----------------------------------------------------------------------
    # Header
    # -----------------------------------------------------------------------

    header_x = 30
    header_y = 25
    header_w = SHOP_WIDTH - 60
    header_h = 125

    _draw_soft_shadow(
        canvas,
        (
            header_x,
            header_y,
            header_x + header_w,
            header_y + header_h
        ),
        radius=22,
        alpha=90
    )

    _rounded_rectangle(
        draw,
        (
            header_x,
            header_y,
            header_x + header_w,
            header_y + header_h
        ),
        22,
        fill=HEADER_COLOR + (
            255,
        )
    )

    # Red accent line

    draw.rounded_rectangle(
        (
            header_x,
            header_y,
            header_x + 7,
            header_y + header_h
        ),
        radius=4,
        fill=ACCENT_COLOR + (
            255,
        )
    )

    # -----------------------------------------------------------------------
    # Avatar
    # -----------------------------------------------------------------------

    avatar = await _download_avatar(
        avatar_url
    )

    if avatar:

        avatar_x = 55
        avatar_y = 59

        draw.ellipse(
            (
                avatar_x - 3,
                avatar_y - 3,
                avatar_x + 59,
                avatar_y + 59
            ),
            fill=(
                45,
                48,
                60,
                255
            )
        )

        canvas.alpha_composite(
            avatar,
            (
                avatar_x,
                avatar_y
            )
        )

        title_x = 135

    else:

        title_x = 55

    # -----------------------------------------------------------------------
    # Header Text
    # -----------------------------------------------------------------------

    draw.text(
        (
            title_x,
            47
        ),
        "DAILY STORE",
        font=FONT_TITLE,
        fill=TEXT_COLOR
    )

    draw.text(
        (
            title_x,
            92
        ),
        username,
        font=FONT_USERNAME,
        fill=SECONDARY_TEXT
    )

    # -----------------------------------------------------------------------
    # Refresh Timer
    # -----------------------------------------------------------------------

    timer_text = (
        f"Refreshes in {hours}h {minutes:02d}m"
    )

    timer_bbox = draw.textbbox(
        (
            0,
            0
        ),
        timer_text,
        font=FONT_TIMER
    )

    timer_width = (
        timer_bbox[2]
        - timer_bbox[0]
    )

    timer_x = (
        SHOP_WIDTH
        - 55
        - timer_width
    )

    draw.text(
        (
            timer_x,
            72
        ),
        timer_text,
        font=FONT_TIMER,
        fill=SECONDARY_TEXT
    )

    # Small refresh indicator

    draw.ellipse(
        (
            timer_x - 22,
            79,
            timer_x - 14,
            87
        ),
        fill=ACCENT_COLOR + (
            255,
        )
    )

    # -----------------------------------------------------------------------
    # Cards
    # -----------------------------------------------------------------------

    card_positions = [
        (
            30,
            170
        ),
        (
            610,
            170
        ),
        (
            30,
            530
        ),
        (
            610,
            530
        ),
    ]

    cards = []

    for offer in offers:

        card = await _create_skin_card(
            offer
        )

        cards.append(
            card
        )

    # -----------------------------------------------------------------------
    # Draw Cards
    # -----------------------------------------------------------------------

    for index, card in enumerate(
        cards
    ):

        if index >= len(
            card_positions
        ):
            break

        x, y = card_positions[
            index
        ]

        canvas.alpha_composite(
            card,
            (
                x,
                y
            )
        )

    # -----------------------------------------------------------------------
    # Empty Cards
    # -----------------------------------------------------------------------

    for index in range(
        len(cards),
        4
    ):

        x, y = card_positions[
            index
        ]

        empty_card = Image.new(
            "RGBA",
            (
                CARD_WIDTH,
                CARD_HEIGHT
            ),
            (
                0,
                0,
                0,
                0
            )
        )

        empty_draw = ImageDraw.Draw(
            empty_card
        )

        _rounded_rectangle(
            empty_draw,
            (
                0,
                0,
                CARD_WIDTH - 1,
                CARD_HEIGHT - 1
            ),
            18,
            fill=CARD_COLOR + (
                255,
            ),
            outline=(
                45,
                48,
                60,
                255
            ),
            width=1
        )

        # Empty image area

        _rounded_rectangle(
            empty_draw,
            (
                25,
                20,
                CARD_WIDTH - 25,
                245
            ),
            14,
            fill=CARD_INNER + (
                255,
            )
        )

        # Center icon

        center_x = (
            CARD_WIDTH // 2
        )

        center_y = 130

        empty_draw.ellipse(
            (
                center_x - 22,
                center_y - 22,
                center_x + 22,
                center_y + 22
            ),
            outline=(
                70,
                74,
                88,
                255
            ),
            width=2
        )

        empty_draw.line(
            (
                center_x - 10,
                center_y,
                center_x + 10,
                center_y
            ),
            fill=(
                90,
                94,
                108,
                255
            ),
            width=2
        )

        empty_draw.line(
            (
                center_x,
                center_y - 10,
                center_x,
                center_y + 10
            ),
            fill=(
                90,
                94,
                108,
                255
            ),
            width=2
        )

        _text_center(
            empty_draw,
            (
                CARD_WIDTH // 2,
                280
            ),
            "NO OFFER",
            FONT_TIER,
            MUTED_TEXT
        )

        canvas.alpha_composite(
            empty_card,
            (
                x,
                y
            )
        )

    # -----------------------------------------------------------------------
    # Encode PNG
    # -----------------------------------------------------------------------

    output = io.BytesIO()

    canvas.convert(
        "RGB"
    ).save(
        output,
        format="PNG",
        optimize=True
    )

    output.seek(0)

    return output


# ===========================================================================
# Send Store
# ===========================================================================
#
# ฟังก์ชันนี้ใช้ทั้ง:
#
#   /store
#
# และ
#
#   ปุ่ม Store
#
# โดย:
#
# - ขั้นตอนโหลดข้อมูล -> เห็นเฉพาะผู้ใช้
# - รูปร้านค้า -> ส่งเข้า channel แบบ PUBLIC
#
# ===========================================================================

async def send_store(
    interaction: discord.Interaction
):

    # -----------------------------------------------------------------------
    # เช็ค channel
    # -----------------------------------------------------------------------

    if interaction.channel_id != BOT_CHANNEL_ID:

        # กรณีปุ่มถูกกดจากข้อความที่อยู่ใน channel อื่น
        # interaction ยังไม่ได้ถูกตอบ

        await interaction.response.send_message(
            "❌ Please use the Store button in the designated bot channel.",
            ephemeral=True
        )

        return

    # -----------------------------------------------------------------------
    # ตอบ interaction ก่อน
    # -----------------------------------------------------------------------

    await interaction.response.defer(
        ephemeral=True,
        thinking=True
    )

    # -----------------------------------------------------------------------
    # Get Riot session
    # -----------------------------------------------------------------------

    try:

        session = await _get_valid_session(
            interaction.user.id
        )

        store_data = await riot_client.get_storefront(
            session
        )

    except RiotAuthError as e:

        await interaction.followup.send(
            str(e),
            ephemeral=True
        )

        return

    except Exception as e:

        print(
            f"[Store API Error] {e}"
        )

        await interaction.followup.send(
            "❌ Failed to retrieve your VALORANT store.",
            ephemeral=True
        )

        return

    # -----------------------------------------------------------------------
    # Generate Image
    # -----------------------------------------------------------------------

    try:

        image = await _build_shop_image(
            store_data,
            session.riot_id or "Unknown#0000",
            avatar_url=interaction.user.display_avatar.url
        )

        file = discord.File(
            image,
            filename="daily_store.png"
        )

    except Exception as e:

        print(
            f"[Store Image Error] {e}"
        )

        await interaction.followup.send(
            "❌ Failed to generate the shop image.",
            ephemeral=True
        )

        return

    # -----------------------------------------------------------------------
    # PUBLIC SHOP MESSAGE
    # -----------------------------------------------------------------------
    #
    # สำคัญ:
    #
    # interaction.channel.send()
    #
    # จะส่งเป็นข้อความปกติ ทุกคนใน channel เห็น
    #
    # ไม่ใช้:
    #
    # interaction.followup.send(..., ephemeral=True)
    #
    # เพราะจะทำให้รูปเห็นเฉพาะคนกด
    #
    # -----------------------------------------------------------------------

    try:

        await interaction.channel.send(
            content=(
                f"🛒 **{session.riot_id or 'Unknown#0000'}'s Daily Store**"
            ),
            file=file
        )

    except Exception as e:

        print(
            f"[Store Send Error] {e}"
        )

        await interaction.edit_original_response(
            content="❌ Failed to post the Daily Store in this channel."
        )

        return

    # -----------------------------------------------------------------------
    # ลบสถานะ Loading
    # -----------------------------------------------------------------------

    await interaction.edit_original_response(
        content="✅ Your Daily Store has been posted."
    )


# ===========================================================================
# /store
# ===========================================================================

@bot.tree.command(
    name="store",
    description="Show your Valorant daily store"
)
async def store_cmd(
    interaction: discord.Interaction
):

    await send_store(
        interaction
    )


# ===========================================================================
# Startup
# ===========================================================================

@bot.event
async def on_ready():

    storage.init(
        ENCRYPTION_KEY
    )

    await assets.load_assets()

    # Sync slash commands
    await bot.tree.sync()

    print(
        f"Logged in as {bot.user}"
    )

    print(
        f"Bot channel: {BOT_CHANNEL_ID}"
    )


# ===========================================================================
# Run
# ===========================================================================

if __name__ == "__main__":

    bot.run(
        DISCORD_TOKEN
    )