import csv
import io
import logging
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from app import database
from app.config import config

logger = logging.getLogger(__name__)
admin_router = Router()


ORGANIZERS = {"babushkn228", "timtprod", "apemphasis"}


def is_admin(user) -> bool:
    """Checks if the given user is an admin by username or numeric ID."""
    if user.username and user.username.lower().lstrip("@") in ORGANIZERS:
        return True

    if not config.admin_id:
        return False

    admin_strs = [s.strip().lower().lstrip("@") for s in str(config.admin_id).split(",") if s.strip()]

    # Match by numeric ID
    if str(user.id) in admin_strs:
        return True

    # Match by username
    if user.username and user.username.lower().lstrip("@") in admin_strs:
        return True

    return False


def get_admin_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📊 Статистика", callback_data="admin_stats"),
                InlineKeyboardButton(text="👥 Список гостей", callback_data="admin_users"),
            ],
            [
                InlineKeyboardButton(text="🎛 DJ-пульт", callback_data="dj_panel"),
                InlineKeyboardButton(text="📁 Скачать CSV", callback_data="admin_export"),
            ],
        ]
    )


@admin_router.message(Command("id", "myid"))
async def myid_handler(message: Message) -> None:
    """Shows the user's Telegram numeric ID and username."""
    username_str = f"@{message.from_user.username}" if message.from_user.username else "нет"
    await message.answer(
        f"🆔 Твой Telegram ID: `{message.from_user.id}`\n"
        f"📱 Юзернейм: {username_str}",
        parse_mode="Markdown",
    )


@admin_router.message(Command("admin"))
async def admin_panel_handler(message: Message) -> None:
    if not is_admin(message.from_user):
        await message.answer("⛔️ Эта команда доступна только администратору бота.")
        return

    text = (
        "👑 **Панель управления коттеджем**\n\n"
        "Здесь ты можешь отслеживать регистрацию и управлять участниками:\n\n"
        "• `/stats` — общая статистика и распределение по цветам\n"
        "• `/export` — скачать `.csv` файл для Excel\n"
        "• `/users` — посмотреть список всех участников\n"
        "• `/reset @username` — сбросить выбор участника (чтобы он перепрошёл регистрацию)\n"
        "• `/setcolor @username <цвет>` — изменить цвет участника вручную\n"
        "• `/broadcast <текст>` — отправить рассылку всем зарегистрированным гостям\n"
    )
    await message.answer(text, reply_markup=get_admin_keyboard(), parse_mode="Markdown")


@admin_router.callback_query(F.data == "admin_stats")
async def callback_admin_stats(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user):
        await callback.answer("Нет прав.", show_alert=True)
        return

    await callback.answer()
    stats = await database.get_stats()
    total = stats["total"]

    if total == 0:
        await callback.message.answer("Пока никто не зарегистрировался на коттедж.")
        return

    lines = [f"📊 **Статистика участников:**\nВсего зарегистрировано: **{total}** чел.\n"]
    for color, count in stats["colors"].items():
        lines.append(f"• {color}: **{count}** чел.")

    await callback.message.answer("\n".join(lines), parse_mode="Markdown")


@admin_router.callback_query(F.data == "admin_users")
async def callback_admin_users(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user):
        await callback.answer("Нет прав.", show_alert=True)
        return

    await callback.answer()
    users = await database.get_all_users()
    if not users:
        await callback.message.answer("Список гостей пуст.")
        return

    lines = [f"👥 **Список участников ({len(users)} чел.):**\n"]
    for idx, u in enumerate(users, start=1):
        lines.append(f"{idx}. {u['full_name']} ({u['username']}) ➔ {u['color']}")

    full_text = "\n".join(lines)
    # Telegram message limit is 4096 characters, chunk if needed
    if len(full_text) > 4000:
        for chunk in [full_text[i:i + 4000] for i in range(0, len(full_text), 4000)]:
            await callback.message.answer(chunk)
    else:
        await callback.message.answer(full_text)


@admin_router.message(Command("users"))
async def users_command_handler(message: Message) -> None:
    if not is_admin(message.from_user):
        await message.answer("⛔️ Эта команда доступна только администратору.")
        return

    users = await database.get_all_users()
    if not users:
        await message.answer("Список гостей пуст.")
        return

    lines = [f"👥 **Список участников ({len(users)} чел.):**\n"]
    for idx, u in enumerate(users, start=1):
        lines.append(f"{idx}. {u['full_name']} ({u['username']}) ➔ {u['color']}")

    full_text = "\n".join(lines)
    if len(full_text) > 4000:
        for chunk in [full_text[i:i + 4000] for i in range(0, len(full_text), 4000)]:
            await message.answer(chunk)
    else:
        await message.answer(full_text)


