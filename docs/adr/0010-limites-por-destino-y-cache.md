# ADR 0010 · Límites por destino y caché aunque el proyecto no sea comercial

- **Estado:** Aceptada
- **Fecha:** 16 de diciembre de 2026

## Contexto

La propuesta inicial solo limitaba los análisis por IP del cliente. Con muchas IPs, alguien podría usar el servicio para saturar una misma web ajena. El proyecto no es comercial, así que cabía preguntarse si merecía la pena.

## Decisión

- **Límite por IP:** 10 análisis por minuto.
- **Límite por dominio de destino:** 10 análisis reales por hora, sumando todos los clientes.
- **Caché de 5 minutos** por URL.
- Todo configurable.
- Mientras el servicio solo se ejecute en el PC (`127.0.0.1`) es **P1**; **antes de cualquier exposición pública pasa a ser obligatorio**.

## Motivo

El servicio lanza peticiones en nombre de personas anónimas. Aunque no haya clientes, lo que está en juego es real: la IP del servidor puede acabar en listas de bloqueo, el proveedor de hosting puede suspender la cuenta por abuso y el nombre del proyecto aparece en el `User-Agent` de cada petición. La caché, además, reduce el consumo.

## Consecuencias

- Un análisis repetido en menos de 5 minutos devuelve el resultado guardado (`200`, `desde_cache: true`).
- Hay que gestionar `X-Forwarded-For` con cuidado si se pone un proxy delante (solo proxies de confianza).
