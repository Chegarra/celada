# Calibración frente a Mozilla HTTP Observatory

Este documento compara la nota de Celada con la de [Mozilla HTTP Observatory](https://developer.mozilla.org/en-US/observatory) (API v2) en 22 webs públicas, tal y como pide la especificación (sección 5.7). Se hizo el **23 de diciembre de 2026** con [`scripts/calibracion.py`](../scripts/calibracion.py).

## Cómo se hizo

- 22 webs públicas y conocidas de siete categorías: plataformas (5), administraciones (5), medios (3), documentación (3), universidades (2), comercio (2) y sitios de pruebas (2, uno solo en HTTP). No se incluyeron pymes ni particulares.
- Cada web se analizó con el escáner de Celada (con su protección SSRF de siempre) y con `POST /api/v2/scan` de Observatory, con 3 s de pausa entre webs.
- Los resultados se publican **anonimizados**: la lista de dominios y el detalle por dominio se quedan en `.calibracion/`, que está en `.gitignore`. Cada escaneo de Observatory queda en el historial público de ese dominio en Mozilla; por eso solo se usaron webs grandes.
- Es una foto de un día: las cabeceras de una web cambian, y repetirlo dará cifras distintas.

## Cómo leer la comparación

- **Se comparan las letras, no los puntos.** Observatory puntúa de 0 a 145 (con bonus) y sus letras llevan `+` y `-` (A+, B-…); Celada puntúa de 0 a 100 y sus bonus no suman. Para la letra se ignoran los `+` y `-`. En la columna de puntos, Observatory aparece tal cual; la diferencia media usa su puntuación limitada a 100.
- **«Letras de diferencia»** es positivo cuando Celada da una nota **peor** que Observatory.
- La API v2 de Observatory solo devuelve la nota, la puntuación y cuántas pruebas pasa o falla, **no cuáles**. Por eso el motivo de cada diferencia se explica con lo que Celada resta y con las diferencias de diseño conocidas, no con el detalle de Observatory.

## Resultados

| Web | Categoría | Celada | Puntos | Observatory | Puntos | Letras de diferencia | Comprobaciones que resta Celada |
| --- | --- | --- | --- | --- | --- | --- | --- |
| web-01 | plataforma | A | 90 | A+ | 115 | +0 | permissions-policy, cookies |
| web-02 | plataforma | B | 80 | B+ | 80 | +0 | strict-transport-security, content-security-policy, permissions-policy |
| web-03 | plataforma | A | 90 | B | 75 | −1 | content-security-policy |
| web-04 | plataforma | F | 25 | C | 50 | +3 | content-security-policy, clickjacking, x-content-type-options, referrer-policy, permissions-policy, cookies, information-exposure |
| web-05 | plataforma | C | 70 | D+ | 40 | −1 | strict-transport-security, content-security-policy |
| web-06 | administración | A | 95 | A+ | 120 | +0 | strict-transport-security |
| web-07 | administración | C | 65 | F | 20 | −3 | content-security-policy, referrer-policy, permissions-policy |
| web-08 | administración | C | 65 | B | 75 | +1 | content-security-policy, referrer-policy, permissions-policy |
| web-09 | administración | C | 70 | B | 75 | +1 | strict-transport-security, content-security-policy, x-content-type-options, referrer-policy, permissions-policy |
| web-10 | administración | B | 78 | B+ | 80 | +0 | content-security-policy, referrer-policy, permissions-policy, cookies |
| web-11 | medio | C | 63 | B- | 65 | +1 | strict-transport-security, content-security-policy, referrer-policy, permissions-policy |
| web-12 | medio | C | 73 | C | 50 | +0 | content-security-policy, referrer-policy, cookies |
| web-13 | medio | F | 15 | D- | 25 | +2 | https, strict-transport-security, content-security-policy, clickjacking, x-content-type-options, referrer-policy, permissions-policy, cookies |
| web-14 | documentación | A | 90 | A+ | 110 | +0 | strict-transport-security, permissions-policy |
| web-15 | documentación | B | 80 | B | 75 | +0 | content-security-policy, cookies, information-exposure |
| web-16 | documentación | C | 60 | B- | 65 | +1 | content-security-policy, x-content-type-options, referrer-policy, permissions-policy |
| web-17 | universidad | F | 20 | F | 10 | +0 | https, strict-transport-security, content-security-policy, clickjacking, x-content-type-options, referrer-policy, permissions-policy |
| web-18 | universidad | C | 70 | B- | 65 | +1 | strict-transport-security, content-security-policy, x-content-type-options, referrer-policy, permissions-policy |
| web-19 | comercio | F | 8 | C- | 45 | +3 | https, strict-transport-security, content-security-policy, clickjacking, x-content-type-options, referrer-policy, permissions-policy, cookies |
| web-20 | comercio | F | 26 | D | 30 | +2 | https, strict-transport-security, content-security-policy, clickjacking, x-content-type-options, referrer-policy, permissions-policy, cookies |
| web-21 | pruebas | F | 20 | F | 10 | +0 | https, strict-transport-security, content-security-policy, clickjacking, x-content-type-options, referrer-policy, permissions-policy |
| web-22 | pruebas | F | 15 | F | 10 | +0 | https, content-security-policy, clickjacking, x-content-type-options, referrer-policy, permissions-policy |

En la columna de comprobaciones, `https` es la de la redirección de `http://` a `https://` (−5).

## Resumen

| | 22 webs | Sin las 3 afectadas por antibots |
| --- | --- | --- |
| Misma letra | 10 | 10 de 19 |
| A una letra o menos | 17 | 17 de 19 |
| Celada más estricta | 9 | 6 de 19 |
| Celada más permisiva | 3 | 3 de 19 |
| Diferencia media de puntos (Celada − Observatory, tope 100) | +1,0 | +3,9 |

Con 22 webs, las cifras indican una tendencia, no una medida precisa.

## Por qué se diferencian

**1. Tres webs no son comparables: web-13, web-19 y web-20.** Celada recibió una respuesta pequeña de un sistema antibots (web-13 y web-19 envían cabeceras `x-datadome`; web-20 usa cookies de gestión de bots, y su respuesta apunta a lo mismo, pero eso no se ha confirmado) en lugar de la página real, así que puntuó las cabeceras del filtro, no las de la web. Observatory, que escanea desde otras direcciones y no siempre pasa por el mismo filtro, vio otra cosa. Es una limitación del método, no de los pesos: ninguna herramienta que pida la página desde una IP desconocida está libre de ella. No se ha cambiado nada para esquivarlo; Celada no debe disfrazarse de navegador.

**2. Celada resta por `Referrer-Policy` y `Permissions-Policy`; Observatory las trata como bonus.** Es la causa más frecuente de que Celada sea más estricta (web-04, web-08, web-09, web-11, web-16 y web-18): hasta −10 puntos que Observatory no resta. Es una decisión consciente de la especificación (sección 5.1): una web que filtra la URL completa a terceros o que no limita las funciones del navegador está peor protegida que otra que sí lo hace, y la nota debe poder decirlo. Observatory la premia si está, Celada la exige.

**3. Las cookies y la exposición de versiones también restan en Celada** (web-04, web-12, web-15). Observatory evalúa las cookies, pero su detalle no es accesible por API, así que no se puede afirmar qué parte de la diferencia es la cookie.

**4. Observatory suma bonus que Celada solo señala.** Las webs con A+ en Observatory (web-01, web-06, web-14) llegan a 110–120 puntos por bonus (HSTS `preload`, COOP, CORP, SRI…). En Celada los bonus no suman, para que la escala siga siendo de 0 a 100 (ADR 0011). Por eso la letra coincide en esas webs aunque los puntos no.

**5. Celada es más permisiva en tres webs (web-03, web-05 y web-07) y no sé explicar ninguna con certeza.** Observatory resta ahí algo que Celada no resta, pero su API no dice qué prueba falla. Pueden ser pruebas que Celada no tiene (la política de origen cruzado, la integridad de subrecursos, la redirección) o criterios distintos en la CSP o en las cookies. En web-03 y web-05 la diferencia es de una letra; en **web-07** Observatory da una F (20 puntos) y Celada una C (65), sin que las cabeceras muestren un motivo evidente. Queda como **diferencia sin explicar**, y sería lo primero que revisar al tener el detalle por prueba.

## Decisión

**No se ha cambiado ningún peso.** Con las webs comparables, 17 de 19 quedan a una letra o menos y la dirección de la diferencia (Celada más exigente) viene de decisiones documentadas, no de errores. Las dos excepciones (web-04, +3 letras, y web-07, −3) no justifican mover pesos globales con una muestra de 22 webs: web-04 se explica por la suma de deducciones que Observatory no tiene (punto 2 y 3), y web-07 (y en menor medida web-03 y web-05) no se puede explicar sin el detalle de Observatory. Cambiar los pesos para acercarse a Observatory sería adaptarse a su método en lugar de medir lo que Celada dice medir.

Lo que sí queda anotado:

- La comparación debe repetirse cuando se añadan reglas nuevas o cambie la puntuación, y no antes de tener el detalle por prueba.
- Si Celada recibe una página de protección antibots, hoy lo puntúa como una web más. Avisar de ello en el informe sería una mejora posible, no incluida en la versión 1.0.

## Cómo repetirlo

```bash
mkdir -p .calibracion
printf 'https://example.com | pruebas\n' > .calibracion/webs.txt   # una web por línea: URL | categoría
uv run python -m scripts.calibracion
```

Imprime la tabla anonimizada y escribe `.calibracion/resultados.json` (anonimizado) y `.calibracion/detalle.json` (con dominios, solo para depurar). Hace peticiones reales: no se ejecuta en los tests ni en el CI.
