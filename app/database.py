import aiosqlite
from pathlib import Path
from typing import Any, Dict, List, Optional

DB_PATH = Path(__file__).resolve().parent.parent / "pikmi_bot.db"


async def init_db() -> None:
    """
    Initializes the SQLite database with WAL mode and indices for maximum throughput.
    WAL mode allows simultaneous concurrent reads and writes without file locks.
    """
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA journal_mode = WAL;")
        await db.execute("PRAGMA busy_timeout = 5000;")
        await db.execute("PRAGMA synchronous = NORMAL;")
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                full_name TEXT NOT NULL,
                username TEXT NOT NULL,
                color TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        await db.execute("CREATE INDEX IF NOT EXISTS idx_users_color ON users(color);")
        await db.commit()


async def get_user(user_id: int) -> Optional[Dict[str, Any]]:
    """Retrieves a user by their Telegram user ID."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT user_id, full_name, username, color, created_at FROM users WHERE user_id = ?",
            (user_id,),
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                return dict(row)
            return None


async def get_user_by_username_or_id(identifier: str) -> Optional[Dict[str, Any]]:
    """Finds a user either by numeric ID or by @username."""
    cleaned = identifier.strip().lstrip("@").lower()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        # Try by user_id if numeric
        if cleaned.isdigit():
            async with db.execute(
                "SELECT user_id, full_name, username, color, created_at FROM users WHERE user_id = ?",
                (int(cleaned),),
            ) as cursor:
                row = await cursor.fetchone()
                if row:
                    return dict(row)

        # Try by username (case-insensitive)
        async with db.execute(
            "SELECT user_id, full_name, username, color, created_at FROM users WHERE LOWER(REPLACE(username, '@', '')) = ?",
            (cleaned,),
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                return dict(row)

    return None


async def add_user(user_id: int, full_name: str, username: str, color: str) -> bool:
    """
    Inserts a newly registered user with their assigned color.
    Returns True if successfully inserted, False if user already exists.
    """
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """
                INSERT INTO users (user_id, full_name, username, color)
                VALUES (?, ?, ?, ?)
                """,
                (user_id, full_name, username, color),
            )
            await db.commit()
            return True
    except aiosqlite.IntegrityError:
        return False


async def delete_user(identifier: str) -> Optional[Dict[str, Any]]:
    """Deletes a user by numeric ID or @username, returning the deleted user data if found."""
    user = await get_user_by_username_or_id(identifier)
    if not user:
        return None

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM users WHERE user_id = ?", (user["user_id"],))
        await db.commit()

    return user


async def set_user_color(identifier: str, new_color: str) -> Optional[Dict[str, Any]]:
    """Updates color for a user by numeric ID or @username."""
    user = await get_user_by_username_or_id(identifier)
    if not user:
        return None

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET color = ? WHERE user_id = ?",
            (new_color, user["user_id"]),
        )
        await db.commit()

    user["color"] = new_color
    return user


async def get_all_users() -> List[Dict[str, Any]]:
    """Returns all registered users ordered by registration date."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT user_id, full_name, username, color, created_at FROM users ORDER BY created_at ASC"
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]


async def get_users_by_color(color: str) -> List[Dict[str, Any]]:
    """Returns all users assigned to a specific color."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT user_id, full_name, username, color, created_at FROM users WHERE color = ? ORDER BY created_at ASC",
            (color,),
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]


async def get_stats() -> Dict[str, Any]:
    """Returns registration statistics and color distribution."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM users") as cursor:
            total_count = (await cursor.fetchone())[0]

        async with db.execute(
            "SELECT color, COUNT(*) FROM users GROUP BY color ORDER BY COUNT(*) DESC"
        ) as cursor:
            color_counts = await cursor.fetchall()

        return {
            "total": total_count,
            "colors": {color: count for color, count in color_counts},
        }


async def get_least_used_colors(available_colors: List[str]) -> List[str]:
    """
    Finds colors that currently have the minimum number of participants assigned.
    Used for smart balanced random selection.
    """
    async with aiosqlite.connect(DB_PATH) as db:
        counts = {color: 0 for color in available_colors}
        async with db.execute("SELECT color, COUNT(*) FROM users GROUP BY color") as cursor:
            rows = await cursor.fetchall()
            for color, count in rows:
                if color in counts:
                    counts[color] = count

        min_count = min(counts.values()) if counts else 0
        least_used = [color for color, count in counts.items() if count == min_count]
        return least_used