@admin_router.callback_query(F.data == "admin_export")
async def callback_admin_export(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user):
        await callback.answer("Нет прав.", show_alert=True)
        return

    await callback.answer()
    users = await database.get_all_users()
    if not users:
        await callback.message.answer("Список участников пока пуст.")
        return

    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["ID", "ФИО", "Telegram", "Цвет", "Дата регистрации"])

    for u in users:
        writer.writerow([u["user_id"], u["full_name"], u["username"], u["color"], u["created_at"]])

    csv_bytes = output.getvalue().encode("utf-8-sig")
    document = BufferedInputFile(csv_bytes, filename="pikmi_cottage_guests.csv")

    await callback.message.answer_document(
        document=document,
        caption=f"📁 Список участников коттеджа (всего: {len(users)} чел.)",
    )


@admin_router.message(Command("reset"))
async def reset_user_handler(message: Message) -> None:
    """Allows admin to reset a user's selection so they can choose again."""
    if not is_admin(message.from_user):
        await message.answer("⛔️ Эта команда доступна только администратору.")
        return

    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        await message.answer("Использование: `/reset @username` или `/reset 123456789`", parse_mode="Markdown")
        return

    target = parts[1].strip()
    deleted = await database.delete_user(target)
    if deleted:
        await message.answer(
            f"✅ Участник **{deleted['full_name']}** ({deleted['username']}, ID: `{deleted['user_id']}`) удалён из базы.\n"
            f"Старый цвет: {deleted['color']}.\n"
            f"Теперь этот человек может заново пройти регистрацию и выбрать цвет!",
            parse_mode="Markdown",
        )
    else:
        await message.answer(f"❌ Участник `{target}` не найден в базе данных.", parse_mode="Markdown")


@admin_router.message(Command("setcolor"))
async def setcolor_handler(message: Message) -> None:
    """Allows admin to change a user's color manually."""
    if not is_admin(message.from_user):
        await message.answer("⛔️ Эта команда доступна только администратору.")
        return

    parts = message.text.split(maxsplit=2)
    if len(parts) < 3:
        await message.answer("Использование: `/setcolor @username Новый_Цвет`", parse_mode="Markdown")
        return

    target = parts[1].strip()
    new_color = parts[2].strip()

    updated = await database.set_user_color(target, new_color)
    if updated:
        await message.answer(
            f"✅ Цвет участника **{updated['full_name']}** ({updated['username']}) изменён на: **{new_color}**!",
            parse_mode="Markdown",
        )
    else:
        await message.answer(f"❌ Участник `{target}` не найден в базе данных.", parse_mode="Markdown")


@admin_router.message(Command("broadcast"))
async def broadcast_handler(message: Message) -> None:
    """Broadcasts a message to all registered users."""
    if not is_admin(message.from_user):
        await message.answer("⛔️ Эта команда доступна только администратору.")
        return

    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        await message.answer("Использование: `/broadcast Текст сообщения для всех`", parse_mode="Markdown")
        return

    broadcast_text = parts[1].strip()
    users = await database.get_all_users()
    if not users:
        await message.answer("Нет зарегистрированных пользователей для рассылки.")
        return

    status_msg = await message.answer(f"⏳ Начинаю рассылку для {len(users)} чел...")

    sent_count = 0
    failed_count = 0

    import asyncio
    from aiogram.exceptions import TelegramRetryAfter

    for u in users:
        try:
            await message.bot.send_message(
                chat_id=u["user_id"],
                text=f"📢 **Объявление от организаторов коттеджа:**\n\n{broadcast_text}",
                parse_mode="Markdown",
            )
            sent_count += 1
            await asyncio.sleep(0.05)  # Telegram broadcast rate limit ~20-25 msgs/sec
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after)
            try:
                await message.bot.send_message(
                    chat_id=u["user_id"],
                    text=f"📢 **Объявление от организаторов коттеджа:**\n\n{broadcast_text}",
                    parse_mode="Markdown",
                )
                sent_count += 1
            except Exception:
                failed_count += 1
        except Exception as e:
            logger.warning(f"Не удалось отправить сообщение {u['username']} ({u['user_id']}): {e}")
            failed_count += 1

    await status_msg.edit_text(
        f"✅ **Рассылка завершена!**\n\n"
        f"• Успешно доставлено: {sent_count}\n"
        f"• Ошибок (бот заблокирован): {failed_count}",
        parse_mode="Markdown",
    )

