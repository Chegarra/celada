# ADR 0011 · Puntuación: topes de nota, bonus sin puntos y calibración

- **Estado:** Aceptada
- **Fecha:** 16 de diciembre de 2026

## Contexto

Con una suma simple de puntos, una web sin HTTPS podía sacar una C si el resto de cabeceras estaban bien, lo que da una falsa sensación de seguridad. Además, había que decidir si las buenas prácticas extra (HSTS `preload`, prefijo `__Host-`, COOP) sumaban puntos.

## Decisión

- **Topes de nota**, como hace SSL Labs: sin HTTPS, la nota máxima es D. Los topes están en el módulo de configuración.
- **Bonus solo informativos:** no suman puntos, para que la escala siga siendo de 0 a 100 y una A signifique siempre lo mismo.
- **Matices de la CSP:** `unsafe-inline` no resta si hay nonce, hash o `strict-dynamic`; `Report-Only` como única CSP cuenta como ausente.
- **Calibración** frente a Mozilla HTTP Observatory con unas 20 webs, publicada de forma agregada.
- Los pesos son una propuesta inicial inspirada en OWASP y Mozilla, sin copiar su puntuación.

## Consecuencias

- La nota refleja mejor el riesgo real.
- Los pesos pueden cambiar tras la calibración; los cambios se anotan en `docs/CALIBRACION.md`.
