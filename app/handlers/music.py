import html
import logging
from typing import Optional
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from app import database
from app.handlers.admin import is_admin

logger = logging.getLogger(__name__)
music_router = Router()


class MusicOrder(StatesGroup):
    waiting_for_track = State()


def get_music_main_keyboard(is_org: bool = False) -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text="➕ Заказать трек 🎧", callback_data="order_song")],
        [InlineKeyboardButton(text="📋 Мои заказы", callback_data="my_songs")],
    ]
    if is_org:
        buttons.append([InlineKeyboardButton(text="🎛 DJ-пульт (Орги)", callback_data="dj_panel")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_cancel_order_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Отмена ❌", callback_data="cancel_music_order")]
        ]
    )


def get_after_order_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="➕ Заказать ещё трек", callback_data="order_song")],
            [InlineKeyboardButton(text="📋 Посмотреть мои заказы", callback_data="my_songs")],
        ]
    )


async def build_dj_panel_keyboard(tracks: list) -> InlineKeyboardMarkup:
    keyboard = []
    # Up to 8 active tracks in one view
    for t in tracks[:8]:
        t_id = t["id"]
        # Shorten track title if very long for button label
        short_title = t["track_text"]
        if len(short_title) > 28:
            short_title = short_title[:25] + "..."
        keyboard.append([
            InlineKeyboardButton(text=f"▶️ {short_title}", callback_data=f"dj_play:{t_id}"),
            InlineKeyboardButton(text="❌", callback_data=f"dj_skip:{t_id}"),
        ])

    bottom_row = [
        InlineKeyboardButton(text="🔄 Обновить", callback_data="dj_refresh"),
    ]
    if tracks:
        bottom_row.append(InlineKeyboardButton(text="🗑 Очистить всё", callback_data="dj_clear_confirm"))

    keyboard.append(bottom_row)
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


# ==========================================
# User Commands & Handlers
# ==========================================


@music_router.message(Command("music", "song", "track", "songs"))
@music_router.message(F.text.casefold().in_(["музыка", "трек", "песня", "заказ трека", "заказ музыки", "диджей", "плейлист"]))
async def music_command_handler(message: Message, state: FSMContext) -> None:
    await state.clear()
    is_org = is_admin(message.from_user)
    text = (
        "🎵 **Музыкальный пульт нашего коттеджа** 🔊\n\n"
        "Хочешь услышать любимую песню на колонках вечеринки? "
        "Закажи её прямо сейчас — она сразу попадёт диджею и организаторам!\n\n"
        "Выбирай действие ниже 👇"
    )
    await message.answer(text, reply_markup=get_music_main_keyboard(is_org), parse_mode="Markdown")


