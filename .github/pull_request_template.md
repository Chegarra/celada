## Qué hace

<!-- Una o dos frases: qué cambia y por qué. -->

## Cómo revisarlo

<!-- Por dónde empezar y qué partes merecen más atención. -->

## Comprobaciones

| Comprobación | Resultado |
| --- | --- |
| `uv run pre-commit run --all-files` | |
| `uv run pytest` | |

## Definición de terminado

Es la de `CONTRIBUTING.md`, sección 12.

- [ ] Cumple los criterios de aceptación de la issue.
- [ ] Tests nuevos o actualizados, y todos pasan.
- [ ] Cobertura dentro de los mínimos de la sección 7.
- [ ] `ruff`, `mypy` y `pre-commit` sin errores.
- [ ] Docstrings y documentación actualizados (README, especificación o ADR si cambia una decisión).
- [ ] Sin `print`, código comentado ni `TODO` sin issue.
- [ ] Entrada en `CHANGELOG.md` si el cambio lo ve el usuario.
- [ ] Si añade una dependencia, está justificada aquí y pasa `pip-audit`.

Closes #
