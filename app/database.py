import aiosqlite
from pathlib import Path
from typing import Any, Dict, List, Optional

DB_PATH = Path(__file__).resolve().parent.parent / "pikmi_bot.db"


ORGANIZERS_DATA = [
    {
        "user_id": 858031778,
        "full_name": "Насенник Иван",
        "username": "@babushkn228",
        "color": "Синий 🔵",
    },
    {
        "user_id": 843584819,
        "full_name": "Тышко Тимофей",
        "username": "@timtprod",
        "color": "Белый ⚪️",
    },
    {
        "user_id": 999001,
        "full_name": "Козловский Евгений",
        "username": "@apemphasis",
        "color": "Красный 🔴",
    },
    {
        "user_id": 999002,
        "full_name": "Громадская Алина",
        "username": "@gromadskayaaaa",
        "color": "Оранжевый 🟠",
    },
]

ORGANIZER_USERNAMES = {"babushkn228", "timtprod", "apemphasis", "gromadskayaaaa"}


async def seed_organizers() -> None:
    """Ensures that the 4 organizers are pre-registered with correct names and assigned colors."""
    async with aiosqlite.connect(DB_PATH) as db:
        for org in ORGANIZERS_DATA:
            cleaned_username = org["username"].strip().lstrip("@").lower()
            # Check by username
            async with db.execute(
                "SELECT user_id FROM users WHERE LOWER(REPLACE(username, '@', '')) = ?",
                (cleaned_username,),
            ) as cursor:
                row = await cursor.fetchone()

            if row:
                # Update full_name and color if needed
                await db.execute(
                    "UPDATE users SET full_name = ?, color = ? WHERE user_id = ?",
                    (org["full_name"], org["color"], row[0]),
                )
            else:
                # Check by user_id
                async with db.execute(
                    "SELECT user_id FROM users WHERE user_id = ?",
                    (org["user_id"],),
                ) as cursor:
                    row_id = await cursor.fetchone()

                if row_id:
                    await db.execute(
                        "UPDATE users SET full_name = ?, username = ?, color = ? WHERE user_id = ?",
                        (org["full_name"], org["username"], org["color"], org["user_id"]),
                    )
                else:
                    await db.execute(
                        """
                        INSERT INTO users (user_id, full_name, username, color)
                        VALUES (?, ?, ?, ?)
                        """,
                        (org["user_id"], org["full_name"], org["username"], org["color"]),
                    )

        await db.commit()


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
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS tracks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                user_name TEXT NOT NULL,
                username TEXT NOT NULL,
                track_text TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        await db.execute("CREATE INDEX IF NOT EXISTS idx_tracks_status ON tracks(status);")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_tracks_user_id ON tracks(user_id);")

        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS game_scores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                score INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        await db.execute("CREATE INDEX IF NOT EXISTS idx_game_scores_user ON game_scores(user_id);")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_game_scores_score ON game_scores(score DESC);")
        await db.commit()

    # Automatically ensure organizers are in the list
    await seed_organizers()

    # Migration: replace any remaining purple color with brown
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            UPDATE users 
            SET color = 'Коричневый 🟤' 
            WHERE (color LIKE '%фиолет%' OR color LIKE '%purple%' OR color LIKE '%🟣%')
              AND LOWER(REPLACE(username, '@', '')) != 'babushkn228'
            """
        )
        await db.commit()


async def get_user(user_id: int, username: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Retrieves a user by their Telegram user ID, or links if pre-seeded by username."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT user_id, full_name, username, color, created_at FROM users WHERE user_id = ?",
            (user_id,),
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                return dict(row)

        if username:
            cleaned = username.strip().lstrip("@").lower()
            async with db.execute(
                "SELECT user_id, full_name, username, color, created_at FROM users WHERE LOWER(REPLACE(username, '@', '')) = ?",
                (cleaned,),
            ) as cursor:
                row = await cursor.fetchone()
                if row:
                    user_dict = dict(row)
                    old_id = user_dict["user_id"]
                    if old_id != user_id:
                        await db.execute(
                            "UPDATE users SET user_id = ?, username = ? WHERE user_id = ?",
                            (user_id, f"@{cleaned}", old_id),
                        )
                        await db.commit()
                        user_dict["user_id"] = user_id
                        user_dict["username"] = f"@{cleaned}"
                    return user_dict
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


# ==========================================
# Track & Music Queue Database Operations
# ==========================================


async def add_track(user_id: int, user_name: str, username: str, track_text: str) -> int:
    """Inserts a new song request and returns its track ID."""
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            """
            INSERT INTO tracks (user_id, user_name, username, track_text)
            VALUES (?, ?, ?, ?)
            """,
            (user_id, user_name, username, track_text),
        )
        await db.commit()
        return cursor.lastrowid


async def get_active_tracks() -> List[Dict[str, Any]]:
    """Retrieves all pending track requests ordered chronologically."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT id, user_id, user_name, username, track_text, status, created_at
            FROM tracks
            WHERE status = 'pending'
            ORDER BY created_at ASC
            """
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]


async def get_user_tracks(user_id: int) -> List[Dict[str, Any]]:
    """Retrieves all tracks ordered by a specific user."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT id, track_text, status, created_at
            FROM tracks
            WHERE user_id = ?
            ORDER BY created_at DESC
            """,
            (user_id,),
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]


async def get_track_by_id(track_id: int) -> Optional[Dict[str, Any]]:
    """Retrieves a single track by its ID."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT id, user_id, user_name, username, track_text, status, created_at FROM tracks WHERE id = ?",
            (track_id,),
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                return dict(row)
            return None


