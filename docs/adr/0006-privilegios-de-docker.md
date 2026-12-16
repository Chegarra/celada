# ADR 0006 · Privilegios de Docker en el PC

- **Estado:** Propuesta (se decide en la issue F1-08)
- **Fecha:** 16 de diciembre de 2026

## Contexto

En Linux, pertenecer al grupo `docker` equivale a tener acceso de root: cualquier usuario del grupo puede montar el sistema de archivos del equipo dentro de un contenedor. Celada se ejecuta en el PC personal de Chema.

## Opciones

1. **Docker en modo rootless:** el demonio de Docker se ejecuta sin privilegios. Más seguro; algunas funciones de red se comportan distinto (por ejemplo, las reglas de la cadena `DOCKER-USER` del firewall de salida).
2. **Docker normal, con el riesgo asumido:** configuración estándar; el usuario de Chema en el grupo `docker`, sabiendo lo que implica.

## Decisión

Pendiente. Se decide al montar el entorno (fase 1), comprobando si el modo rootless es compatible con el firewall de salida (issue V11-06).

## Consecuencias

Se completarán al tomar la decisión.
