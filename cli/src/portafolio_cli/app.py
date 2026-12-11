"""Interfaz CLI e interactiva para gestionar el portafolio en MongoDB."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, Optional

import typer
from rich import box
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Confirm, IntPrompt, Prompt
from rich.table import Table

from .config import (
    CONFIG_DIR,
    REPO_ENV_FILE,
    USER_CONFIG_FILE,
    get_configured_editor,
    get_mongo_db,
    save_user_settings,
)
from .db import PortfolioDB
from .editor import (
    CheckItem,
    detect_available_editors,
    edit_text_in_editor,
    parse_post_document,
    serialize_post,
    slugify,
    validate_post_file,
)

console = Console()

CONTEXT_SETTINGS = {"help_option_names": ["--help", "-h", "--h"]}

app = typer.Typer(
    name="portafolio",
    help="Administra el contenido de tu portafolio (profile, about, projects y blog) directo en MongoDB. Usa --h en cualquier comando para ver ayuda y ejemplos.",
    no_args_is_help=False,
    context_settings=CONTEXT_SETTINGS,
)
about_app = typer.Typer(
    help="Ver o editar la sección About (Markdown). Ej: `portafolio about` o `portafolio about set ./about.md`.",
    no_args_is_help=False,
    context_settings=CONTEXT_SETTINGS,
)
post_app = typer.Typer(
    help="Crear, validar, editar, publicar o borrar entradas del blog. Usa `portafolio explain post` para una guía paso a paso.",
    no_args_is_help=False,
    context_settings=CONTEXT_SETTINGS,
)
project_app = typer.Typer(
    help="Listar, agregar, editar o borrar proyectos de tu portafolio.",
    no_args_is_help=False,
    context_settings=CONTEXT_SETTINGS,
)
profile_app = typer.Typer(
    help="Ver o editar datos principales de tu perfil (nombre, rol, email, GitHub, LinkedIn).",
    no_args_is_help=False,
    context_settings=CONTEXT_SETTINGS,
)
config_app = typer.Typer(
    help="Configurar tu editor de texto y conexión a MongoDB.",
    no_args_is_help=False,
    context_settings=CONTEXT_SETTINGS,
)

app.add_typer(about_app, name="about")
app.add_typer(post_app, name="post")
app.add_typer(project_app, name="project")
app.add_typer(profile_app, name="profile")
app.add_typer(config_app, name="config")


def _connect() -> PortfolioDB:
    return PortfolioDB()


def _handle_error(exc: Exception) -> None:
    console.print(Panel(f"[red]{exc}[/red]", title="Error", border_style="red"))


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------
@app.command()
def status() -> None:
    """Muestra un resumen actual de tu perfil, proyectos y entradas del blog en MongoDB.

    Ejemplo: `portafolio status`
    """
    try:
        with _connect() as db:
            profile = db.get_profile()
            projects = db.list_projects()
            posts = db.list_posts()
    except Exception as exc:
        _handle_error(exc)
        raise typer.Exit(1)

    published_count = sum(1 for p in posts if p.get("published", True))
    draft_count = len(posts) - published_count

    summary = (
        f"[bold]{profile.get('name')}[/bold] · [dim]{profile.get('role')}[/dim]\n"
        f"Email: {profile.get('email') or '-'}\n"
        f"GitHub: {profile.get('github') or '-'}\n"
        f"LinkedIn: {profile.get('linkedin') or '-'}\n"
        f"About: {len(profile.get('about_md') or '')} caracteres\n"
        f"Proyectos: [cyan]{len(projects)}[/cyan]\n"
        f"Posts: [green]{published_count} publicados[/green], [yellow]{draft_count} borradores[/yellow]"
    )
    console.print(Panel(summary, title=f"mi portafolio ({get_mongo_db()})", border_style="bright_black"))


@app.command()
def explain(
    topic: Optional[str] = typer.Argument(
        None,
        help="Tema opcional: todo, arquitectura, cli, flujo, about, project, post, config o comandos.",
    ),
) -> None:
    """Explica de forma clara y con ejemplos cómo funciona el sitio y cómo usar cada parte del CLI.

    Ejemplos:
      portafolio explain          (guía completa paso a paso)
      portafolio explain post     (todo sobre crear, validar, editar, publicar y borrar posts)
      portafolio explain about    (cómo editar tu bio y datos de perfil)
      portafolio explain project  (cómo administrar proyectos)
    """
    raw_topic = (topic or "todo").strip().lower()
    aliases = {
        "posts": "post",
        "blog": "post",
        "projects": "project",
        "proyectos": "project",
        "proyecto": "project",
        "profile": "about",
        "perfil": "about",
        "acerca": "about",
        "configuracion": "config",
        "comandos": "comandos",
    }
    selected = aliases.get(raw_topic, raw_topic)
    valid = {
        "todo",
        "arquitectura",
        "cli",
        "flujo",
        "about",
        "project",
        "post",
        "config",
        "comandos",
    }
    if selected not in valid:
        console.print(
            f"[yellow]Tema '{topic}' no reconocido.[/yellow]\n"
            "Temas disponibles: [cyan]todo[/cyan], [cyan]arquitectura[/cyan], [cyan]cli[/cyan], "
            "[cyan]flujo[/cyan], [cyan]about[/cyan], [cyan]project[/cyan], [cyan]post[/cyan], "
            "[cyan]config[/cyan], [cyan]comandos[/cyan]."
        )
        raise typer.Exit(1)

    sections: list[tuple[str, str]] = []

    if selected in {"todo", "arquitectura"}:
        sections.append(
            (
                "1. Cómo funciona tu página (Astro SSR + MongoDB + AWS Amplify)",
                """
Tu página está construida con **Astro** en modo servidor (`output: "server"`), conectada directamente a tu base **MongoDB Atlas** (`mi_portafolio`).

- **Sin esperas ni rebuilds:** cada vez que alguien entra a `/`, `/about`, `/projects` o `/blog`, Astro lee la información actualizada desde MongoDB y la convierte en HTML al momento.
- **Todo lo que cambies con `portafolio` se ve en vivo al instante.**
- **Dónde vive cada cosa en MongoDB (`mi_portafolio`):**
  - `profile` (`_id: "main"`): tu nombre, rol, email, GitHub, LinkedIn y el texto completo de la página **About** (`about_md`).
  - `projects`: tarjetas de proyectos (`title`, `description`, `url`, `image` y `order`).
  - `posts`: artículos del blog (`slug` único para `/blog/<slug>`, `title`, `date`, `description`, `content` y `published`).
