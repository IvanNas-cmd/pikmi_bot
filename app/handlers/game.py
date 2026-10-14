import json
import logging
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
    "фиолетовый": "purple",
    "оранжевый": "orange",
}


def get_color_slug(color_text: str) -> str:
    """Extracts a simple English color slug from database color string."""
    color_lower = color_text.lower()
    for ru, en in COLOR_MAP.items():
        if ru in color_lower:
            return en
    return "purple"


async def build_game_keyboard(user_id: int, user: dict | None) -> InlineKeyboardMarkup:
    color_slug = get_color_slug(user["color"]) if user else "purple"
    user_name = quote(user["full_name"]) if user else "Guest"
    game_url = f"{GAME_BASE_URL}?color={color_slug}&name={user_name}"

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🎮 Играть в Flappy Pikmi", web_app=WebAppInfo(url=game_url))],
            [InlineKeyboardButton(text="🏆 Топ игроков вечеринки", callback_data="game_top")],
        ]
    )


@game_router.message(Command("game", "play", "flappy"))
@game_router.message(F.text.casefold().in_(["игра", "играть", "флаппи", "flappy"]))
async def game_command_handler(message: Message) -> None:
    user = await database.get_user(message.from_user.id, message.from_user.username)
    high_score = await database.get_user_high_score(message.from_user.id)

    color_display = user["color"] if user else "Случайный 🟣"
    keyboard = await build_game_keyboard(message.from_user.id, user)

    text = (
        "🎮 **Flappy Pikmi**\n\n"
        "Уворачивайся от колонн коттеджа! Твоя птичка окрашена в твой цвет аутфита: "
        f"**{color_display}**.\n\n"
        f"🏆 Твой лучший рекорд: **{high_score}** очков.\n\n"
        "Нажми кнопку ниже, чтобы начать раунд:"
    )
    await message.answer(text, reply_markup=keyboard, parse_mode="Markdown")


@game_router.callback_query(F.data == "open_game")
async def open_game_callback(callback: CallbackQuery) -> None:
    await callback.answer()
    user = await database.get_user(callback.from_user.id, callback.from_user.username)
    high_score = await database.get_user_high_score(callback.from_user.id)
    color_display = user["color"] if user else "Случайный 🟣"
    keyboard = await build_game_keyboard(callback.from_user.id, user)

    text = (
        "🎮 **Flappy Pikmi**\n\n"
        "Уворачивайся от колонн коттеджа! Твоя птичка окрашена в твой цвет аутфита: "
        f"**{color_display}**.\n\n"
        f"🏆 Твой лучший рекорд: **{high_score}** очков.\n\n"
        "Нажми кнопку ниже, чтобы начать раунд:"
    )
    if callback.message:
        await callback.message.answer(text, reply_markup=keyboard, parse_mode="Markdown")


@game_router.message(F.web_app_data)
async def web_app_data_handler(message: Message) -> None:
    """Handles game scores sent from the Telegram WebApp."""
    raw_data = message.web_app_data.data
    try:
        data = json.loads(raw_data)
        score = int(data.get("score", 0))
    except Exception as e:
        logger.warning(f"Не удалось распарсить данные WebApp: {e}")
        return

    result = await database.save_game_score(message.from_user.id, score)
    user = await database.get_user(message.from_user.id, message.from_user.username)
    keyboard = await build_game_keyboard(message.from_user.id, user)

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

    await message.answer(text, reply_markup=keyboard, parse_mode="Markdown")


@game_router.message(Command("top", "leaderboard", "records"))
@game_router.message(F.text.casefold().in_(["топ", "лидеры", "рекорды", "рекорд"]))
async def top_command_handler(message: Message) -> None:
    text = await format_leaderboard_text()
    user = await database.get_user(message.from_user.id, message.from_user.username)
    keyboard = await build_game_keyboard(message.from_user.id, user)
    await message.answer(text, reply_markup=keyboard, parse_mode="Markdown")


@game_router.callback_query(F.data == "game_top")
async def game_top_callback(callback: CallbackQuery) -> None:
    await callback.answer()
    text = await format_leaderboard_text()
    user = await database.get_user(callback.from_user.id, callback.from_user.username)
    keyboard = await build_game_keyboard(callback.from_user.id, user)
    if callback.message:
        await callback.message.answer(text, reply_markup=keyboard, parse_mode="Markdown")


async def format_leaderboard_text() -> str:
    top = await database.get_top_scores(limit=10)
    if not top:
        return (
            "🏆 **Таблица рекордов Flappy Pikmi**\n\n"
            "Пока никто не сыграл! Запусти игру и стань первым в списке."
        )

    medals = ["🥇", "🥈", "🥉"]
    lines = ["🏆 **Топ игроков Flappy Pikmi:**\n"]

    for idx, player in enumerate(top, 1):
        medal = medals[idx - 1] if idx <= 3 else f"{idx}."
        name = player["full_name"]
        uname = player["username"]
        score = player["high_score"]
        # Extract color emoji if present
        color_emoji = ""
        for symbol in ["🔴", "🔵", "🟢", "🟡", "⚫️", "⚪️", "🟣", "🟠"]:
            if symbol in player.get("color", ""):
                color_emoji = f" {symbol}"
                break

        lines.append(f"{medal} **{name}** ({uname}) — **{score}**{color_emoji}")

    return "\n".join(lines)
