"""Capa de acceso a MongoDB para Mi-portafolio."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote, unquote

import certifi
from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.database import Database

from .config import get_mongo_db, get_mongo_uri

DEFAULT_PROFILE: dict[str, Any] = {
    "_id": "main",
    "name": "Mario C.",
    "role": "actuary & data dev",
    "email": "",
    "github": "",
    "linkedin": "",
    "about_md": "",
}


def normalize_mongo_uri(raw_uri: str) -> str:
    """Codifica caracteres especiales sin escapar en la contraseña del URI."""
    scheme_end = raw_uri.find("://")
    if scheme_end == -1:
        return raw_uri

    after_scheme = raw_uri[scheme_end + 3 :]
    at_idx = after_scheme.rfind("@")
    if at_idx == -1:
        return raw_uri

    user_info = after_scheme[:at_idx]
    host_and_rest = after_scheme[at_idx + 1 :]
    colon_idx = user_info.find(":")
    if colon_idx == -1:
        return raw_uri

    user = user_info[:colon_idx]
    password = user_info[colon_idx + 1 :]

    has_invalid_percent = bool(re.search(r"%(?![0-9A-Fa-f]{2})", password))
    has_unsafe_chars = bool(re.search(r"[?#/@\s^]", password))
    if not has_invalid_percent and not has_unsafe_chars:
        return raw_uri

    safe_user = quote(unquote(user), safe="")
    safe_pass = quote(password, safe="")
    return f"{raw_uri[: scheme_end + 3]}{safe_user}:{safe_pass}@{host_and_rest}"


class PortfolioDB:
    """Cliente de MongoDB para gestionar profile, projects y posts."""

    def __init__(self, uri: str | None = None, db_name: str | None = None) -> None:
        raw_uri = uri or get_mongo_uri()
        self.db_name = db_name or get_mongo_db()
        normalized = normalize_mongo_uri(raw_uri)
        kwargs: dict[str, Any] = {"serverSelectionTimeoutMS": 8000}
        if normalized.startswith("mongodb+srv://") or "tls=true" in normalized.lower():
            kwargs["tlsCAFile"] = certifi.where()
        self.client: MongoClient[dict[str, Any]] = MongoClient(normalized, **kwargs)
        self.db: Database[dict[str, Any]] = self.client[self.db_name]

    def __enter__(self) -> "PortfolioDB":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self.client.close()

    def ping(self) -> None:
        self.db.command("ping")

    # --- Profile ---
    def get_profile(self) -> dict[str, Any]:
        doc = self.db["profile"].find_one({"_id": "main"})
        if not doc:
            return dict(DEFAULT_PROFILE)
        return {**DEFAULT_PROFILE, **doc}

    def update_profile(self, updates: dict[str, Any]) -> None:
        self.db["profile"].update_one(
            {"_id": "main"},
            {"$set": updates},
            upsert=True,
        )

    # --- Projects ---
    def list_projects(self) -> list[dict[str, Any]]:
        return list(
            self.db["projects"]
            .find({}, {"_id": 0})
            .sort([("order", ASCENDING), ("title", ASCENDING)])
        )

    def upsert_project(self, original_title: str | None, data: dict[str, Any]) -> None:
        clean = {
            "title": data["title"],
            "description": data.get("description", ""),
            "url": data.get("url", ""),
            "image": data.get("image", ""),
            "order": int(data.get("order", 1)),
        }
        if original_title and original_title != clean["title"]:
            existing = self.db["projects"].find_one({"title": clean["title"]})
            if existing:
                raise ValueError(f"Ya existe otro proyecto llamado '{clean['title']}'.")
            res = self.db["projects"].replace_one({"title": original_title}, clean)
            if res.matched_count == 0:
                self.db["projects"].insert_one(clean)
        else:
            self.db["projects"].replace_one(
                {"title": clean["title"]}, clean, upsert=True
            )

    def delete_project(self, title: str) -> bool:
        res = self.db["projects"].delete_one({"title": title})
        return res.deleted_count > 0

    # --- Posts ---
    def list_posts(self) -> list[dict[str, Any]]:
        return list(
            self.db["posts"]
            .find({}, {"_id": 0})
            .sort([("date", DESCENDING), ("title", ASCENDING)])
        )

    def get_post(self, slug: str) -> dict[str, Any] | None:
        return self.db["posts"].find_one({"slug": slug}, {"_id": 0})

    def upsert_post(self, original_slug: str | None, data: dict[str, Any]) -> None:
        clean = {
            "slug": data["slug"],
            "title": data.get("title", data["slug"]),
            "date": str(data.get("date", "")),
            "description": data.get("description", ""),
            "content": data.get("content", ""),
            "published": bool(data.get("published", True)),
        }
        if original_slug and original_slug != clean["slug"]:
            if self.db["posts"].find_one({"slug": clean["slug"]}):
                raise ValueError(f"Ya existe un post con el slug '{clean['slug']}'.")
            res = self.db["posts"].replace_one({"slug": original_slug}, clean)
            if res.matched_count == 0:
                self.db["posts"].insert_one(clean)
        else:
            self.db["posts"].replace_one(
                {"slug": clean["slug"]}, clean, upsert=True
            )

    def set_post_published(self, slug: str, published: bool) -> bool:
        res = self.db["posts"].update_one(
            {"slug": slug},
            {"$set": {"published": published}},
        )
        return res.matched_count > 0

    def delete_post(self, slug: str) -> bool:
        res = self.db["posts"].delete_one({"slug": slug})
        return res.deleted_count > 0
