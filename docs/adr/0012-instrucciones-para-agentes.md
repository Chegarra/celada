# ADR 0012 · Instrucciones para agentes: AGENTS.md y CLAUDE.md

- **Estado:** Aceptada
- **Fecha:** 16 de diciembre de 2026

## Contexto

El código se desarrollará con ayuda de agentes de programación (Claude Code y, posiblemente, otros desde VS Code). Cada herramienta lee un archivo de instrucciones distinto, y las convenciones de código también deben servir a personas.

## Decisión

- **`CONTRIBUTING.md`:** convenciones para personas y agentes (estilo, tipado, diseño, tests, Git, definición de terminado). GitHub lo muestra al abrir issues y PRs.
- **`AGENTS.md`:** instrucciones para cualquier agente, siguiendo el estándar abierto que leen la mayoría de herramientas.
- **`CLAUDE.md`:** importa `AGENTS.md` (`@AGENTS.md`) y añade solo lo específico de Claude Code, como usar el modo plan en las partes sensibles de seguridad.

## Consecuencias

- Una sola fuente de verdad para las reglas, sin duplicar contenido.
- Chema revisa cada PR aunque el código lo escriba un agente, y los commits van a su nombre.
