"""User identity MongoDB operations."""

from typing import Any

from pymongo.database import Database


class UserRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def find_active_by_username(
        self,
        username: str,
    ) -> dict[str, Any] | None:
        return self.database.users.find_one({"username": username, "active": True})

    def find_by_username(self, username: str) -> dict[str, Any] | None:
        return self.database.users.find_one({"username": username})
