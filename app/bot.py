import asyncio
import logging
import os
import sys
from pathlib import Path
from aiohttp import web

# Add project root directory to sys.path so the module can be run directly as `python app/bot.py`
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from aiogram import Bot, Dispatcher
from aiogram.types import BotCommand

from app.config import config
from app.database import init_db
from app.handlers.admin import admin_router
from app.handlers.game import game_router
from app.handlers.music import music_router
from app.handlers.user import router

from app.middlewares.throttling import AntiFloodMiddleware

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - [%(levelname)s] - %(name)s - %(message)s"
)
logger = logging.getLogger(__name__)

bot = Bot(token=config.bot_token)
dp = Dispatcher()

# Register anti-flood middleware to protect from click spam
dp.message.middleware(AntiFloodMiddleware(limit=0.7))
dp.callback_query.middleware(AntiFloodMiddleware(limit=0.7))

# Register routers: admin, game and music commands take precedence
dp.include_router(admin_router)
dp.include_router(game_router)
dp.include_router(music_router)
dp.include_router(router)


async def start_healthcheck_server() -> web.AppRunner:
    """Starts a lightweight HTTP health check endpoint for cloud platforms like Render / Koyeb."""
    port = int(os.environ.get("PORT", "8080"))
    app = web.Application()

    async def handle_ping(request: web.Request) -> web.Response:
        return web.Response(text="Pikmi Bot is running.", content_type="text/plain")

    app.router.add_get("/", handle_ping)
    app.router.add_get("/health", handle_ping)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info(f"Облачный healthcheck HTTP-сервер активен на порту {port}")
    return runner


async def main():
    logger.info("Инициализация базы данных...")
    await init_db()
    logger.info("База данных SQLite готова к работе.")

    runner = None
    # If deployed on cloud with PORT environment variable (e.g. Render, Railway, Koyeb)
    if os.environ.get("PORT"):
        try:
            runner = await start_healthcheck_server()
        except Exception as e:
            logger.warning(f"Не удалось запустить healthcheck сервер: {e}")

    # If running on Render, disable polling because the user switched to Docker
    if os.environ.get("RENDER") and os.environ.get("RUN_ON_RENDER") != "true":
        logger.info(
            "Обнаружено окружение Render. Бот переведён на локальный Docker. "
            "Поллинг Telegram на Render отключён во избежание TelegramConflictError."
        )
        try:
            while True:
                await asyncio.sleep(3600)
        finally:
            if runner:
                await runner.cleanup()
            await bot.session.close()
        return

    logger.info("Настройка команд меню бота...")
    try:
        await bot.set_my_commands([
            BotCommand(command="start", description="Запустить бота / Проверить свой цвет"),
            BotCommand(command="color", description="Узнать свой цвет аутфита"),
            BotCommand(command="game", description="Играть в Flappy Pikmi"),
            BotCommand(command="top", description="Таблица рекордов игры"),
            BotCommand(command="music", description="Заказать трек на вечеринку"),
            BotCommand(command="stats", description="Статистика по цветам"),
            BotCommand(command="help", description="Справка по боту"),
        ])
    except Exception as e:
        logger.warning(f"Не удалось настроить команды меню: {e}")

    # Remove webhook if any and discard old unprocessed messages
    await bot.delete_webhook(drop_pending_updates=True)
    logger.info("Бот успешно запущен и ожидает сообщений!")

    try:
        await dp.start_polling(bot)
    finally:
        if runner:
            await runner.cleanup()
        await bot.session.close()
        logger.info("Сессия бота закрыта.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Работа бота завершена.")
