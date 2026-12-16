@AGENTS.md

## Específico de Claude Code

- Responde siempre en español.
- Usa el **modo plan** antes de cualquier cambio en `app/scanner/url_guard.py`, `app/scanner/fetcher.py`, la configuración de cabeceras propias (`app/main.py`) o el `Dockerfile`, y espera a que Chema apruebe el plan.
- Al empezar una issue, resume en dos o tres líneas qué vas a hacer y qué tests vas a escribir.
- Antes de dar una tarea por terminada, ejecuta `uv run pre-commit run --all-files` y `uv run pytest`, y di el resultado.
- Si actualizas la sección «Comandos» de `AGENTS.md`, hazlo en ese archivo, no aquí.
