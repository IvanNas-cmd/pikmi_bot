import json
import logging
import re
import time
from urllib.parse import quote
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)

import aiohttp
from app import database

logger = logging.getLogger(__name__)
game_router = Router()

# Public GitHub Pages URL where docs/index.html is hosted
GAME_BASE_URL = "https://ivannas-cmd.github.io/pikmi_bot/"

COLOR_MAP = {
    "красный": "red",
    "синий": "blue",
    "зелёный": "green",
    "жёлтый": "yellow",
    "чёрный": "black",
    "белый": "white",
    "коричневый": "brown",
    "фиолетовый": "purple",
    "оранжевый": "orange",
}


def get_color_slug(color_text: str) -> str:
    """Extracts a simple English color slug from database color string."""
    color_lower = color_text.lower()
    for ru, en in COLOR_MAP.items():
        if ru in color_lower:
            return en
    return "blue"


TOURNAMENT_CLOUD_URL = (
    "https://firestore.googleapis.com/v1/projects/coffee-machine-app-b91b8/databases/(default)/documents/tournament"
)


async def fetch_cloud_top_scores(limit: int = 10) -> list[dict]:
    """Fetches real-time cloud scores from the Firestore tournament collection, falling back to SQLite."""
    try:
        timeout = aiohttp.ClientTimeout(total=3.5)
        connector = aiohttp.TCPConnector(ssl=False)
        headers = {"User-Agent": "Mozilla/5.0 (PikmiBot Leaderboard)"}
        async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
            async with session.get(TOURNAMENT_CLOUD_URL, headers=headers) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    docs = data.get("documents", [])
                    if docs:
                        items = []
                        for doc in docs:
                            fields = doc.get("fields", {})
                            name = fields.get("name", {}).get("stringValue", "Гость")
                            score = int(fields.get("score", {}).get("integerValue", 0))
                            color = fields.get("color", {}).get("stringValue", "blue")
                            items.append({
                                "full_name": name,
                                "high_score": score,
                                "color": color,
                                "username": "",
                            })
                        items.sort(key=lambda x: x["high_score"], reverse=True)
                        return items[:limit]
    except Exception as e:
        logger.debug(f"Cloud top fetch failed, falling back to local db: {e}")
    return await database.get_top_scores(limit=limit)


async def build_game_keyboard(user_id: int, user: dict | None, bot=None) -> InlineKeyboardMarkup:
    color_slug = get_color_slug(user["color"]) if user else "blue"
    user_name = quote(user["full_name"]) if user else "Guest"

    bot_username = "tonkalandia_bot"
    if bot:
        try:
            bot_info = await bot.get_me()
            if bot_info and bot_info.username:
                bot_username = bot_info.username
        except Exception:
            pass

    user_best = await database.get_user_high_score(user_id) if user_id else 0
    top_scores = await fetch_cloud_top_scores(limit=10)
    compact_top = [
        {
            "n": p["full_name"],
            "s": p["high_score"],
            "c": get_color_slug(p.get("color", "")),
            "u": bool(user_id and p.get("user_id") == user_id),
        }
        for p in top_scores
    ]
    top_param = quote(json.dumps(compact_top, ensure_ascii=False))

    cache_buster = int(time.time())
    game_url = (
        f"{GAME_BASE_URL}?v={cache_buster}&color={color_slug}&name={user_name}&bot={bot_username}"
        f"&best={user_best}&uid={user_id}&top={top_param}"
    )

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🎮 Играть в Flappy Pikmi", web_app=WebAppInfo(url=game_url))],
            [InlineKeyboardButton(text="🏆 Топ игроков вечеринки", callback_data="game_top")],
        ]
    )


async def process_user_score(
    user_id: int,
    username: str | None,
    score: int,
    bot,
    target_message: Message,
) -> None:
    score = min(max(0, score), 5000)
    result = await database.save_game_score(user_id, score)
    user = await database.get_user(user_id, username)
    keyboard = await build_game_keyboard(user_id, user, bot)

    if result["is_new_best"]:
        text = (
            "🎉 **Новый личный рекорд в Flappy Pikmi!**\n\n"
            f"Ты набрал(а): **{score}** очков! 🏆\n"
            f"Текущее место в общем зачёте: **#{result['rank']}**"
        )
    else:
        text = (
            "🎮 **Раунд завершён!**\n\n"
            f"Счёт за раунд: **{score}**\n"
            f"Твой рекорд: **{result['new_best']}** (место: #{result['rank']})"
        )

    if not user:
        text += "\n\n_Ты ещё не выбрал(а) цвет для PAILETTE party. Нажми /start, чтобы пройти распределение._"

    await target_message.answer(text, reply_markup=keyboard, parse_mode="Markdown")