""".strip(),
            )
        )

    if selected in {"todo", "cli"}:
        sections.append(
            (
                "2. Cómo funciona el CLI `portafolio` desde cualquier carpeta",
                f"""
- **Comando global:** está instalado en `~/.local/bin/portafolio` usando `uv`, por lo que puedes escribir `portafolio` desde el Escritorio, `/tmp`, tu repo o cualquier otra ruta.
- **Dos formas de usarlo:**
  1. **Menú interactivo:** escribe solo `portafolio` y elige un número del 1 al 9. Ideal si no quieres memorizar comandos.
  2. **Comandos directos:** escribe la acción puntual (ej. `portafolio about`, `portafolio post new`, `portafolio status`).
  3. **Ayuda rápida en cualquier comando:** agrega `--h` (o `-h` / `--help`), por ejemplo:
     - `portafolio --h`
     - `portafolio post --h`
     - `portafolio post check --h`
- **Cómo encuentra tus credenciales (`config.py`):** busca `MONGODB_URI`, `MONGODB_DB` y `PORTAFOLIO_EDITOR` en este orden (el último que exista gana):
  1. `.env` del repositorio (`{REPO_ENV_FILE}`)
  2. Tu configuración global (`{USER_CONFIG_FILE}`, permisos privados `0600`)
  3. `.env` en la carpeta donde estés parado
  4. Variables de entorno activas en tu terminal
""".strip(),
            )
        )

    if selected in {"todo", "flujo", "config"}:
        sections.append(
            (
                "3. Cómo funciona el editor de texto y la configuración (`config`)",
                """
- **Elección automática de editor:** busca `PORTAFOLIO_EDITOR` → `$VISUAL` → `$EDITOR`. La primera vez que edites algo sin tener uno configurado, te mostrará los editores detectados (`code --wait`, `nvim`, `vim`, `nano`) y guardará tu favorito.
- **Cómo cambiarlo cuando quieras:**
  ```sh
  portafolio config show                # ver editor actual, DB y rutas de config
  portafolio config set-editor nvim     # usar Neovim
  portafolio config set-editor nano     # usar Nano (más simple)
  portafolio config set-editor "code --wait"  # usar VS Code
  ```
- **Cómo actualizar credenciales globales (si cambias de compu o mueves el repo):**
  ```sh
  portafolio config set-mongo
  ```
- **Edición segura con archivos temporales:** cuando abres `about` o un `post` para editar, el CLI descarga el texto actual a un archivo `.md` temporal, abre tu editor y espera a que cierres. Si no guardaste cambios, cancela solo; si cambiaste algo, te pide confirmación antes de tocar MongoDB.
""".strip(),
            )
        )

    if selected in {"todo", "about"}:
        sections.append(
            (
                "4. Cómo editar tu About y tu Perfil (`about` / `profile`)",
                """
### Editar la página `/about`
- **Ver cómo se ve hoy:**
  ```sh
  portafolio about show
  ```
- **Editar en tu editor de texto (lo más cómodo):**
  ```sh
  portafolio about
  ```
  Abre el Markdown actual en tu editor. Al guardar y cerrar te pregunta `¿Guardar el nuevo about en MongoDB?` y lo actualiza en `/about`.
- **Subir un archivo `.md` ya escrito:**
  ```sh
  portafolio about set ./mi-about.md
  ```

### Editar datos de contacto e inicio (`/`, footer)
- **Ver los datos actuales:**
  ```sh
  portafolio profile show
  ```
- **Editar nombre, rol, email, GitHub y LinkedIn:**
  ```sh
  portafolio profile
  ```
  Te muestra el valor actual entre corchetes; pulsa `Enter` en cualquier campo que no quieras cambiar o escribe el nuevo valor.
""".strip(),
            )
        )

    if selected in {"todo", "project"}:
        sections.append(
            (
                "5. Cómo administrar tus Proyectos (`project`)",
                """
- **Listar proyectos actuales (en el orden que salen en `/projects`):**
  ```sh
  portafolio project list
  ```
- **Agregar un proyecto nuevo:**
  ```sh
  portafolio project add
  ```
  Te guiará pidiendo: `Título`, `Descripción`, `URL`, `URL de imagen` (si pulsas `Enter`, genera una imagen placeholder automática con el nombre del proyecto) y `Orden` (por defecto `último + 1`).
- **Editar un proyecto (por lista o por título):**
  ```sh
  portafolio project edit           # te muestra la lista para elegir
  portafolio project edit aether    # abre directo el proyecto "aether"
  ```
  Pulsa `Enter` en los campos que quieras conservar intactos.
- **Eliminar un proyecto (con confirmación):**
  ```sh
  portafolio project delete
  portafolio project delete credo
  ```
""".strip(),
            )
        )

    if selected == "post":
        sections.extend(
            [
                (
                    "1. Crear y subir una entrada al blog (`post new` / `post import`)",
                    """
### Opción A — Asistente paso a paso (`portafolio post new`)
1. Ejecuta `portafolio post new` desde cualquier carpeta (o elige la opción **2** en `portafolio`).
2. **Título:** escribe el título visible en `/blog` (ej. `modelos actuariales con python`).
3. **Slug:** el CLI propone automáticamente un slug limpio para la URL (ej. `modelos-actuariales-con-python`). Pulsa `Enter` para aceptarlo o escribe otro (ej. `modelos-actuariales`). Ese será el enlace `/blog/modelos-actuariales`.
4. **Fecha:** propone la fecha de hoy en formato `YYYY-MM-DD` (ej. `2026-12-10`). Los posts en `/blog` se ordenan de la fecha más reciente a la más antigua.
5. **Descripción corta (opcional):** resumen breve del artículo.
6. **Redacción en tu editor:** se abre un archivo temporal `.md` con la plantilla:
   ```markdown
   ---
   date: '2026-12-10'
   description: ''
   published: true
   title: modelos actuariales con python
   ---

   # modelos actuariales con python

   Escribe aquí tu entrada...
   ```
   Escribe tu artículo, guarda el archivo y cierra el editor.
