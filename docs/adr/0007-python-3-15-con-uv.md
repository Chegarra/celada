# ADR 0007 · Python 3.15 gestionado con uv

- **Estado:** Aceptada
- **Fecha:** 16 de diciembre de 2026

## Contexto

El PC de Chema (Ubuntu Desktop) tiene Python 3.12, que usa el propio sistema operativo. La versión estable más reciente es Python 3.15.

## Decisión

- **Python 3.15** para el proyecto; si alguna dependencia no lo soporta todavía, **3.14**, documentado en un ADR nuevo.
- **uv** gestiona la versión de Python, el entorno virtual y las dependencias, con `uv.lock`.
- **No se toca el Python del sistema**: uv instala el suyo en su propia carpeta.

## Consecuencias

- El mismo `uv.lock` se usa en el PC, en el CI y en la imagen Docker: las mismas versiones en todas partes.
- Una sola herramienta en lugar de pyenv, venv, pip y pip-tools.
- Quien contribuya necesita instalar uv.
