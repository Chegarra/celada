# ADR 0002 · Conectar a la IP ya validada (contra el DNS rebinding)

- **Estado:** Aceptada
- **Fecha:** 16 de diciembre de 2026

## Contexto

Celada hace peticiones a URLs que escribe cualquier persona. Para evitar que se use contra redes internas (SSRF), antes de conectar se resuelve el dominio y se comprueba que sus IPs son públicas.

Si después se deja que el cliente HTTP vuelva a resolver el dominio, un atacante puede controlar un DNS que responda primero con una IP pública (pasa la validación) y después con una privada (la conexión real). Es el ataque de **DNS rebinding**.

## Decisión

- Se resuelve el dominio **una sola vez**, se validan **todas** las IPs devueltas (A y AAAA) y se conecta **directamente a una de esas IPs**.
- La petición mantiene el `Host` y el **SNI** del dominio original, para que el servidor responda como en una visita normal y el certificado TLS se valide contra el dominio.
- Con httpx se hace con un transporte propio y la extensión `sni_hostname`.
- Cada redirección repite el proceso completo.
- Es el **primer riesgo técnico** del proyecto: se valida con una prueba de concepto de 2 horas como máximo (issue F2-01). Si no funciona, se documenta el plan B en un ADR nuevo.

## Consecuencias

- Se cierra la ventana entre validar y conectar.
- El cliente HTTP es más complejo que un `httpx.get()` normal y necesita tests específicos.
- Es una de las decisiones que mejor demuestran criterio de seguridad: se explica en el README.