7. **Publicar o guardar como borrador:** el CLI te preguntará `¿Publicar en el sitio ahora?`:
   - `y` (`published: true`): queda visible de inmediato en `/blog` y `/blog/<slug>`.
   - `n` (`published: false`): se guarda en MongoDB como **borrador oculto** (no aparece en la web, pero sí en `portafolio post list`).

### Opción B — Validar y subir directo desde un archivo `.md` (`post check` + `post import`)
Si ya escribiste tu artículo en VS Code o cualquier editor:
1. Valida primero que el frontmatter y Markdown estén correctos:
   ```sh
   portafolio post check ./mi-articulo.md
   ```
2. Súbelo en un solo comando:
   ```sh
   portafolio post import ./mi-articulo.md
   ```
- Usa el nombre del archivo como slug (`mi-articulo`), o personalízalo con `--slug`:
  ```sh
  portafolio post import ./notas.md --slug modelos-actuariales --draft
  ```
- Con `--draft` lo sube oculto (`published: false`) para revisarlo antes de publicarlo.

### Ejemplo de archivo `.md` listo para `post import`
```markdown
---
title: "introducción a cadenas de markov"
date: "2026-12-10"
description: "notas prácticas en python"
published: true
---

# cadenas de markov

Contenido en **markdown** con listas, bloques de código y enlaces.
```
""".strip(),
                ),
                (
                    "2. Editar una entrada existente (`portafolio post edit`)",
                    """
1. **Ver tus posts disponibles (opcional):**
   ```sh
   portafolio post list
   ```
   Muestra `#`, `Estado` (`publicado` o `borrador`), `Fecha`, `Título` y `Slug`.
2. **Abrir el post para editar:**
   - Eligiéndolo de una lista interactiva:
     ```sh
     portafolio post edit
     ```
     *(También puedes usar la opción **3** del menú `portafolio` y escribir el número o slug).*
   - O pasando el slug directamente:
     ```sh
     portafolio post edit inicio
     ```
3. **Qué puedes modificar dentro del editor:**
   El CLI descarga el documento desde MongoDB y lo abre con su frontmatter YAML arriba y el Markdown abajo. En una sola sesión puedes cambiar:
   - `title`: nuevo título.
   - `date`: cambiar la fecha (por ejemplo para reordenarlo).
   - `description`: actualizar el resumen.
   - `published`: cambiar `true` ↔ `false`.
   - El cuerpo completo en Markdown.
4. **Guardar y confirmar:**
   Al guardar y cerrar el editor, el CLI detecta automáticamente si modificaste algo:
   - Si no hubo cambios, imprime `Sin cambios en el post.` y no toca MongoDB.
   - Si hubo cambios, pide confirmación (`¿Guardar cambios en 'inicio'? [Y/n]`) y actualiza el documento en MongoDB al instante.
5. **Reemplazar el contenido desde un archivo local (sin abrir editor):**
   ```sh
   portafolio post edit inicio --file ./inicio-corregido.md
   ```
""".strip(),
                ),
                (
                    "3. Publicar y ocultar borradores (`post publish` / `post unpublish`)",
                    """
En Astro (`src/lib/mongodb.ts`), las rutas `/blog` y `/blog/[slug]` solo muestran documentos donde `published` no sea `false`. Eso te permite tener borradores guardados en MongoDB sin que sean públicos.

- **Publicar un borrador:**
  ```sh
  portafolio post publish modelos-actuariales
  ```
  *(Cambia `published` a `true` en MongoDB; desde ese segundo aparece en `/blog` y `/blog/modelos-actuariales`).*

- **Ocultar temporalmente un post publicado (sin borrarlo):**
  ```sh
  portafolio post unpublish inicio
  ```
  *(Cambia `published` a `false`; desaparece de `/blog` y `/blog/inicio` devolverá `404`, pero sigues viéndolo en `portafolio post list` y puedes volver a publicarlo cuando quieras).*

- **Modo selector:** si omites el slug (`portafolio post publish` o `portafolio post unpublish`, o opción **4** del menú `portafolio`), te muestra la tabla para elegir por número.
""".strip(),
                ),
                (
                    "4. Eliminar una entrada (`portafolio post delete`)",
                    """
> **Tip:** si solo quieres retirar un post de la vista pública pero conservar el texto por si lo usas luego, usa `portafolio post unpublish <slug>` en lugar de borrarlo.

1. **Con slug directo:**
   ```sh
   portafolio post delete mi-borrador
   ```
2. **Eligiendo de la lista:**
   ```sh
   portafolio post delete
   ```
   Te mostrará la tabla numerada de posts para que elijas cuál borrar.
3. **Confirmación de seguridad:**
   El CLI siempre pregunta:
   `¿Eliminar permanentemente '<título>' (<slug>)? [y/N]`
   Por defecto responde **No (`N`)**, así que debes escribir `y` explícitamente para confirmar el borrado en la colección `posts`.

### Ejemplo completo de flujo típico
```sh
# 1. Validar que el archivo está bien formado
portafolio post check ./primer-borrador.md --slug cadenas-markov

# 2. Subir como borrador
portafolio post import ./primer-borrador.md --slug cadenas-markov --draft

# 3. Verificar en la lista que aparece como [borrador]
portafolio post list

# 4. Pulir título o contenido antes de lanzar
portafolio post edit cadenas-markov

# 5. Publicarlo en vivo en el sitio
portafolio post publish cadenas-markov
```
""".strip(),
                ),
            ]
        )

    if selected == "todo":
        sections.append(
            (
                "6. Cómo gestionar entradas del Blog (`post`) — Resumen con ejemplo",
                """
1. **Ver tus entradas actuales (publicadas y borradores):**
   ```sh
   portafolio post list
   ```
2. **Crear un post desde cero con asistente:**
   ```sh
   portafolio post new
   ```
   Te pide título, sugiere el `slug` (ej. `/blog/mi-post`) y la fecha de hoy, abre tu editor y al cerrar te pregunta si lo publicas ya o lo guardas como borrador.
3. **Subir un archivo `.md` que ya escribiste:**
   ```sh
   portafolio post check ./mi-post.md           # valida frontmatter, fecha y colisiones
   portafolio post import ./mi-post.md --draft  # súbelo primero como borrador
   portafolio post publish mi-post              # publícalo cuando esté listo
   ```
