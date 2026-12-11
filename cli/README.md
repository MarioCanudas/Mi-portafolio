# `portafolio` CLI

Herramienta de línea de comandos en Python (gestionada con `uv`) para administrar en tiempo real todo el contenido de **Mi-portafolio** almacenado en MongoDB Atlas (`mi_portafolio`), desde cualquier directorio de tu computadora.

---

## 1. Cómo funciona la arquitectura general

Tu sitio web y este CLI comparten la misma fuente de verdad en **MongoDB Atlas** (base de datos `mi_portafolio`):

```text
  [ Terminal: portafolio ] ──(PyMongo + TLS/certifi)──▶ [ MongoDB Atlas: mi_portafolio ]
                                                                 ▲
                                                                 │ (Astro SSR en cada request)
  [ Navegador ] ◀──── HTML + CSS (AWS Amplify / Astro) ──────────┘
```

1. **Sitio web (Astro SSR):** configurado en `astro.config.mjs` con `output: "server"` y el adaptador `astro-aws-amplify`. Cada visita consulta las colecciones de MongoDB mediante `src/lib/mongodb.ts` y renderiza el Markdown con `marked`. Por eso cualquier cambio hecho desde el CLI aparece **al instante** sin reconstruir ni redesplegar la app.
2. **Colecciones en `mi_portafolio`:**
   - `profile` (documento `_id: "main"`): `name`, `role`, `email`, `github`, `linkedin`, `about_md`.
   - `projects`: documentos con `title`, `description`, `url`, `image`, `order`.
   - `posts`: documentos con `slug` (índice único), `title`, `date` (`YYYY-MM-DD`), `description`, `content` (Markdown) y `published` (`true` visible / `false` borrador).

---

## 2. Cómo funciona el CLI internamente

El paquete vive en `cli/src/portafolio_cli/` y está instalado en modo editable con `uv tool install --editable ./cli`, lo que expone el binario `portafolio` en `~/.local/bin/portafolio` dentro de un entorno virtual aislado.

### Módulos

- **`config.py` — Resolución de configuración y credenciales**
  Para funcionar desde cualquier directorio del sistema, busca `MONGODB_URI`, `MONGODB_DB` y `PORTAFOLIO_EDITOR` en este orden de prioridad (el último gana):
  1. `.env` en la raíz del repositorio (`/Users/macz/dev/Mi-portafolio/.env`) como *fallback* automático.
  2. Configuración global del usuario (`~/.config/portafolio/config.env`, creada con permisos `0600`).
  3. `.env` en el directorio actual (`cwd`).
  4. Variables de entorno activas en la shell (`os.environ`).

- **`db.py` — Cliente MongoDB y operaciones CRUD**
  - `normalize_mongo_uri()`: codifica caracteres especiales en la contraseña (como `#`, `%`, `^`, `?`, `@`) para evitar errores de parseo RFC 3986.
  - Conecta usando `pymongo.MongoClient` con `tlsCAFile=certifi.where()` para validar certificados TLS en macOS de forma confiable.
  - Expone operaciones seguras de lectura, *upsert*, cambio de `slug` (validando colisiones antes de renombrar) y borrado en `profile`, `projects` y `posts`.

- **`editor.py` — Flujo de edición en Markdown**
  - Resuelve tu editor en este orden: `PORTAFOLIO_EDITOR` → `$VISUAL` → `$EDITOR` → selector interactivo la primera vez (`code --wait`, `nvim`, `vim`, `nano`) que guarda tu preferencia en `~/.config/portafolio/config.env`.
  - Crea un archivo temporal `.md`, abre tu editor, espera a que lo cierres y compara si hubo cambios antes de pedir confirmación y subir a MongoDB.
  - Para los posts usa **YAML frontmatter** (`title`, `date`, `description`, `published`) separado del cuerpo Markdown mediante `python-frontmatter`.

- **`app.py` — Interfaz Typer + Rich**
  - Si ejecutas `portafolio` sin subcomandos, abre el **menú interactivo** en bucle.
  - Si pasas un subcomando (`about`, `post`, `project`, `profile`, `status`, `config`, `explain`), ejecuta la acción directa.

---

## 3. Guía de comandos

### Menú interactivo y ayuda
```sh
portafolio                # Menú interactivo completo
portafolio explain        # Guía completa para aprender toda la herramienta
portafolio explain post   # Guía paso a paso con ejemplos para el blog
portafolio status         # Resumen actual desde MongoDB
portafolio --h            # Ayuda rápida (funciona en cualquier comando, ej. `portafolio post check --h`)
```

### Sección About (`about`)
```sh
portafolio about                 # Abre about_md en tu editor y guarda si hay cambios
portafolio about edit            # Equivalente explícito
portafolio about show            # Renderiza el about actual en la terminal
portafolio about set archivo.md  # Sube directamente un archivo Markdown local
```

### Blog (`post`)
```sh
portafolio post list                  # Lista todos los posts (publicados y borradores)
portafolio post new                   # Asistente: título -> slug -> fecha -> editor -> publicar/borrador
portafolio post new -f nota.md        # Crea post partiendo de un archivo .md local
portafolio post edit                  # Muestra tabla para elegir post y lo abre con frontmatter
portafolio post edit mi-slug          # Edita directamente ese post
portafolio post check archivo.md      # Revisa frontmatter, formato y slug antes de subir
portafolio post import archivo.md     # Sube o actualiza un .md directamente (--slug, --draft)
portafolio post publish <slug>        # Marca published = true
portafolio post unpublish <slug>      # Marca published = false (borrador oculto)
portafolio post delete <slug>         # Elimina el post previa confirmación
```

#### Formato esperado al importar un `.md` con frontmatter
```markdown
---
title: "mi nuevo artículo"
date: "2026-12-10"
description: "resumen breve"
published: true
---

# Contenido en Markdown

Texto del artículo...
```

### Proyectos (`project`)
```sh
portafolio project list               # Tabla ordenada por `order`
portafolio project add                # Asistente para agregar proyecto
portafolio project edit [título]      # Edita campos (Enter mantiene el valor actual)
portafolio project delete [título]    # Elimina proyecto previa confirmación
```

### Perfil y configuración (`profile`, `config`)
```sh
portafolio profile                    # Edita name, role, email, github, linkedin
portafolio profile show               # Muestra los campos del perfil
portafolio config show                # Muestra DB activa, editor y rutas de configuración
portafolio config set-editor nvim     # Cambia el editor predeterminado
portafolio config set-mongo           # Guarda MONGODB_URI y MONGODB_DB en ~/.config/portafolio/config.env
```

---

## 4. Mantenimiento e instalación

El CLI está instalado en modo editable (`--editable`), por lo que cualquier edición que hagas en `cli/src/portafolio_cli/` surte efecto de inmediato sin reinstalar.

Si agregas dependencias nuevas en `cli/pyproject.toml`, actualiza el entorno con:
```sh
uv tool install --reinstall --editable /Users/macz/dev/Mi-portafolio/cli
```
