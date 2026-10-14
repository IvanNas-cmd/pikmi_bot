import asyncio
import csv
import io
import random
from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from app import database
from app.config import config
from app.services.sheets import send_to_google_sheet

router = Router()

COLORS = [
    "Красный 🔴",
    "Синий 🔵",
    "Зелёный 🟢",
    "Жёлтый 🟡",
    "Чёрный ⚫️",
    "Белый ⚪️",
    "Фиолетовый 🟣",
    "Оранжевый 🟠",
]


class Registration(StatesGroup):
    waiting_for_full_name = State()
    waiting_for_username = State()
    waiting_for_confirmation = State()


def get_start_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Крутить рулетку цветов 🎲", callback_data="start_reg")]
        ]
    )


def get_confirmation_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Да, всё верно! Крутить рулетку 🎲",
                    callback_data="confirm_registration",
                )
            ],
            [
                InlineKeyboardButton(text="Исправить ✏️", callback_data="edit_registration"),
                InlineKeyboardButton(text="Отмена ❌", callback_data="cancel_reg"),
            ],
        ]
    )


def get_cancel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Отмена ❌", callback_data="cancel_reg")]
        ]
    )


def get_info_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📍 Яндекс.Карты (скоро ⏳)", callback_data="info_soon_maps"),
                InlineKeyboardButton(text="⏰ Тайминг (скоро ⏳)", callback_data="info_soon_timing"),
            ],
            [
                InlineKeyboardButton(text="🔄 Обновить инфо", callback_data="refresh_info"),
            ],
        ]
    )


def get_registered_user_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🎵 Заказать трек 🎧", callback_data="order_song")],
            [InlineKeyboardButton(text="🏡 Инфо-гид по коттеджу", callback_data="cottage_info")],
        ]
    )


INFO_TEXT = (
    "🏡 **Гид по нашему ПИкми коттеджу** ✨\n\n"
    "📍 **Точный адрес и локация:**\n"
    "⏳ _Информация появится позже._\n"
    "Точные координаты и ссылка на Яндекс.Карты будут опубликованы организаторами ближе к дате поездки.\n\n"
    "⏰ **Тайминг заезда и мероприятий:**\n"
    "⏳ _Информация появится позже._\n"
    "Точное время сбора, заселения, шашлыков и выезда организаторы сообщат перед выездом.\n\n"
    "🎒 **Чек-лист: что точно взять с собой:**\n"
    "• 🪪 **Паспорт** (обязательно для заселения!)\n"
    "• 🎨 **Твой аутфит** под выпавший цвет для легит-чека\n"
    "• 🩱 **Плавки / купальник** (для бани и водных процедур)\n"
    "• 🩴 **Тапочки** для дома и бани\n"
    "• 🧦 **Сменные носки** и тёплая/удобная домашняя одежда\n"
    "• 🔋 **Зарядку для телефона** и Powerbank\n"
    "• 💊 **Личную аптечку** (пластыри, специфические лекарства)\n"
    "• 🦷 Зубную щётку и средства гигиены\n"
    "• ✨ Отличное настроение и настрой на незабываемый отдых!\n\n"
    "📜 **Правила дома:**\n"
    "⏳ _Информация появится позже (зоны для курения, тихая зона отдыха, правила пользования баней и распределение комнат)._\n\n"
    "📢 _Следи за обновлениями — как только появятся детали, организаторы пришлют уведомление прямо в этот чат!_"
)


@router.message(CommandStart())
async def start_handler(message: Message, state: FSMContext) -> None:
    await state.clear()
    user_id = message.from_user.id
    user = await database.get_user(user_id, message.from_user.username)

    if user:
        await message.answer(
            f"👋 Привет, {user['full_name']}!\n\n"
            f"Ты уже прошёл(ла) распределение на наш ПИкми коттедж 🏡✨\n\n"
            f"🎨 Твой цвет аутфита: **{user['color']}**\n"
            f"📱 Твой Telegram: {user['username']}\n\n"
            "⚠️ Напоминаем: цвет выбирается **только один раз** и изменению не подлежит.\n"
            "Готовь бомбический образ! ✨",
            reply_markup=get_registered_user_keyboard(),
            parse_mode="Markdown",
        )
        return

    await message.answer(
        "👋 Привет! Добро пожаловать на наш ПИкми коттедж 🏡✨\n\n"
        "Я ПИкми бот и я помогу тебе выбрать цвет для твоего аутфита, чтобы ты прошёл легит-чек.\n\n"
        "⚠️ **Важно:**\n"
        "• Цвет выбирается абсолютно случайно 🎲\n"
        "• Выбор делается **только один раз**, поменять цвет будет нельзя!\n\n"
        "Перед выбором цвета нужно указать ФИО и Telegram-юзернейм.\n\n"
        "Нажми кнопку ниже, чтобы начать! 👇",
        reply_markup=get_start_keyboard(),
        parse_mode="Markdown",
    )