async def set_track_status(track_id: int, status: str) -> Optional[Dict[str, Any]]:
    """Updates status of a track (e.g. 'played' or 'skipped') and returns the updated track."""
    track = await get_track_by_id(track_id)
    if not track:
        return None

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE tracks SET status = ? WHERE id = ?",
            (status, track_id),
        )
        await db.commit()

    track["status"] = status
    return track


async def clear_all_pending_tracks() -> int:
    """Marks all pending tracks as skipped/archived, returning count of cleared tracks."""
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "UPDATE tracks SET status = 'skipped' WHERE status = 'pending'"
        )
        await db.commit()
        return cursor.rowcount


async def get_tracks_stats() -> Dict[str, int]:
    """Returns total, pending, and played count for music stats."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM tracks WHERE status = 'pending'") as cur:
            pending_count = (await cur.fetchone())[0]

        async with db.execute("SELECT COUNT(*) FROM tracks WHERE status = 'played'") as cur:
            played_count = (await cur.fetchone())[0]

        async with db.execute("SELECT COUNT(*) FROM tracks") as cur:
            total_count = (await cur.fetchone())[0]

        return {
            "pending": pending_count,
            "played": played_count,
            "total": total_count,
        }


# ==========================================
# Flappy Pikmi Game Score Methods
# ==========================================


async def save_game_score(user_id: int, score: int) -> Dict[str, Any]:
    """Saves a player's game score and determines if it is a new high score."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT MAX(score) FROM game_scores WHERE user_id = ?",
            (user_id,),
        ) as cursor:
            row = await cursor.fetchone()
            old_best = row[0] if (row and row[0] is not None) else 0

        is_new_best = score > old_best or old_best == 0
        new_best = max(score, old_best)

        await db.execute(
            "INSERT INTO game_scores (user_id, score) VALUES (?, ?)",
            (user_id, score),
        )
        await db.commit()

        # Get player's rank among all registered players by their highest score
        async with db.execute(
            """
            SELECT COUNT(*) + 1 FROM (
                SELECT user_id, MAX(score) as best FROM game_scores GROUP BY user_id
            ) WHERE best > ?
            """,
            (new_best,),
        ) as cursor:
            rank = (await cursor.fetchone())[0]

        return {
            "score": score,
            "old_best": old_best,
            "new_best": new_best,
            "is_new_best": is_new_best,
            "rank": rank,
        }


async def get_user_high_score(user_id: int) -> int:
    """Returns the user's highest score, or 0 if none."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT MAX(score) FROM game_scores WHERE user_id = ?",
            (user_id,),
        ) as cursor:
            row = await cursor.fetchone()
            return row[0] if (row and row[0] is not None) else 0


async def get_top_scores(limit: int = 10) -> List[Dict[str, Any]]:
    """Returns top players by their highest score, joined with user details."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT 
                g.user_id,
                COALESCE(u.full_name, 'Гость') as full_name,
                COALESCE(u.username, '') as username,
                COALESCE(u.color, '🟤') as color,
                MAX(g.score) as high_score
            FROM game_scores g
            LEFT JOIN users u ON g.user_id = u.user_id
            GROUP BY g.user_id
            ORDER BY high_score DESC
            LIMIT ?
            """,
            (limit,),
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


def is_organizer(username: Optional[str] = None, user_id: Optional[int] = None) -> bool:
    """Checks if a given user is an organizer by username or numeric user ID."""
    if username and username.strip().lstrip("@").lower() in ORGANIZER_USERNAMES:
        return True
    if user_id:
        for org in ORGANIZERS_DATA:
            if org["user_id"] == user_id:
                return True
    return False


async def get_clan_members(color: str, exclude_user_id: Optional[int] = None) -> List[Dict[str, Any]]:
    """
    Returns all guests belonging to the given color clan.
    Organizers are excluded so they do not appear in guest clan rosters.
    """
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        org_placeholders = ",".join("?" for _ in ORGANIZER_USERNAMES)
        params: List[Any] = [color] + [u.lower() for u in ORGANIZER_USERNAMES]

        query = f"""
            SELECT user_id, full_name, username, color, created_at 
            FROM users 
            WHERE color = ? 
              AND LOWER(REPLACE(username, '@', '')) NOT IN ({org_placeholders})
        """

        if exclude_user_id:
            query += " AND user_id != ?"
            params.append(exclude_user_id)

        query += " ORDER BY created_at ASC"

        async with db.execute(query, tuple(params)) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]