4. **Editar, ocultar o borrar un post existente:**
   ```sh
   portafolio post edit [slug]       # abre frontmatter + Markdown en tu editor
   portafolio post unpublish <slug>  # ocúltalo sin borrarlo
   portafolio post delete <slug>     # bórralo definitivamente (pide confirmación)
   ```

> Para ver todos los pasos detallados de frontmatter y ejemplos completos del blog, ejecuta: **`portafolio explain post`**
""".strip(),
            )
        )

    if selected in {"todo", "comandos"}:
        sections.append(
            (
                "7. Referencia rápida de todos los comandos (y bandera `--h`)",
                """
Agrega **`--h`** a cualquier comando para ver sus opciones, argumentos y ejemplos (ej. `portafolio post check --h`).

- `portafolio` *(sin argumentos)*: abre el menú interactivo paso a paso.
- `portafolio status`: resumen general de perfil, proyectos y posts.
- `portafolio about` | `about show` | `about set <archivo.md>`: ver o actualizar tu sección About.
- `portafolio profile` | `profile show`: consultar o editar nombre, rol, email, GitHub y LinkedIn.
- `portafolio project list` | `add` | `edit [título]` | `delete [título]`: administrar proyectos.
- `portafolio post list` | `new [-f archivo.md]` | `edit [slug]`: listar, crear o editar posts.
- `portafolio post check <archivo.md>` | `import <archivo.md>`: validar y subir un `.md` directo.
- `portafolio post publish <slug>` | `unpublish <slug>` | `delete <slug>`: publicar, ocultar o borrar posts.
- `portafolio config show` | `set-editor` | `set-mongo`: configurar editor y credenciales globales.
- `portafolio explain [tema]`: muestra guías detalladas (`todo`, `arquitectura`, `cli`, `flujo`, `about`, `project`, `post`, `config`, `comandos`).
""".strip(),
            )
        )

    for title, body in sections:
        console.print(Panel(Markdown(body), title=title, border_style="bright_black"))


# ---------------------------------------------------------------------------
# About
# ---------------------------------------------------------------------------
@about_app.callback(invoke_without_command=True)
def about_default(ctx: typer.Context) -> None:
    """Por defecto abre el editor para modificar el About."""
    if ctx.invoked_subcommand is None:
        about_edit()


@about_app.command("show")
def about_show() -> None:
    """Muestra el contenido actual de About renderizado en la terminal.

    Ejemplo: `portafolio about show`
    """
    try:
        with _connect() as db:
            profile = db.get_profile()
        console.print(Panel(Markdown(profile.get("about_md") or "_vacío_"), title="about.md", border_style="bright_black"))
    except Exception as exc:
        _handle_error(exc)
        raise typer.Exit(1)


@about_app.command("edit")
def about_edit() -> None:
    """Abre el About actual en tu editor de texto y guarda los cambios en MongoDB.

    Descarga `about_md`, abre tu editor configurado y solo sube cambios si confirmas al cerrar.
    Ejemplo: `portafolio about` o `portafolio about edit`
    """
    try:
        with _connect() as db:
            profile = db.get_profile()
            current_md = profile.get("about_md", "")
            new_md, changed = edit_text_in_editor(
                current_md, console, suffix=".md", prefix="portafolio-about-"
            )
            if not changed:
                console.print("[dim]Sin cambios en about.[/dim]")
                return
            if Confirm.ask("¿Guardar el nuevo about en MongoDB?", default=True):
                db.update_profile({"about_md": new_md.rstrip() + "\n"})
                console.print("[green]About actualizado correctamente.[/green]")
            else:
                console.print("[yellow]Cambios descartados.[/yellow]")
    except Exception as exc:
        _handle_error(exc)
        raise typer.Exit(1)


@about_app.command("set")
def about_set(
    file: Path = typer.Argument(..., exists=True, readable=True, help="Archivo Markdown local."),
) -> None:
    """Reemplaza el About usando directamente un archivo .md local sin abrir editor.

    Ejemplo: `portafolio about set ./about.md`
    """
    try:
        content = file.read_text(encoding="utf-8")
        with _connect() as db:
            db.update_profile({"about_md": content})
        console.print(f"[green]About actualizado desde[/green] {file}")
    except Exception as exc:
        _handle_error(exc)
        raise typer.Exit(1)


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------
@profile_app.callback(invoke_without_command=True)
def profile_default(ctx: typer.Context) -> None:
    """Por defecto edita los campos principales del perfil."""
    if ctx.invoked_subcommand is None:
        profile_edit()


@profile_app.command("show")
def profile_show() -> None:
    """Muestra los datos del perfil (nombre, rol, email, GitHub y LinkedIn).

    Ejemplo: `portafolio profile show`
    """
    try:
        with _connect() as db:
            p = db.get_profile()
        table = Table(title="Perfil", box=box.SIMPLE)
        table.add_column("Campo", style="cyan")
        table.add_column("Valor")
        for key in ("name", "role", "email", "github", "linkedin"):
            table.add_row(key, str(p.get(key) or ""))
        console.print(table)
    except Exception as exc:
        _handle_error(exc)
        raise typer.Exit(1)


@profile_app.command("edit")
def profile_edit() -> None:
    """Edita interactivamente nombre, rol, email, GitHub y LinkedIn (Enter conserva el actual).

    Ejemplo: `portafolio profile` o `portafolio profile edit`
    """
    try:
        with _connect() as db:
            p = db.get_profile()
            console.print("[dim]Presiona Enter para conservar el valor actual.[/dim]\n")
            updates = {
                "name": Prompt.ask("Nombre", default=str(p.get("name") or "")),
                "role": Prompt.ask("Rol", default=str(p.get("role") or "")),
                "email": Prompt.ask("Email", default=str(p.get("email") or "")),
                "github": Prompt.ask("GitHub URL", default=str(p.get("github") or "")),
                "linkedin": Prompt.ask("LinkedIn URL", default=str(p.get("linkedin") or "")),
            }
            db.update_profile(updates)
        console.print("[green]Perfil actualizado.[/green]")
    except Exception as exc:
        _handle_error(exc)
        raise typer.Exit(1)


# ---------------------------------------------------------------------------
# Blog posts
# ---------------------------------------------------------------------------
def _print_posts_table(posts: list[dict[str, Any]]) -> None:
    table = Table(title="Entradas del blog", box=box.SIMPLE)
    table.add_column("#", style="dim", width=3)
    table.add_column("Estado", width=11)
    table.add_column("Fecha", style="cyan", width=12)
    table.add_column("Título", style="bold")
    table.add_column("Slug", style="dim")

    for idx, post in enumerate(posts, start=1):
        is_pub = post.get("published", True)
        badge = "[green]publicado[/green]" if is_pub else "[yellow]borrador[/yellow]"
        table.add_row(
            str(idx),
            badge,
            str(post.get("date") or ""),
            str(post.get("title") or ""),
            str(post.get("slug") or ""),
        )
    console.print(table)


def _select_post_slug(posts: list[dict[str, Any]]) -> str | None:
    if not posts:
        console.print("[yellow]No hay posts en la base de datos todavía.[/yellow]")
        return None
    _print_posts_table(posts)
    choice = Prompt.ask("Elige el número o slug del post (Enter para cancelar)", default="").strip()
    if not choice:
        return None
    if choice.isdigit():
        idx = int(choice) - 1
        if 0 <= idx < len(posts):
            return posts[idx]["slug"]
        console.print("[red]Número fuera de rango.[/red]")
        return None
    return choice


@post_app.callback(invoke_without_command=True)
def post_default(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is None:
        post_list()


@post_app.command("list")
def post_list() -> None:
    """Lista todas las entradas del blog (publicadas y borradores) ordenadas por fecha.

    Ejemplo: `portafolio post` o `portafolio post list`
    """
    try:
        with _connect() as db:
            posts = db.list_posts()
        if not posts:
            console.print("[dim]No hay posts todavía. Crea uno con `portafolio post new`.[/dim]")
            return
        _print_posts_table(posts)
    except Exception as exc:
        _handle_error(exc)
        raise typer.Exit(1)


@post_app.command("new")
def post_new(
    from_file: Optional[Path] = typer.Option(
        None,
        "--file",
        "-f",
        exists=True,
        readable=True,
        help="Importar contenido inicial desde un archivo .md local.",
    ),
) -> None:
    """Crea una nueva entrada del blog guiado paso a paso y la sube a MongoDB.

    Pide título, genera el slug, propone la fecha de hoy, abre tu editor y permite publicar o dejar como borrador.
    Ejemplo: `portafolio post new` o `portafolio post new -f ./borrador.md`
    """
    try:
        with _connect() as db:
            title = Prompt.ask("Título del post").strip()
            if not title:
                console.print("[yellow]Cancelado: el título no puede estar vacío.[/yellow]")
                return

            suggested_slug = slugify(title)
            slug = slugify(Prompt.ask("Slug (URL /blog/<slug>)", default=suggested_slug))
            if db.get_post(slug):
                console.print(f"[red]Ya existe un post con el slug '{slug}'. Usa `portafolio post edit {slug}`.[/red]")
                return

            post_date = Prompt.ask("Fecha (YYYY-MM-DD)", default=date.today().isoformat()).strip()
            description = Prompt.ask("Descripción corta (opcional)", default="").strip()

            if from_file:
                raw_source = from_file.read_text(encoding="utf-8")
                if raw_source.lstrip().startswith("---"):
                    post_data = parse_post_document(raw_source, slug)
                    post_data["slug"] = slug
                    if not post_data.get("description") and description:
                        post_data["description"] = description
                else:
                    post_data = {
                        "slug": slug,
                        "title": title,
                        "date": post_date,
                        "description": description,
                        "content": raw_source.strip(),
                        "published": True,
                    }
            else:
                template = serialize_post(
                    {
                        "title": title,
                        "date": post_date,
                        "description": description,
                        "published": True,
                        "content": f"# {title}\n\nEscribe aquí tu entrada...\n",
                    }
                )
                edited, _ = edit_text_in_editor(
                    template, console, suffix=".md", prefix=f"portafolio-{slug}-"
                )
                post_data = parse_post_document(edited, slug)

            publish_now = Confirm.ask("¿Publicar en el sitio ahora?", default=post_data.get("published", True))
            post_data["published"] = publish_now

            db.upsert_post(None, post_data)
            state_label = "publicado" if publish_now else "guardado como borrador"
            console.print(f"[green]Post {state_label}:[/green] /blog/{post_data['slug']}")
    except Exception as exc:
        _handle_error(exc)
        raise typer.Exit(1)


@post_app.command("edit")
def post_edit(
    slug: Optional[str] = typer.Argument(None, help="Slug del post a editar."),
    from_file: Optional[Path] = typer.Option(
        None,
        "--file",
        "-f",
        exists=True,
        readable=True,
        help="Reemplazar el contenido desde un archivo .md local.",
    ),
) -> None:
    """Edita un post existente (título, fecha, descripción, estado y cuerpo Markdown).

    Si omites `slug`, muestra la lista numerada para elegir. Usa `-f` para reemplazar directo desde un `.md`.
    Ejemplo: `portafolio post edit` o `portafolio post edit inicio`
    """
    try:
        with _connect() as db:
            if not slug:
                posts = db.list_posts()
                slug = _select_post_slug(posts)
                if not slug:
                    return

            existing = db.get_post(slug)
            if not existing:
                console.print(f"[red]No existe ningún post con slug '{slug}'.[/red]")
                raise typer.Exit(1)

            if from_file:
                raw_source = from_file.read_text(encoding="utf-8")
                if raw_source.lstrip().startswith("---"):
                    updated = parse_post_document(raw_source, slug)
                else:
                    updated = {**existing, "content": raw_source.strip()}
            else:
                initial_text = serialize_post(existing)
                edited, changed = edit_text_in_editor(
                    initial_text, console, suffix=".md", prefix=f"portafolio-{slug}-"
                )
                if not changed:
                    console.print("[dim]Sin cambios en el post.[/dim]")
                    return
                updated = parse_post_document(edited, slug)

            if Confirm.ask(f"¿Guardar cambios en '{updated['slug']}'?", default=True):
                db.upsert_post(slug, updated)
                console.print(f"[green]Post actualizado:[/green] /blog/{updated['slug']}")
            else:
                console.print("[yellow]Cambios descartados.[/yellow]")
    except Exception as exc:
        _handle_error(exc)
        raise typer.Exit(1)


@post_app.command("check")
def post_check(
    file: Path = typer.Argument(..., exists=True, readable=True, help="Archivo .md a validar antes de subir."),
    slug: Optional[str] = typer.Option(None, "--slug", "-s", help="Slug personalizado a simular."),
    offline: bool = typer.Option(False, "--offline", help="Omitir verificación de colisión en MongoDB."),
) -> None:
    """Revisa si la estructura de un archivo Markdown está lista para subirse al blog.

    Valida frontmatter YAML (`title`, `date`, `slug`, `published`), cuerpo Markdown, rutas de imágenes y colisión en MongoDB.
    Ejemplo: `portafolio post check ./articulo.md` o `portafolio post check ./articulo.md --offline`
    """
    result = validate_post_file(file, custom_slug=slug)
    checks = list(result.checks)

    if result.preview and not offline:
        try:
            with _connect() as db:
                existing = db.get_post(result.preview["slug"])
            if existing:
                checks.append(
                    CheckItem(
                        "warn",
                        "mongodb",
                        f"Ya existe '/blog/{result.preview['slug']}' (\"{existing.get('title', '')}\"); `post import` lo sobrescribirá.",
                    )
                )
            else:
                checks.append(
                    CheckItem(
                        "ok",
                        "mongodb",
                        f"Slug disponible: creará /blog/{result.preview['slug']}.",
                    )
                )
        except Exception:
            checks.append(
                CheckItem(
                    "warn",
                    "mongodb",
                    "No se pudo consultar MongoDB; validación local completada.",
                )
            )

    table = Table(title=f"Revisión de {file.name}", box=box.SIMPLE)
    table.add_column("Estado", width=8)
    table.add_column("Campo", style="cyan", width=13)
    table.add_column("Detalle")

    badges = {
        "ok": "[green]OK[/green]",
        "warn": "[yellow]AVISO[/yellow]",
        "error": "[red]ERROR[/red]",
    }
    for item in checks:
        table.add_row(badges[item.level], item.field, item.message)

    console.print(table)

    if result.is_ready and result.preview:
        total_warnings = sum(1 for c in checks if c.level == "warn")
        slug_flag = f" --slug {slug}" if slug else ""
        summary = (
            f"[green]Listo para subir[/green] "
            f"({total_warnings} aviso(s), 0 errores)\n\n"
            f"Subir y publicar:\n"
            f"  [cyan]portafolio post import {file}{slug_flag}[/cyan]\n"
            f"Subir como borrador:\n"
            f"  [cyan]portafolio post import {file}{slug_flag} --draft[/cyan]"
        )
        console.print(Panel(summary, border_style="green"))
        return

    example = (
        "---\n"
        'title: "mi nuevo artículo"\n'
        f'date: "{date.today().isoformat()}"\n'
        'description: "resumen breve opcional"\n'
        "published: true\n"
        "---\n\n"
        "# Título\n\n"
        "Contenido en Markdown..."
    )
    console.print(
        Panel(
            f"[red]El archivo tiene {result.error_count} error(es) y aún no está listo para `post import`.[/red]\n\n"
            f"Estructura recomendada:\n\n{example}",
            border_style="red",
        )
    )
    raise typer.Exit(1)


@post_app.command("import")
def post_import(
    file: Path = typer.Argument(..., exists=True, readable=True, help="Archivo .md con o sin frontmatter."),
    slug: Optional[str] = typer.Option(None, "--slug", "-s", help="Slug personalizado (por defecto usa el nombre del archivo)."),
    draft: bool = typer.Option(False, "--draft", help="Subir como borrador (published=false)."),
) -> None:
    """Sube o actualiza un post directamente desde un archivo Markdown.

    Lee frontmatter YAML si existe; usa `--slug` para fijar la URL y `--draft` para subirlo oculto.
    Ejemplo: `portafolio post import ./articulo.md --draft`
    """
    try:
        raw = file.read_text(encoding="utf-8")
        target_slug = slugify(slug or file.stem)
        post_data = parse_post_document(raw, target_slug)
        if draft:
            post_data["published"] = False
        with _connect() as db:
            db.upsert_post(target_slug, post_data)
        console.print(f"[green]Post sincronizado:[/green] /blog/{post_data['slug']}")
    except Exception as exc:
        _handle_error(exc)
        raise typer.Exit(1)


@post_app.command("publish")
def post_publish(slug: Optional[str] = typer.Argument(None, help="Slug del post (opcional; si falta abre selector).")) -> None:
    """Marca un post como publicado (`published: true`) para hacerlo visible en /blog.

    Ejemplo: `portafolio post publish mi-articulo`
    """
    _toggle_post_published(slug, True)


@post_app.command("unpublish")
def post_unpublish(slug: Optional[str] = typer.Argument(None, help="Slug del post (opcional; si falta abre selector).")) -> None:
    """Oculta un post como borrador (`published: false`) sin borrarlo de MongoDB.

    Ejemplo: `portafolio post unpublish inicio`
    """
    _toggle_post_published(slug, False)


def _toggle_post_published(slug: Optional[str], published: bool) -> None:
    try:
        with _connect() as db:
            if not slug:
                slug = _select_post_slug(db.list_posts())
                if not slug:
                    return
            if not db.set_post_published(slug, published):
                console.print(f"[red]No se encontró el post '{slug}'.[/red]")
                raise typer.Exit(1)
        label = "publicado" if published else "ocultado como borrador"
        console.print(f"[green]Post '{slug}' {label}.[/green]")
    except Exception as exc:
        _handle_error(exc)
        raise typer.Exit(1)


@post_app.command("delete")
def post_delete(slug: Optional[str] = typer.Argument(None, help="Slug del post a eliminar (opcional; si falta abre selector).")) -> None:
    """Elimina permanentemente un post de MongoDB previa confirmación.

    Ejemplo: `portafolio post delete mi-borrador`
    """
    try:
        with _connect() as db:
            if not slug:
                slug = _select_post_slug(db.list_posts())
                if not slug:
                    return
            existing = db.get_post(slug)
            if not existing:
                console.print(f"[red]No se encontró el post '{slug}'.[/red]")
                raise typer.Exit(1)
            if Confirm.ask(f"¿Eliminar permanentemente '{existing['title']}' ({slug})?", default=False):
                db.delete_post(slug)
                console.print(f"[green]Post '{slug}' eliminado.[/green]")
            else:
                console.print("[yellow]Operación cancelada.[/yellow]")
    except Exception as exc:
        _handle_error(exc)
        raise typer.Exit(1)


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------
def _print_projects_table(projects: list[dict[str, Any]]) -> None:
    table = Table(title="Proyectos", box=box.SIMPLE)
    table.add_column("#", style="dim", width=3)
    table.add_column("Orden", style="cyan", width=6)
    table.add_column("Título", style="bold")
    table.add_column("Descripción")
    table.add_column("URL", style="dim")
    for idx, proj in enumerate(projects, start=1):
        table.add_row(
            str(idx),
            str(proj.get("order", idx)),
            str(proj.get("title", "")),
            str(proj.get("description", "")),
            str(proj.get("url", "")),
        )
    console.print(table)


def _select_project(projects: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not projects:
        console.print("[yellow]No hay proyectos registrados.[/yellow]")
        return None
    _print_projects_table(projects)
    choice = Prompt.ask("Elige el número o título del proyecto (Enter para cancelar)", default="").strip()
    if not choice:
        return None
    if choice.isdigit():
        idx = int(choice) - 1
        if 0 <= idx < len(projects):
            return projects[idx]
        console.print("[red]Número fuera de rango.[/red]")
        return None
    for proj in projects:
        if proj.get("title", "").lower() == choice.lower():
            return proj
    console.print(f"[red]No se encontró el proyecto '{choice}'.[/red]")
    return None


@project_app.callback(invoke_without_command=True)
def project_default(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is None:
        project_list()


@project_app.command("list")
def project_list() -> None:
    """Lista los proyectos actuales ordenados por su campo `order`.

    Ejemplo: `portafolio project` o `portafolio project list`
    """
    try:
        with _connect() as db:
            projects = db.list_projects()
        if not projects:
            console.print("[dim]No hay proyectos todavía.[/dim]")
            return
        _print_projects_table(projects)
    except Exception as exc:
        _handle_error(exc)
        raise typer.Exit(1)


@project_app.command("add")
def project_add() -> None:
    """Agrega un nuevo proyecto guiado paso a paso (título, descripción, URL, imagen y orden).

    Ejemplo: `portafolio project add`
    """
    try:
        with _connect() as db:
            existing = db.list_projects()
            next_order = max((int(p.get("order", 0)) for p in existing), default=0) + 1

            title = Prompt.ask("Título del proyecto").strip()
            if not title:
                console.print("[yellow]Cancelado: título vacío.[/yellow]")
                return
            description = Prompt.ask("Descripción").strip()
            url = Prompt.ask("URL del repositorio o demo").strip()
            default_img = f"https://dummyimage.com/600x400/111111/dddddd.png&text={title.replace(' ', '+')}"
            image = Prompt.ask("URL de imagen", default=default_img).strip()
            order = IntPrompt.ask("Orden de aparición", default=next_order)

            db.upsert_project(
                None,
                {
                    "title": title,
                    "description": description,
                    "url": url,
                    "image": image,
                    "order": order,
                },
            )
            console.print(f"[green]Proyecto '{title}' guardado.[/green]")
    except Exception as exc:
        _handle_error(exc)
        raise typer.Exit(1)


@project_app.command("edit")
def project_edit(title: Optional[str] = typer.Argument(None, help="Título del proyecto (opcional; si falta abre selector).")) -> None:
    """Edita un proyecto existente (Enter conserva el valor actual de cada campo).

    Ejemplo: `portafolio project edit` o `portafolio project edit aether`
    """
    try:
        with _connect() as db:
            projects = db.list_projects()
            target = (
                next((p for p in projects if p.get("title", "").lower() == title.lower()), None)
                if title
                else _select_project(projects)
            )
            if not target:
                return

            console.print("[dim]Presiona Enter para conservar el valor actual.[/dim]\n")
            orig_title = target["title"]
            new_title = Prompt.ask("Título", default=str(target.get("title", ""))).strip()
            description = Prompt.ask("Descripción", default=str(target.get("description", ""))).strip()
            url = Prompt.ask("URL", default=str(target.get("url", ""))).strip()
            image = Prompt.ask("Imagen URL", default=str(target.get("image", ""))).strip()
            order = IntPrompt.ask("Orden", default=int(target.get("order", 1)))

            db.upsert_project(
                orig_title,
                {
                    "title": new_title,
                    "description": description,
                    "url": url,
                    "image": image,
                    "order": order,
                },
            )
            console.print(f"[green]Proyecto '{new_title}' actualizado.[/green]")
    except Exception as exc:
        _handle_error(exc)
        raise typer.Exit(1)


@project_app.command("delete")
def project_delete(title: Optional[str] = typer.Argument(None, help="Título del proyecto (opcional; si falta abre selector).")) -> None:
    """Elimina un proyecto de MongoDB previa confirmación.

    Ejemplo: `portafolio project delete credo`
    """
    try:
        with _connect() as db:
            projects = db.list_projects()
            target = (
                next((p for p in projects if p.get("title", "").lower() == title.lower()), None)
                if title
                else _select_project(projects)
            )
            if not target:
                return
            if Confirm.ask(f"¿Eliminar el proyecto '{target['title']}'?", default=False):
                db.delete_project(target["title"])
                console.print(f"[green]Proyecto '{target['title']}' eliminado.[/green]")
            else:
                console.print("[yellow]Operación cancelada.[/yellow]")
    except Exception as exc:
        _handle_error(exc)
        raise typer.Exit(1)


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
@config_app.callback(invoke_without_command=True)
def config_default(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is None:
        config_show()


@config_app.command("show")
def config_show() -> None:
    """Muestra la configuración activa del CLI (base de datos, editor y rutas .env).

    Ejemplo: `portafolio config` o `portafolio config show`
    """
    editor = get_configured_editor() or f"(sin fijar; detectados: {', '.join(detect_available_editors()) or 'vi'})"
    info = (
        f"Base de datos: [cyan]{get_mongo_db()}[/cyan]\n"
        f"Editor: [cyan]{editor}[/cyan]\n"
        f"Config global: {USER_CONFIG_FILE} ({'existe' if USER_CONFIG_FILE.is_file() else 'no creada'})\n"
        f"Fallback repo .env: {REPO_ENV_FILE} ({'existe' if REPO_ENV_FILE.is_file() else 'no encontrado'})"
    )
    console.print(Panel(info, title="Configuración portafolio CLI", border_style="bright_black"))


@config_app.command("set-editor")
def config_set_editor(editor: Optional[str] = typer.Argument(None, help="Comando del editor (ej. nvim, nano, 'code --wait').")) -> None:
    """Configura el editor predeterminado para Markdown y lo guarda en ~/.config/portafolio/config.env.

    Ejemplo: `portafolio config set-editor nvim`
    """
    if not editor:
        available = detect_available_editors()
        if available:
            console.print(f"Editores detectados: [cyan]{', '.join(available)}[/cyan]")
        editor = Prompt.ask("Comando del editor", default=available[0] if available else "nano").strip()
    path = save_user_settings({"PORTAFOLIO_EDITOR": editor})
    console.print(f"[green]Editor '{editor}' guardado en[/green] {path}")


@config_app.command("set-mongo")
def config_set_mongo() -> None:
    """Guarda MONGODB_URI y MONGODB_DB en ~/.config/portafolio/config.env (permisos 0600).

    Ejemplo: `portafolio config set-mongo`
    """
    uri = Prompt.ask("MONGODB_URI", password=True).strip()
    db_name = Prompt.ask("MONGODB_DB", default=get_mongo_db()).strip()
    updates = {"MONGODB_DB": db_name}
    if uri:
        updates["MONGODB_URI"] = uri
    path = save_user_settings(updates)
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    console.print(f"[green]Configuración guardada en[/green] {path}")


# ---------------------------------------------------------------------------
# Interactive Menu (when running `portafolio` without arguments)
# ---------------------------------------------------------------------------
def interactive_menu() -> None:
    """Menú interactivo principal."""
    while True:
        console.print()
        console.print(
            Panel(
                "[bold]mi portafolio[/bold] · gestor de contenido\n"
                "[cyan]1[/cyan]. editar about (markdown)\n"
                "[cyan]2[/cyan]. nuevo post del blog\n"
                "[cyan]3[/cyan]. editar post del blog\n"
                "[cyan]4[/cyan]. publicar / ocultar / borrar post\n"
                "[cyan]5[/cyan]. gestionar proyectos\n"
                "[cyan]6[/cyan]. editar perfil (nombre, rol, links)\n"
                "[cyan]7[/cyan]. ver estado actual\n"
                "[cyan]8[/cyan]. configurar editor / conexión\n"
                "[cyan]9[/cyan]. guía detallada (cómo funciona)\n"
                "[cyan]0[/cyan]. salir",
                border_style="bright_black",
            )
        )
        choice = Prompt.ask("Opción", default="0").strip()

        if choice in {"0", "q", "exit"}:
            break
        elif choice == "1":
            _run_safely(about_edit)
        elif choice == "2":
            _run_safely(post_new)
        elif choice == "3":
            _run_safely(post_edit)
        elif choice == "4":
            _post_manage_menu()
        elif choice == "5":
            _project_manage_menu()
        elif choice == "6":
            _run_safely(profile_edit)
        elif choice == "7":
            _run_safely(status)
        elif choice == "8":
            _config_menu()
        elif choice == "9":
            _explain_menu()
        else:
            console.print("[yellow]Opción no válida.[/yellow]")


def _run_safely(fn: Any, *args: Any, **kwargs: Any) -> None:
    try:
        fn(*args, **kwargs)
    except typer.Exit:
        pass


def _post_manage_menu() -> None:
    console.print(
        "\n[bold]Posts del blog[/bold]: "
        "[cyan]1[/cyan] publicar · [cyan]2[/cyan] ocultar (borrador) · [cyan]3[/cyan] borrar · [cyan]0[/cyan] volver"
    )
    action = Prompt.ask("Acción", default="0").strip()
    if action == "1":
        _run_safely(post_publish)
    elif action == "2":
        _run_safely(post_unpublish)
    elif action == "3":
        _run_safely(post_delete)


def _project_manage_menu() -> None:
    _run_safely(project_list)
    console.print(
        "[bold]Proyectos[/bold]: "
        "[cyan]1[/cyan] agregar · [cyan]2[/cyan] editar · [cyan]3[/cyan] borrar · [cyan]0[/cyan] volver"
    )
    action = Prompt.ask("Acción", default="0").strip()
    if action == "1":
        _run_safely(project_add)
    elif action == "2":
        _run_safely(project_edit)
    elif action == "3":
        _run_safely(project_delete)


def _config_menu() -> None:
    _run_safely(config_show)
    console.print("[cyan]1[/cyan] cambiar editor · [cyan]2[/cyan] configurar MongoDB · [cyan]0[/cyan] volver")
    action = Prompt.ask("Acción", default="0").strip()
    if action == "1":
        _run_safely(config_set_editor)
    elif action == "2":
        _run_safely(config_set_mongo)


def _explain_menu() -> None:
    console.print(
        "\n[bold]Guía de aprendizaje[/bold]: "
        "[cyan]1[/cyan] todo · [cyan]2[/cyan] blog (post) · [cyan]3[/cyan] about y perfil · "
        "[cyan]4[/cyan] proyectos · [cyan]5[/cyan] arquitectura y CLI · [cyan]6[/cyan] comandos · [cyan]0[/cyan] volver"
    )
    action = Prompt.ask("Tema", default="1").strip()
    topic_map = {
        "1": "todo",
        "2": "post",
        "3": "about",
        "4": "project",
        "5": "cli",
        "6": "comandos",
    }
    if action == "0":
        return
    selected = topic_map.get(action, action)
    _run_safely(explain, selected)


@app.callback(invoke_without_command=True)
def root(ctx: typer.Context) -> None:
    """Ejecuta el menú interactivo si no se pasa ningún subcomando."""
    if ctx.invoked_subcommand is None:
        interactive_menu()


def main() -> None:
    try:
        app()
    except KeyboardInterrupt:
        console.print("\n[dim]Saliendo.[/dim]")
