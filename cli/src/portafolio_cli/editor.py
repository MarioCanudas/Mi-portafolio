"""Utilidades de edición de Markdown, frontmatter y slugs."""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import tempfile
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import frontmatter
import yaml
from rich.console import Console
from rich.prompt import Prompt

from .config import get_configured_editor, save_user_settings


def slugify(text: str) -> str:
    """Convierte un título en un slug limpio apto para URL."""
    normalized = unicodedata.normalize("NFKD", text)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")
    return slug or "post"


def detect_available_editors() -> list[str]:
    candidates = []
    if shutil.which("code"):
        candidates.append("code --wait")
    for cmd in ("nvim", "vim", "nano"):
        if shutil.which(cmd):
            candidates.append(cmd)
    return candidates


def resolve_editor(console: Console) -> str:
    """Determina el editor preferido o pregunta una sola vez y lo guarda."""
    configured = get_configured_editor()
    if configured:
        return configured

    available = detect_available_editors()
    if not available:
        return "vi"

    console.print("\n[bold]Elige tu editor predeterminado para Markdown[/bold] (se guardará en ~/.config/portafolio/config.env):")
    for idx, cmd in enumerate(available, start=1):
        console.print(f"  [cyan]{idx}[/cyan]. {cmd}")
    console.print("  [cyan]o[/cyan]. escribir comando personalizado (ej. zed --wait)")

    choice = Prompt.ask("Editor", default="1").strip()
    if choice.lower() == "o":
        chosen = Prompt.ask("Comando del editor").strip() or available[0]
    elif choice.isdigit() and 1 <= int(choice) <= len(available):
        chosen = available[int(choice) - 1]
    else:
        chosen = choice or available[0]

    save_user_settings({"PORTAFOLIO_EDITOR": chosen})
    console.print(f"[green]Editor guardado:[/green] {chosen}\n")
    return chosen


def edit_text_in_editor(
    initial_text: str,
    console: Console,
    suffix: str = ".md",
    prefix: str = "portafolio-",
) -> tuple[str, bool]:
    """Abre un archivo temporal en el editor y retorna (nuevo_texto, hubo_cambios)."""
    editor_cmd = resolve_editor(console)
    fd, tmp_path = tempfile.mkstemp(prefix=prefix, suffix=suffix)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(initial_text)

        cmd = shlex.split(editor_cmd) + [tmp_path]
        result = subprocess.run(cmd, check=False)
        if result.returncode != 0:
            raise RuntimeError(
                f"El editor '{editor_cmd}' terminó con código {result.returncode}."
            )

        with open(tmp_path, "r", encoding="utf-8") as f:
            new_text = f.read()

        return new_text, new_text != initial_text
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)


def serialize_post(post: dict[str, Any]) -> str:
    """Serializa un post como Markdown con frontmatter YAML editable."""
    metadata = {
        "title": post.get("title", ""),
        "date": post.get("date", date.today().isoformat()),
        "description": post.get("description", ""),
        "published": bool(post.get("published", True)),
    }
    fm_post = frontmatter.Post(post.get("content", ""), **metadata)
    return frontmatter.dumps(fm_post) + "\n"


def parse_post_document(raw_text: str, fallback_slug: str) -> dict[str, Any]:
    """Parsea Markdown con frontmatter YAML a un diccionario listo para MongoDB."""
    parsed = frontmatter.loads(raw_text)
    meta = parsed.metadata or {}

    title = str(meta.get("title") or fallback_slug).strip()
    raw_slug = meta.get("slug")
    slug = slugify(str(raw_slug)) if raw_slug else fallback_slug
    post_date = str(meta.get("date") or date.today().isoformat()).strip()
    description = str(meta.get("description") or "").strip()

    pub_val = meta.get("published", True)
    if isinstance(pub_val, str):
        published = pub_val.strip().lower() not in {"false", "0", "no", "off"}
    else:
        published = bool(pub_val)

    return {
        "slug": slug,
        "title": title,
        "date": post_date,
        "description": description,
        "content": parsed.content.strip(),
        "published": published,
    }


ALLOWED_FRONTMATTER_KEYS = {"title", "date", "slug", "description", "published"}


@dataclass
class CheckItem:
    level: str  # "ok" | "warn" | "error"
    field: str
    message: str


@dataclass
class PostCheckResult:
    checks: list[CheckItem]
    preview: dict[str, Any] | None

    @property
    def error_count(self) -> int:
        return sum(1 for c in self.checks if c.level == "error")

    @property
    def warning_count(self) -> int:
        return sum(1 for c in self.checks if c.level == "warn")

    @property
    def is_ready(self) -> bool:
        return self.error_count == 0