@music_router.callback_query(F.data == "order_song")
async def start_order_song_callback(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    await state.set_state(MusicOrder.waiting_for_track)
    text = (
        "🎧 **Заказ музыки на вечеринку**\n\n"
        "Напиши **исполнителя и название песни** ответным сообщением (или пришли ссылку на Яндекс.Музыку, Spotify, YouTube, Apple Music или VK):\n\n"
        "_Пример:_ `The Weeknd - Blinding Lights`"
    )
    if callback.message:
        await callback.message.answer(
            text,
            reply_markup=get_cancel_order_keyboard(),
            parse_mode="Markdown",
        )


@music_router.callback_query(F.data == "cancel_music_order")
async def cancel_music_order_callback(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.answer("Заказ трека отменён")
    if callback.message:
        is_org = is_admin(callback.from_user)
        await callback.message.edit_text(
            "Заказ трека отменён. Ты можешь вернуться к заказу музыки в любой момент!",
            reply_markup=get_music_main_keyboard(is_org),
        )


@music_router.message(MusicOrder.waiting_for_track)
async def process_song_text(message: Message, state: FSMContext) -> None:
    if not message.text:
        await message.answer("Пожалуйста, отправь название трека или ссылку текстом:")
        return

    text = message.text.strip()
    if text.startswith("/"):
        if text == "/cancel":
            await state.clear()
            await message.answer("Заказ трека отменён.")
            return
        await message.answer("Пожалуйста, отправь название песни текстом, а не команду:")
        return

    if len(text) < 2 or len(text) > 300:
        await message.answer("Слишком короткое или слишком длинное название. Укажи корректный трек:")
        return

    await state.clear()

    # Get user profile if registered
    user = await database.get_user(message.from_user.id, message.from_user.username)
    user_name = user["full_name"] if user else (message.from_user.full_name or "Гость")
    username = f"@{message.from_user.username}" if message.from_user.username else (user["username"] if user else "без юзернейма")

    track_id = await database.add_track(
        user_id=message.from_user.id,
        user_name=user_name,
        username=username,
        track_text=text,
    )

    logger.info(f"Новый заказ трека #{track_id} от {username}: {text}")

    response = (
        "🎉 **Трек успешно добавлен в очередь!**\n\n"
        f"🎵 **Песня:** {text}\n"
        f"👤 **Заказчик:** {user_name} ({username})\n\n"
        "Твой трек уже отображается на DJ-пульте организаторов. "
        "Как только диджей включит его на колонке, тебе придёт уведомление! 💃🕺🔊"
    )
    await message.answer(response, reply_markup=get_after_order_keyboard(), parse_mode="Markdown")


@music_router.callback_query(F.data == "my_songs")
async def my_songs_callback(callback: CallbackQuery) -> None:
    await callback.answer()
    tracks = await database.get_user_tracks(callback.from_user.id)

    if not tracks:
        text = (
            "🎧 **Твои заказы музыки:**\n\n"
            "Ты пока не заказал(а) ни одного трека!\n"
            "Нажми кнопку ниже, чтобы заказать первую песню."
        )
        await callback.message.answer(
            text,
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="➕ Заказать трек", callback_data="order_song")]]
            ),
            parse_mode="Markdown",
        )
        return

    status_icons = {
        "pending": "⏳ В очереди",
        "played": "✅ Уже сыграл",
        "skipped": "❌ Пропущен",
    }

    lines = ["🎧 **Твои заказанные треки:**\n"]
    for i, t in enumerate(tracks[:15], 1):
        st = status_icons.get(t["status"], t["status"])
        lines.append(f"{i}. **{t['track_text']}** — {st}")

    if len(tracks) > 15:
        lines.append(f"\n_...и ещё {len(tracks) - 15} треков в истории._")

    lines.append("\nХочешь добавить ещё?")
    await callback.message.answer(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="➕ Заказать ещё трек", callback_data="order_song")]]
        ),
        parse_mode="Markdown",
    )


# ==========================================
# Organizer DJ-Panel Handlers
# ==========================================


@music_router.message(Command("dj", "playlist"))
async def dj_command_handler(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user):
        # Regular guests get redirected to user music menu
        await music_command_handler(message, state)
        return

    await render_dj_panel(message, is_new=True)


@music_router.callback_query(F.data == "dj_panel")
async def dj_panel_callback(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user):
        await callback.answer("⛔️ DJ-пульт доступен только организаторам коттеджа.", show_alert=True)
        return

    await callback.answer()
    await render_dj_panel(callback.message, is_new=False)


@music_router.callback_query(F.data == "dj_refresh")
async def dj_refresh_callback(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user):
        await callback.answer("⛔️ Только для организаторов.", show_alert=True)
        return

    await callback.answer("Обновлено! 🔄")
    await render_dj_panel(callback.message, is_new=False)