@router.message(Command("cancel"))
async def cancel_handler(message: Message, state: FSMContext) -> None:
    current_state = await state.get_state()
    if current_state is None:
        await message.answer("Сейчас нет активного процесса для отмены.")
        return

    await state.clear()
    await message.answer(
        "Регистрация отменена. Когда будешь готов(а), нажми /start или /color.",
        reply_markup=get_start_keyboard(),
    )


@router.callback_query(F.data == "cancel_reg")
async def cancel_callback_handler(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.answer("Регистрация отменена")
    if callback.message:
        await callback.message.edit_text(
            "Регистрация отменена. Когда будешь готов(а), нажми /start или /color.",
            reply_markup=get_start_keyboard(),
        )


@router.callback_query(F.data == "start_reg")
async def start_reg_callback(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = callback.from_user.id
    user = await database.get_user(user_id, callback.from_user.username)

    if user:
        await callback.answer()
        if callback.message:
            await callback.message.edit_text(
                f"Ты уже выбрал(а) свой цвет для коттеджа: **{user['color']}**! 🎨\n\n"
                "⚠️ Менять цвет нельзя. Готовь образ! ✨",
                reply_markup=get_registered_user_keyboard(),
                parse_mode="Markdown",
            )
        return

    await state.set_state(Registration.waiting_for_full_name)
    await callback.answer()
    text = (
        "📝 **Шаг 1 из 2**\n\n"
        "Напиши своё **ФИО** (Фамилию и Имя) ответным сообщением:"
    )
    if callback.message:
        await callback.message.edit_text(text, reply_markup=get_cancel_keyboard(), parse_mode="Markdown")


@router.message(Command("color", "colors", "mycolor"))
async def color_command_handler(message: Message, state: FSMContext) -> None:
    user_id = message.from_user.id
    user = await database.get_user(user_id, message.from_user.username)

    if user:
        await message.answer(
            f"🎨 Твой цвет аутфита на коттедж: **{user['color']}**!\n"
            f"👤 ФИО: {user['full_name']}\n"
            f"📱 Telegram: {user['username']}\n\n"
            "⚠️ Менять цвет нельзя. Готовь образ! ✨",
            reply_markup=get_registered_user_keyboard(),
            parse_mode="Markdown",
        )
        return

    # User is not registered yet, begin registration
    await state.set_state(Registration.waiting_for_full_name)
    await message.answer(
        "Перед тем как узнать цвет, давай познакомимся!\n\n"
        "📝 **Шаг 1 из 2**\n\n"
        "Напиши своё **ФИО** (Фамилию и Имя) ответным сообщением:",
        reply_markup=get_cancel_keyboard(),
        parse_mode="Markdown",
    )


@router.message(Registration.waiting_for_full_name)
async def process_full_name(message: Message, state: FSMContext) -> None:
    if not message.text:
        await message.answer("Пожалуйста, отправь свои Фамилию и Имя текстом:")
        return

    text = message.text.strip()
    if text.startswith("/"):
        if text == "/cancel":
            await cancel_handler(message, state)
        else:
            await message.answer("Пожалуйста, напиши своё настоящее ФИО текстом, а не команду:")
        return

    if len(text) < 2 or len(text) > 100:
        await message.answer("Пожалуйста, укажи корректные Фамилию и Имя:")
        return

    await state.update_data(full_name=text)
    await state.set_state(Registration.waiting_for_username)

    suggested = message.from_user.username
    buttons = []
    if suggested:
        buttons.append([InlineKeyboardButton(text=f"Использовать @{suggested}", callback_data="use_current_username")])
    buttons.append([InlineKeyboardButton(text="Отмена ❌", callback_data="cancel_reg")])

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

    prompt = (
        f"Отлично, {text}! 👏\n\n"
        "📝 **Шаг 2 из 2**\n\n"
        "Укажи свой **Telegram юзернейм** через @ (например, `@username`):"
    )
    if suggested:
        prompt += f"\n\nТы можешь нажать на кнопку `Использовать @{suggested}` или написать вручную:"

    await message.answer(prompt, reply_markup=keyboard, parse_mode="Markdown")


@router.callback_query(Registration.waiting_for_username, F.data == "use_current_username")
async def process_current_username_callback(callback: CallbackQuery, state: FSMContext) -> None:
    tg_username = callback.from_user.username
    if not tg_username:
        await callback.answer("У твоего профиля нет юзернейма. Напиши его текстом в чат.", show_alert=True)
        return

    await callback.answer()
    data = await state.get_data()
    full_name = data.get("full_name", "Гость")
    username = f"@{tg_username}"

    await state.update_data(username=username)
    await show_confirmation_screen(
        message=callback.message,
        full_name=full_name,
        username=username,
        state=state,
        is_callback=True,
    )


@router.message(Registration.waiting_for_username)
async def process_username_message(message: Message, state: FSMContext) -> None:
    if not message.text:
        await message.answer("Пожалуйста, отправь свой никнейм текстом (например, @username):")
        return

    text = message.text.strip()
    if text.startswith("/"):
        if text == "/cancel":
            await cancel_handler(message, state)
        else:
            await message.answer("Пожалуйста, укажи свой никнейм через @, а не команду:")
        return

    if not text.startswith("@"):
        text = f"@{text}"

    if len(text) < 3 or " " in text:
        await message.answer("Пожалуйста, укажи корректный Telegram юзернейм через @ (без пробелов):")
        return

    data = await state.get_data()
    full_name = data.get("full_name", "Гость")
    username = text

    await state.update_data(username=username)
    await show_confirmation_screen(
        message=message,
        full_name=full_name,
        username=username,
        state=state,
        is_callback=False,
    )


async def show_confirmation_screen(
    message: Message | None,
    full_name: str,
    username: str,
    state: FSMContext,
    is_callback: bool = False,
) -> None:
    await state.set_state(Registration.waiting_for_confirmation)
    text = (
        "📋 **Проверь свои данные перед выбором цвета:**\n\n"
        f"👤 **ФИО:** {full_name}\n"
        f"📱 **Telegram:** {username}\n\n"
        "⚠️ **Важно:** после подтверждения цвет будет выбран и **закреплён навсегда** без возможности перевыбора!\n\n"
        "Всё указано верно?"
    )
    if message:
        if is_callback:
            try:
                await message.edit_text(text, reply_markup=get_confirmation_keyboard(), parse_mode="Markdown")
            except Exception:
                await message.answer(text, reply_markup=get_confirmation_keyboard(), parse_mode="Markdown")
        else:
            await message.answer(text, reply_markup=get_confirmation_keyboard(), parse_mode="Markdown")


@router.callback_query(Registration.waiting_for_confirmation, F.data == "edit_registration")
async def edit_registration_callback(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    await state.set_state(Registration.waiting_for_full_name)
    text = (
        "🔄 Давай исправим данные!\n\n"
        "📝 **Шаг 1 из 2**\n\n"
        "Напиши своё **ФИО** (Фамилию и Имя) заново:"
    )
    if callback.message:
        await callback.message.edit_text(text, reply_markup=get_cancel_keyboard(), parse_mode="Markdown")


@router.callback_query(Registration.waiting_for_confirmation, F.data == "confirm_registration")
async def confirm_registration_callback(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    data = await state.get_data()
    full_name = data.get("full_name", "Гость")
    username = data.get("username", f"@{callback.from_user.username}" if callback.from_user.username else "Гость")

    await state.clear()
    await finalize_registration(
        user_id=callback.from_user.id,
        full_name=full_name,
        username=username,
        message=callback.message,
        is_callback=True,
    )


async def finalize_registration(
    user_id: int,
    full_name: str,
    username: str,
    message: Message | None,
    is_callback: bool = False,
) -> None:
    # Check if user somehow was already registered
    existing_user = await database.get_user(user_id, username)
    if existing_user:
        text = (
            f"Ты уже выбрал(а) свой цвет для коттеджа: **{existing_user['color']}**! 🎨\n\n"
            "⚠️ Менять цвет нельзя. Готовь образ! ✨"
        )
        if message:
            if is_callback:
                await message.edit_text(text, reply_markup=get_registered_user_keyboard(), parse_mode="Markdown")
            else:
                await message.answer(text, reply_markup=get_registered_user_keyboard(), parse_mode="Markdown")
        return

    # Feature 2: Smart Color Balancing (pick from least occupied colors)
    least_used_colors = await database.get_least_used_colors(COLORS)
    chosen_color = random.choice(least_used_colors)

    # Save to SQLite
    success = await database.add_user(
        user_id=user_id,
        full_name=full_name,
        username=username,
        color=chosen_color,
    )

    if not success:
        # Concurrent race-condition fallback
        saved_user = await database.get_user(user_id, username)
        saved_color = saved_user["color"] if saved_user else chosen_color
        text = (
            f"Ты уже зарегистрирован(а)! Твой цвет: **{saved_color}**! 🎨\n\n"
            "⚠️ Менять цвет нельзя. Готовь образ! ✨"
        )
        if message:
            if is_callback:
                await message.edit_text(text, reply_markup=get_registered_user_keyboard(), parse_mode="Markdown")
            else:
                await message.answer(text, reply_markup=get_registered_user_keyboard(), parse_mode="Markdown")
        return

    # Asynchronously push to Google Sheets in background
    asyncio.create_task(
        send_to_google_sheet(
            user_id=user_id,
            full_name=full_name,
            username=username,
            color=chosen_color,
        )
    )

    response_text = (
        "🎉 **Легит-чек пройден! Цвет выбран!**\n\n"
        f"👤 **ФИО:** {full_name}\n"
        f"📱 **Telegram:** {username}\n"
        f"🎨 **Твой цвет аутфита на коттедж: {chosen_color}**\n\n"
        "🔒 **Цвет зафиксирован** и больше не меняется!\n"
        "Готовь стильный образ под свой цвет. До встречи на коттедже! ✨🏡"
    )

    if message:
        if is_callback:
            try:
                await message.edit_text(response_text, reply_markup=get_registered_user_keyboard(), parse_mode="Markdown")
            except Exception:
                await message.answer(response_text, reply_markup=get_registered_user_keyboard(), parse_mode="Markdown")
        else:
            await message.answer(response_text, reply_markup=get_registered_user_keyboard(), parse_mode="Markdown")


@router.message(Command("stats"))
async def stats_command_handler(message: Message) -> None:
    stats = await database.get_stats()
    total = stats["total"]

    if total == 0:
        await message.answer("Пока никто не зарегистрировался на коттедж.")
        return

    lines = [f"📊 **Статистика участников коттеджа:**\nВсего зарегистрировано: **{total}** чел.\n"]
    for color, count in stats["colors"].items():
        lines.append(f"• {color}: **{count}** чел.")

    await message.answer("\n".join(lines), parse_mode="Markdown")


from app.handlers.admin import is_admin


@router.message(Command("export"))
async def export_command_handler(message: Message) -> None:
    if not is_admin(message.from_user):
        await message.answer("⛔️ Эта команда доступна только организаторам.")
        return

    users = await database.get_all_users()
    if not users:
        await message.answer("Список участников пока пуст.")
        return

    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["ID", "ФИО", "Telegram", "Цвет", "Дата регистрации"])

    for u in users:
        writer.writerow([u["user_id"], u["full_name"], u["username"], u["color"], u["created_at"]])

    # Encode with UTF-8 BOM so Excel opens it with proper Cyrillic encoding
    csv_bytes = output.getvalue().encode("utf-8-sig")
    document = BufferedInputFile(csv_bytes, filename="pikmi_cottage_guests.csv")

    await message.answer_document(
        document=document,
        caption=f"📁 Список участников коттеджа (всего: {len(users)} чел.)"
    )


@router.message(Command("help"))
async def help_handler(message: Message) -> None:
    await message.answer(
        "ℹ️ **Доступные команды:**\n\n"
        "/start — Приветствие и регистрация\n"
        "/color — Узнать свой цвет (или зарегистрироваться)\n"
        "/music — Заказать трек на вечеринку 🎧\n"
        "/info — Инфо-гид по коттеджу (адрес, правила, тайминг)\n"
        "/stats — Статистика распределения по цветам\n"
        "/dj — DJ-пульт для организаторов 🎛\n"
        "/cancel — Отменить текущее действие\n"
        "/help — Справка по боту\n\n"
        "⚠️ Помни: каждый участник получает цвет только один раз!",
        parse_mode="Markdown",
    )


@router.message(Command("info", "location", "cottage", "guide"))
async def info_command_handler(message: Message) -> None:
    await message.answer(
        INFO_TEXT,
        reply_markup=get_info_keyboard(),
        parse_mode="Markdown",
        disable_web_page_preview=True,
    )


@router.callback_query(F.data == "cottage_info")
async def cottage_info_callback(callback: CallbackQuery) -> None:
    await callback.answer()
    if callback.message:
        await callback.message.answer(
            INFO_TEXT,
            reply_markup=get_info_keyboard(),
            parse_mode="Markdown",
            disable_web_page_preview=True,
        )


@router.callback_query(F.data == "refresh_info")
async def refresh_info_callback(callback: CallbackQuery) -> None:
    await callback.answer("Информация актуальна на данный момент! ⏳", show_alert=True)


@router.callback_query(F.data == "info_soon_maps")
async def info_soon_maps_callback(callback: CallbackQuery) -> None:
    await callback.answer("📍 Точные координаты для Яндекс.Карт появятся позже!", show_alert=True)


@router.callback_query(F.data == "info_soon_timing")
async def info_soon_timing_callback(callback: CallbackQuery) -> None:
    await callback.answer("⏰ Точный тайминг заезда и шашлыка появится ближе к дате!", show_alert=True)


@router.message(F.text.casefold().in_(["цвет", "мой цвет", "рулетка"]))
async def text_trigger_handler(message: Message, state: FSMContext) -> None:
    await color_command_handler(message, state)


@router.message(F.text.casefold().in_(["инфо", "информация", "локация", "где", "коттедж", "адрес", "тайминг", "правила"]))
async def text_info_trigger_handler(message: Message) -> None:
    await info_command_handler(message)