def validate_post_file(file: Path, custom_slug: str | None = None) -> PostCheckResult:
    """Valida estructura, frontmatter y contenido Markdown de un archivo de blog."""
    checks: list[CheckItem] = []

    if file.suffix.lower() not in {".md", ".markdown"}:
        checks.append(
            CheckItem(
                "warn",
                "archivo",
                f"Extensión '{file.suffix or '(sin extensión)'}'; se recomienda .md o .markdown.",
            )
        )
    else:
        checks.append(CheckItem("ok", "archivo", f"Extensión válida ({file.suffix})."))

    try:
        raw = file.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        checks.append(CheckItem("error", "codificación", f"No se pudo leer como UTF-8: {exc}"))
        return PostCheckResult(checks=checks, preview=None)

    if not raw.strip():
        checks.append(CheckItem("error", "archivo", "El archivo está vacío."))
        return PostCheckResult(checks=checks, preview=None)

    stripped = raw.lstrip()
    has_frontmatter_block = bool(
        re.match(r"^---\r?\n[\s\S]*?\r?\n---(?:\r?\n|$)", stripped)
    )
    if not has_frontmatter_block:
        checks.append(
            CheckItem(
                "error",
                "frontmatter",
                "Falta bloque frontmatter YAML (`--- ... ---`) al inicio del archivo.",
            )
        )

    try:
        parsed = frontmatter.loads(raw)
    except yaml.YAMLError as exc:
        checks.append(CheckItem("error", "frontmatter", f"Error de sintaxis YAML: {exc}"))
        return PostCheckResult(checks=checks, preview=None)

    meta: dict[str, Any] = dict(parsed.metadata or {})
    if has_frontmatter_block:
        checks.append(CheckItem("ok", "frontmatter", "Bloque YAML válido."))

    # Unknown frontmatter keys
    unknown_keys = sorted(set(meta.keys()) - ALLOWED_FRONTMATTER_KEYS)
    if unknown_keys:
        checks.append(
            CheckItem(
                "warn",
                "metadatos",
                f"Campos no reconocidos en frontmatter (se ignorarán): {', '.join(unknown_keys)}.",
            )
        )

    # title
    raw_title = meta.get("title")
    title = str(raw_title).strip() if raw_title is not None else ""
    if not title:
        checks.append(CheckItem("error", "title", "Falta `title` en el frontmatter."))
    else:
        checks.append(CheckItem("ok", "title", f'"{title}"'))

    # date
    raw_date = meta.get("date")
    date_str = ""
    if isinstance(raw_date, (date, datetime)):
        date_str = raw_date.date().isoformat() if isinstance(raw_date, datetime) else raw_date.isoformat()
        checks.append(CheckItem("ok", "date", date_str))
    elif raw_date is not None and str(raw_date).strip():
        candidate = str(raw_date).strip()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", candidate):
            try:
                date.fromisoformat(candidate)
                date_str = candidate
                checks.append(CheckItem("ok", "date", date_str))
            except ValueError:
                checks.append(
                    CheckItem("error", "date", f"Fecha calendario inválida: '{candidate}'.")
                )
        else:
            checks.append(
                CheckItem(
                    "error",
                    "date",
                    f"Formato inválido '{candidate}'. Usa YYYY-MM-DD (ej. 2026-12-10).",
                )
            )
    else:
        checks.append(
            CheckItem("error", "date", 'Falta `date` en formato YYYY-MM-DD (ej. date: "2026-12-10").')
        )

    # slug
    if custom_slug:
        normalized_slug = slugify(custom_slug)
        if custom_slug != normalized_slug:
            checks.append(
                CheckItem(
                    "warn",
                    "slug",
                    f"--slug '{custom_slug}' se normalizará a '{normalized_slug}'.",
                )
            )
        else:
            checks.append(CheckItem("ok", "slug", f"/blog/{normalized_slug} (desde --slug)"))
    elif meta.get("slug") is not None and str(meta.get("slug")).strip():
        raw_slug = str(meta["slug"]).strip()
        normalized_slug = slugify(raw_slug)
        if raw_slug != normalized_slug:
            checks.append(
                CheckItem(
                    "warn",
                    "slug",
                    f"El slug '{raw_slug}' se normalizará a '{normalized_slug}'.",
                )
            )
        else:
            checks.append(CheckItem("ok", "slug", f"/blog/{normalized_slug} (desde frontmatter)"))
    else:
        normalized_slug = slugify(file.stem)
        checks.append(
            CheckItem(
                "ok",
                "slug",
                f"/blog/{normalized_slug} (tomado del nombre del archivo)",
            )
        )

    # published
    if "published" not in meta:
        published = True
        checks.append(
            CheckItem(
                "warn",
                "published",
                "No especificado; al importar se publicará (`true`) salvo que uses `--draft`.",
            )
        )
    else:
        pub_val = meta["published"]
        if isinstance(pub_val, bool):
            published = pub_val
            checks.append(
                CheckItem("ok", "published", "true (público)" if published else "false (borrador)")
            )
        elif isinstance(pub_val, str) and pub_val.strip().lower() in {
            "true",
            "false",
            "1",
            "0",
            "yes",
            "no",
            "si",
            "sí",
        }:
            published = pub_val.strip().lower() in {"true", "1", "yes", "si", "sí"}
            checks.append(
                CheckItem("ok", "published", "true (público)" if published else "false (borrador)")
            )
        else:
            published = True
            checks.append(
                CheckItem("error", "published", f"Valor inválido '{pub_val}'. Usa `true` o `false`.")
            )

    # description
    description = str(meta.get("description") or "").strip()
    if description:
        checks.append(CheckItem("ok", "description", f"{len(description)} caracteres"))
    else:
        checks.append(CheckItem("ok", "description", "opcional (vacía)"))

    # body markdown
    body = parsed.content.strip()
    if not body:
        checks.append(CheckItem("error", "contenido", "El cuerpo Markdown está vacío."))
    else:
        line_count = len(body.splitlines())
        checks.append(CheckItem("ok", "contenido", f"{line_count} líneas, {len(body)} caracteres."))

        rel_images = [
            target
            for target in re.findall(r"!\[[^\]]*\]\(([^)\s]+)", body)
            if not target.startswith(("http://", "https://", "/", "data:"))
        ]
        if rel_images:
            checks.append(
                CheckItem(
                    "warn",
                    "imágenes",
                    f"Rutas relativas detectadas ({', '.join(rel_images[:3])}). Usa URLs https:// o rutas /public/.",
                )
            )

    preview = {
        "slug": normalized_slug,
        "title": title or normalized_slug,
        "date": date_str or "(sin fecha válida)",
        "description": description,
        "published": published,
        "content_chars": len(body),
    }
    return PostCheckResult(checks=checks, preview=preview)