@game_router.message(Command("game", "play", "flappy"))
@game_router.message(F.text.casefold().in_(["игра", "играть", "флаппи", "flappy"]))
async def game_command_handler(message: Message) -> None:
    user = await database.get_user(message.from_user.id, message.from_user.username)
    high_score = await database.get_user_high_score(message.from_user.id)

    color_display = user["color"] if user else "Случайный 🎲"
    keyboard = await build_game_keyboard(message.from_user.id, user, message.bot)

    text = (
        "**Flappy Pikmi**\n\n"
        "Уворачивайся от колонн на PAILETTE party! Твоя птичка окрашена в твой цвет аутфита: "
        f"**{color_display}**.\n\n"
        f"Твой лучший рекорд: **{high_score}** очков.\n\n"
        "Нажми кнопку ниже, чтобы начать раунд:"
    )
    await message.answer(text, reply_markup=keyboard, parse_mode="Markdown")


@game_router.callback_query(F.data == "open_game")
async def open_game_callback(callback: CallbackQuery) -> None:
    await callback.answer()
    user = await database.get_user(callback.from_user.id, callback.from_user.username)
    high_score = await database.get_user_high_score(callback.from_user.id)
    color_display = user["color"] if user else "Случайный 🎲"
    keyboard = await build_game_keyboard(callback.from_user.id, user, callback.bot)

    text = (
        "**Flappy Pikmi**\n\n"
        "Уворачивайся от колонн на PAILETTE party! Твоя птичка окрашена в твой цвет аутфита: "
        f"**{color_display}**.\n\n"
        f"Твой лучший рекорд: **{high_score}** очков.\n\n"
        "Нажми кнопку ниже, чтобы начать раунд:"
    )
    if callback.message:
        await callback.message.answer(text, reply_markup=keyboard, parse_mode="Markdown")


@game_router.message(F.text.regexp(r"^/start(?:@\w+)?\s+score_(\d+)"))
async def start_score_handler(message: Message) -> None:
    """Handles deep link start parameter /start score_<N> sent when user taps save score in WebApp."""
    match = re.search(r"score_(\d+)", message.text or "")
    if not match:
        return
    score = int(match.group(1))
    await process_user_score(message.from_user.id, message.from_user.username, score, message.bot, message)


@game_router.message(F.web_app_data)
async def web_app_data_handler(message: Message) -> None:
    """Handles game scores sent natively from Telegram WebApp (e.g. keyboard buttons)."""
    raw_data = message.web_app_data.data
    try:
        data = json.loads(raw_data)
        score = int(data.get("score", 0))
    except Exception as e:
        logger.warning(f"Не удалось распарсить данные WebApp: {e}")
        return

    await process_user_score(message.from_user.id, message.from_user.username, score, message.bot, message)


@game_router.message(Command("top", "leaderboard", "records"))
@game_router.message(F.text.casefold().in_(["топ", "лидеры", "рекорды", "рекорд"]))
async def top_command_handler(message: Message) -> None:
    text = await format_leaderboard_text()
    user = await database.get_user(message.from_user.id, message.from_user.username)
    keyboard = await build_game_keyboard(message.from_user.id, user, message.bot)
    await message.answer(text, reply_markup=keyboard, parse_mode="Markdown")


@game_router.callback_query(F.data == "game_top")
async def game_top_callback(callback: CallbackQuery) -> None:
    await callback.answer()
    text = await format_leaderboard_text()
    user = await database.get_user(callback.from_user.id, callback.from_user.username)
    keyboard = await build_game_keyboard(callback.from_user.id, user, callback.bot)
    if callback.message:
        await callback.message.answer(text, reply_markup=keyboard, parse_mode="Markdown")


async def format_leaderboard_text() -> str:
    top = await fetch_cloud_top_scores(limit=10)
    if not top:
        return (
            "**Таблица рекордов PAILETTE party**\n\n"
            "Пока никто не сыграл! Запусти игру и стань первым в списке."
        )

    medals = ["🥇", "🥈", "🥉"]
    lines = ["**Топ игроков PAILETTE party:**\n"]

    for idx, player in enumerate(top, 1):
        medal = medals[idx - 1] if idx <= 3 else f"{idx}."
        name = player["full_name"]
        raw_uname = player.get("username", "")
        uname_display = f" (@{raw_uname.lstrip('@')})" if raw_uname else ""
        score = player["high_score"]
        # Extract color emoji if present (supports both English slugs and Russian strings)
        color_raw = str(player.get("color", "")).lower()
        color_emoji = ""
        SLUG_TO_EMOJI = {
            "black": "⚫️",
            "white": "⚪️",
            "blue": "🔵",
            "red": "🔴",
            "green": "🟢",
            "yellow": "🟡",
            "orange": "🟠",
            "brown": "🟤",
            "purple": "🟣",
        }
        for slug, emo in SLUG_TO_EMOJI.items():
            if slug in color_raw:
                color_emoji = f" {emo}"
                break
        if not color_emoji:
            for symbol in ["🔴", "🔵", "🟢", "🟡", "⚫️", "⚪️", "🟤", "🟠", "🟣"]:
                if symbol in color_raw:
                    color_emoji = f" {symbol}"
                    break

        lines.append(f"{medal} **{name}**{uname_display} — **{score}**{color_emoji}")

    return "\n".join(lines)