async def render_dj_panel(message: Message, is_new: bool = False) -> None:
    tracks = await database.get_active_tracks()
    stats = await database.get_tracks_stats()

    if not tracks:
        text = (
            "🎛 **DJ-пульт вечеринки** 🔊\n\n"
            "🎉 **Очередь чиста!** Все заказанные треки уже сыграли либо новых заказов пока нет.\n\n"
            f"📊 **Статистика музыки за вечер:**\n"
            f"• Сыграно треков: **{stats['played']}**\n"
            f"• Всего заказов: **{stats['total']}**"
        )
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🔄 Проверить новые заказы", callback_data="dj_refresh")]
            ]
        )
        if is_new:
            await message.answer(text, reply_markup=kb, parse_mode="Markdown")
        else:
            try:
                await message.edit_text(text, reply_markup=kb, parse_mode="Markdown")
            except Exception:
                await message.answer(text, reply_markup=kb, parse_mode="Markdown")
        return

    lines = [
        f"🎛 **DJ-пульт вечеринки (В очереди: {len(tracks)})** 🔊\n",
        "Нажми **▶️** чтобы отметить трек включённым *(гость получит уведомление!)*, или **❌** чтобы скипнуть:\n",
    ]

    for i, t in enumerate(tracks[:8], 1):
        lines.append(f"{i}. 🎵 **{t['track_text']}**\n   👤 _{t['user_name']}_ ({t['username']})")

    if len(tracks) > 8:
        lines.append(f"\n_...и ещё {len(tracks) - 8} треков в очереди._")

    text = "\n".join(lines)
    kb = await build_dj_panel_keyboard(tracks)

    if is_new:
        await message.answer(text, reply_markup=kb, parse_mode="Markdown", disable_web_page_preview=True)
    else:
        try:
            await message.edit_text(text, reply_markup=kb, parse_mode="Markdown", disable_web_page_preview=True)
        except Exception:
            await message.answer(text, reply_markup=kb, parse_mode="Markdown", disable_web_page_preview=True)


@music_router.callback_query(F.data.startswith("dj_play:"))
async def dj_play_track_callback(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user):
        await callback.answer("⛔️ Только для организаторов.", show_alert=True)
        return

    track_id = int(callback.data.split(":")[1])
    track = await database.set_track_status(track_id, "played")

    if not track:
        await callback.answer("Трек уже не найден в очереди.", show_alert=True)
        await render_dj_panel(callback.message, is_new=False)
        return

    await callback.answer(f"Включено: {track['track_text'][:25]}! 🔊")

    # Notify the guest who requested this track
    try:
        user_notification = (
            "🎉 **Твой трек включили на колонке!** 🔊💃🕺\n\n"
            f"🎵 **«{track['track_text']}»** прямо сейчас играет на вечеринке!\n\n"
            "Врубайся на танцпол! ✨"
        )
        await callback.bot.send_message(
            chat_id=track["user_id"],
            text=user_notification,
            parse_mode="Markdown",
        )
    except Exception as e:
        logger.warning(f"Не удалось отправить уведомление гостю {track['user_id']}: {e}")

    # Re-render DJ panel
    await render_dj_panel(callback.message, is_new=False)


@music_router.callback_query(F.data.startswith("dj_skip:"))
async def dj_skip_track_callback(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user):
        await callback.answer("⛔️ Только для организаторов.", show_alert=True)
        return

    track_id = int(callback.data.split(":")[1])
    await database.set_track_status(track_id, "skipped")
    await callback.answer("Трек пропущен ❌")
    await render_dj_panel(callback.message, is_new=False)


@music_router.callback_query(F.data == "dj_clear_confirm")
async def dj_clear_confirm_callback(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user):
        await callback.answer("⛔️ Только для организаторов.", show_alert=True)
        return

    await callback.answer()
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Да, очистить всё! 🗑", callback_data="dj_clear_do"),
                InlineKeyboardButton(text="Отмена ↩️", callback_data="dj_refresh"),
            ]
        ]
    )
    if callback.message:
        await callback.message.edit_text(
            "⚠️ **Точно очистить всю текущую очередь треков?**\n\nВсе ожидающие треки будут помечены как пропущенные.",
            reply_markup=kb,
            parse_mode="Markdown",
        )


@music_router.callback_query(F.data == "dj_clear_do")
async def dj_clear_do_callback(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user):
        await callback.answer("⛔️ Только для организаторов.", show_alert=True)
        return

    cleared = await database.clear_all_pending_tracks()
    await callback.answer(f"Очищено {cleared} треков!", show_alert=True)
    await render_dj_panel(callback.message, is_new=False)
