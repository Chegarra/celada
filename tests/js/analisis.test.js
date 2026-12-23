"use strict";
// Tests de `analisis.js` (F5-02, especificación 8.1 y 8.2). Se ejecutan con
// `node --test tests/js`; pytest los lanza desde tests/unit/test_web_script.py.

const test = require("node:test");
const assert = require("node:assert/strict");
const { cargar, respuesta } = require("./fakedom.js");

function resultado(extra = {}) {
  return {
    comprobacion: "x-content-type-options",
    estado: "falta",
    valor: null,
    puntos: 5,
    explicacion: "Evita que el navegador adivine el tipo de los archivos.",
    recomendacion: "Envía X-Content-Type-Options: nosniff.",
    correcciones: { nginx: "add_header X-Content-Type-Options nosniff always;" },
    referencia: "https://developer.mozilla.org/",
    ...extra,
  };
}

function informe(extra = {}) {
  return {
    id: "6f1c2a4e-8b7d-4c1e-9a52-3d0f5b7e9a10",
    url: "https://ejemplo.com/",
    url_final: "https://www.ejemplo.com/",
    redirecciones: [],
    fecha: "2026-12-21T10:30:00Z",
    peticiones_realizadas: 2,
    desde_cache: false,
    nota: "B",
    puntuacion: 80,
    tope_aplicado: null,
    resumen: { correctas: 7, mejorables: 1, con_fallos: 2 },
    evolucion: null,
    resultados: [
      resultado(),
      resultado({
        comprobacion: "strict-transport-security",
        estado: "correcto",
        puntos: 0,
        explicacion: "Obliga a usar HTTPS.",
        recomendacion: "Sin cambios.",
      }),
    ],
    bonus: [],
    limitaciones: [],
    cabeceras: [],
    ...extra,
  };
}

async function analizar(pagina, direccion = "https://ejemplo.com") {
  pagina.campo.value = direccion;
  return pagina.formulario.dispatch("submit");
}

async function conRespuesta(status, cuerpo, cabeceras) {
  const pagina = cargar(async () => respuesta(status, cuerpo, cabeceras));
  await analizar(pagina);
  return pagina;
}

// --- Envío -----------------------------------------------------------------

test("el envío no recarga la página y llama a la API con la URL", async () => {
  const pagina = cargar(async () => respuesta(201, informe()));

  const evento = await analizar(pagina, "  https://ejemplo.com  ");

  assert.equal(evento.prevented, true);
  assert.equal(pagina.llamadas.length, 1);
  const { ruta, opciones } = pagina.llamadas[0];
  assert.equal(ruta, "/api/v1/analisis");
  assert.equal(opciones.method, "POST");
  assert.equal(opciones.headers["Content-Type"], "application/json");
  assert.equal(opciones.headers.Accept, "application/json");
  assert.deepEqual(JSON.parse(opciones.body), { url: "https://ejemplo.com" });
});

test("la petición caduca en el navegador pasado un minuto", async () => {
  const pagina = cargar(async () => respuesta(201, informe()));

  await analizar(pagina);

  assert.deepEqual(pagina.llamadas[0].opciones.signal, { timeout: 60000 });
});

test("sin dirección no se llama a la API y se pide escribirla", async () => {
  const pagina = cargar(async () => respuesta(201, informe()));

  await analizar(pagina, "   ");

  assert.equal(pagina.llamadas.length, 0);
  assert.match(pagina.estado.textContent, /Escribe la dirección/);
  assert.ok(pagina.estado.className.split(" ").includes("estado--error"));
  assert.equal(pagina.document.activeElement, pagina.campo);
});

// --- Estado de carga -------------------------------------------------------

test("mientras analiza muestra la carga y bloquea el botón", async () => {
  let terminar;
  const pagina = cargar(
    () => new Promise((resolve) => { terminar = () => resolve(respuesta(201, informe())); }),
  );
  pagina.resultado.hidden = false;
  pagina.resultado.append("informe anterior");

  const envio = analizar(pagina);

  assert.equal(pagina.boton.disabled, true);
  assert.match(pagina.estado.textContent, /Analizando/);
  assert.equal(pagina.estado.byClass("cargando").length, 1);
  assert.equal(pagina.estado.byClass("cargando")[0].getAttribute("aria-hidden"), "true");
  assert.equal(pagina.resultado.hidden, true);
  assert.equal(pagina.resultado.textContent, "");
  assert.equal(pagina.resultado.getAttribute("aria-busy"), "true");

  terminar();
  await envio;
  assert.equal(pagina.boton.disabled, false);
  assert.equal(pagina.resultado.getAttribute("aria-busy"), "false");
});

test("un segundo envío durante el análisis no repite la petición", async () => {
  let terminar;
  const pagina = cargar(
    () => new Promise((resolve) => { terminar = () => resolve(respuesta(201, informe())); }),
  );

  const primero = analizar(pagina);
  await analizar(pagina);
  terminar();
  await primero;

  assert.equal(pagina.llamadas.length, 1);
});

test("el botón se libera también cuando falla", async () => {
  const pagina = await conRespuesta(500, {});

  assert.equal(pagina.boton.disabled, false);
  assert.equal(pagina.resultado.getAttribute("aria-busy"), "false");
});

// --- Resultado -------------------------------------------------------------

test("muestra la nota grande, la puntuación y el resumen", async () => {
  const pagina = await conRespuesta(201, informe());

  assert.equal(pagina.resultado.hidden, false);
  const [nota] = pagina.resultado.byClass("nota-grande");
  assert.equal(nota.textContent, "B");
  assert.ok(nota.className.split(" ").includes("nota--b"));
  assert.equal(nota.getAttribute("role"), "img");
  assert.equal(nota.getAttribute("aria-label"), "Nota B");
  const texto = pagina.resultado.textContent;
  assert.match(texto, /80 de 100 puntos/);
  assert.match(texto, /7 correctas/);
  assert.match(texto, /1 mejorable(?!s)/);
  assert.match(texto, /2 con fallos/);
  assert.match(texto, /www\.ejemplo\.com/);
});

test("cada nota tiene su propia clase de color", async () => {
  for (const letra of ["A", "B", "C", "D", "E", "F"]) {
    const pagina = await conRespuesta(201, informe({ nota: letra }));

    const [nota] = pagina.resultado.byClass("nota-grande");
    assert.ok(nota.className.split(" ").includes(`nota--${letra.toLowerCase()}`));
  }
});

test("muestra el tope aplicado solo si lo hay", async () => {
  const con = await conRespuesta(201, informe({ tope_aplicado: "Sin HTTPS" }));
  const sin = await conRespuesta(201, informe());

  assert.match(con.resultado.textContent, /Nota limitada: Sin HTTPS/);
  assert.doesNotMatch(sin.resultado.textContent, /limitada/);
});

test("avisa si el informe viene de la caché", async () => {
  const con = await conRespuesta(200, informe({ desde_cache: true }));
  const sin = await conRespuesta(201, informe());

  assert.match(con.resultado.textContent, /no se ha vuelto a conectar/);
  assert.doesNotMatch(sin.resultado.textContent, /reutilizado/);
});

test("hay una tarjeta por comprobación con estado, explicación y recomendación", async () => {
  const pagina = await conRespuesta(201, informe());

  const tarjetas = pagina.resultado.byClass("tarjeta");
  assert.equal(tarjetas.length, 2);
  const [falta, correcto] = tarjetas;
  assert.ok(falta.className.split(" ").includes("tarjeta--falta"));
  assert.match(falta.textContent, /x-content-type-options/);
  assert.match(falta.textContent, /Falta/);
  assert.match(falta.textContent, /−5 puntos/);
  assert.match(falta.textContent, /Evita que el navegador adivine/);
  assert.match(falta.textContent, /Envía X-Content-Type-Options: nosniff/);
  assert.ok(correcto.className.split(" ").includes("tarjeta--correcto"));
  assert.match(correcto.textContent, /Correcto/);
  assert.match(falta.textContent, /Qué hacer: Envía/);
  assert.doesNotMatch(correcto.textContent, /puntos/);
});

test("sin dirección se retira el resultado anterior", async () => {
  const pagina = await conRespuesta(201, informe());

  await analizar(pagina, "");

  assert.equal(pagina.resultado.hidden, true);
  assert.equal(pagina.resultado.textContent, "");
});

test("un único fallo se cuenta como «1 con fallos»", async () => {
  const pagina = await conRespuesta(
    201,
    informe({ resumen: { correctas: 1, mejorables: 0, con_fallos: 1 } }),
  );

  assert.match(pagina.resultado.textContent, /1 con fallos/);
});

test("un punto se escribe en singular", async () => {
  const pagina = await conRespuesta(
    201,
    informe({ resultados: [resultado({ puntos: 1 })] }),
  );

  assert.match(pagina.resultado.textContent, /−1 punto(?!s)/);
});

test("anuncia el resultado y lleva el foco al título", async () => {
  const pagina = await conRespuesta(201, informe());

  assert.match(pagina.estado.textContent, /Análisis completado: nota B, 80 de 100 puntos/);
  assert.equal(pagina.estado.className, "estado");
  const [titulo] = pagina.resultado.byTag("h2");
  assert.equal(titulo.getAttribute("tabindex"), "-1");
  assert.equal(pagina.document.activeElement, titulo);
});

test("un análisis nuevo sustituye al anterior", async () => {
  const respuestas = [respuesta(201, informe()), respuesta(201, informe({ nota: "A" }))];
  const pagina = cargar(async () => respuestas.shift());

  await analizar(pagina);
  await analizar(pagina);

  assert.equal(pagina.resultado.byClass("nota-grande").length, 1);
  assert.equal(pagina.resultado.byClass("nota-grande")[0].textContent, "A");
});

// --- Errores ---------------------------------------------------------------

const MENSAJES = [
  [403, /destino no está permitido/],
  [422, /no es válida/],
  [502, /No se pudo analizar la web/],
  [504, /tardó demasiado/],
  [500, /error interno/],
  [503, /error interno/],
  [404, /código 404/],
  [405, /código 405/],
];

for (const [codigo, patron] of MENSAJES) {
  test(`el código ${codigo} tiene su mensaje claro`, async () => {
    const pagina = await conRespuesta(codigo, { detail: "texto del servidor" });

    assert.match(pagina.estado.textContent, patron);
    assert.ok(pagina.estado.className.split(" ").includes("estado--error"));
    assert.equal(pagina.resultado.hidden, true);
    assert.doesNotMatch(pagina.estado.textContent, /texto del servidor/);
  });
}

test("el 429 dice cuánto esperar según Retry-After", async () => {
  const casos = [
    ["30", /30 segundos/],
    ["1", /1 segundo(?!s)/],
    ["60", /1 minuto(?!s)/],
    ["61", /2 minutos/],
    ["3600", /60 minutos/],
    [null, /unos minutos/],
    ["abc", /unos minutos/],
    ["0", /unos minutos/],
    ["-5", /unos minutos/],
  ];
  for (const [cabecera, patron] of casos) {
    const cabeceras = cabecera === null ? {} : { "retry-after": cabecera };
    const pagina = await conRespuesta(429, {}, cabeceras);

    assert.match(pagina.estado.textContent, /demasiados análisis/i);
    assert.match(pagina.estado.textContent, patron, String(cabecera));
  }
});

test("un fallo de red tiene su mensaje", async () => {
  const pagina = cargar(async () => { throw new TypeError("Failed to fetch"); });

  await analizar(pagina);

  assert.match(pagina.estado.textContent, /No se pudo contactar con Celada/);
  assert.equal(pagina.boton.disabled, false);
});

test("si el navegador corta la espera lo explica", async () => {
  const pagina = cargar(async () => {
    const error = new Error("timeout");
    error.name = "TimeoutError";
    throw error;
  });

  await analizar(pagina);

  assert.match(pagina.estado.textContent, /tarda demasiado/);
});

test("una respuesta que no es JSON da un error genérico", async () => {
  const pagina = await conRespuesta(201, new SyntaxError("Unexpected token"));

  assert.match(pagina.estado.textContent, /respuesta inesperada/);
  assert.equal(pagina.resultado.hidden, true);
});

test("un error oculta el resultado anterior y un éxito quita el error", async () => {
  const respuestas = [respuesta(201, informe()), respuesta(504, {}), respuesta(201, informe())];
  const pagina = cargar(async () => respuestas.shift());

  await analizar(pagina);
  await analizar(pagina);
  assert.equal(pagina.resultado.hidden, true);
  assert.equal(pagina.resultado.textContent, "");
  await analizar(pagina);

  assert.equal(pagina.resultado.hidden, false);
  assert.equal(pagina.estado.className, "estado");
});

// --- Seguridad (8.2): todo lo externo es texto ---------------------------------

test("el contenido hostil se inserta como texto y nunca como HTML", async () => {
  const hostil = '<img src=x onerror=alert(1)><script>alert(2)</script>';
  const pagina = await conRespuesta(
    201,
    informe({
      url_final: hostil,
      tope_aplicado: hostil,
      resultados: [
        resultado({
          comprobacion: hostil,
          explicacion: hostil,
          recomendacion: hostil,
        }),
      ],
    }),
  );

  const etiquetas = new Set(pagina.document.created.map((n) => n.tag));
  assert.ok(!etiquetas.has("img"));
  assert.ok(!etiquetas.has("script"));
  assert.ok(pagina.resultado.textContent.includes(hostil));
});

test("los valores que acaban en una clase solo pueden ser los conocidos", async () => {
  const pagina = await conRespuesta(
    201,
    informe({
      nota: '"><b onmouseover=x>',
      resultados: [resultado({ estado: 'x" onclick="alert(1)' })],
    }),
  );

  const [nota] = pagina.resultado.byClass("nota-grande");
  assert.equal(nota.className, "nota-grande");
  assert.equal(nota.getAttribute("aria-label"), "Nota desconocida");
  const [tarjeta] = pagina.resultado.byClass("tarjeta");
  assert.equal(tarjeta.className, "tarjeta tarjeta--desconocido");
  assert.match(tarjeta.textContent, /Desconocido/);
  for (const nodo of pagina.document.created) {
    assert.match(nodo.className, /^[a-z0-9 _-]*$/);
  }
});

test("un informe sin las listas esperadas no rompe la página", async () => {
  const pagina = await conRespuesta(201, informe({ resultados: [] }));

  assert.equal(pagina.resultado.byClass("tarjeta").length, 0);
  assert.equal(pagina.resultado.hidden, false);
});

// --- Arranque -----------------------------------------------------------------

test("en una página sin formulario el script no hace nada", () => {
  const vm = require("node:vm");
  const fs = require("node:fs");
  const { SCRIPT } = require("./fakedom.js");
  const contexto = { document: { getElementById: () => null } };

  vm.runInNewContext(fs.readFileSync(SCRIPT, "utf8"), contexto);
});

// --- F5-04: filtros, detalle, correcciones, evolución y exportación ---------------

const ID = "6f1c2a4e-8b7d-4c1e-9a52-3d0f5b7e9a10";
const FIX = "add_header X-Content-Type-Options nosniff always;";

function variados() {
  return informe({
    resultados: [
      resultado({ comprobacion: "a-correcto", estado: "correcto", puntos: 0 }),
      resultado({ comprobacion: "b-mejorable", estado: "mejorable", puntos: 2 }),
      resultado({ comprobacion: "c-falta", estado: "falta" }),
      resultado({ comprobacion: "d-riesgo", estado: "riesgo", puntos: 10 }),
      resultado({ comprobacion: "e-info", estado: "informativo", puntos: 0 }),
    ],
  });
}

function visibles(pagina) {
  return pagina.resultado
    .byClass("tarjetas")[0]
    .children.filter((celda) => !celda.hidden)
    .map((celda) => celda.byTag("h3")[0].textContent);
}

function filtro(pagina, texto) {
  const [boton] = pagina.resultado
    .byClass("filtros")[0]
    .byTag("button")
    .filter((b) => b.textContent.startsWith(texto));
  return boton;
}

// Filtros

test("hay un filtro por estado con el número de comprobaciones de cada uno", async () => {
  const pagina = await conRespuesta(201, variados());

  const grupo = pagina.resultado.byClass("filtros")[0];
  assert.equal(grupo.getAttribute("role"), "group");
  assert.ok(grupo.getAttribute("aria-label"));
  const textos = grupo.byTag("button").map((b) => b.textContent);
  assert.deepEqual(textos, [
    "Todas (5)",
    "Con fallos (2)",
    "Mejorables (1)",
    "Correctas (1)",
    "Informativas (1)",
  ]);
  assert.equal(filtro(pagina, "Todas").getAttribute("aria-pressed"), "true");
  assert.equal(filtro(pagina, "Con fallos").getAttribute("aria-pressed"), "false");
  assert.equal(filtro(pagina, "Con fallos").getAttribute("type"), "button");
});

test("solo hay filtros de los estados que existen", async () => {
  const pagina = await conRespuesta(201, informe());

  const textos = pagina.resultado.byClass("filtros")[0].byTag("button").map((b) => b.textContent);
  assert.deepEqual(textos, ["Todas (2)", "Con fallos (1)", "Correctas (1)"]);
});

test("filtrar enseña solo esas tarjetas y lo anuncia", async () => {
  const pagina = await conRespuesta(201, variados());

  await filtro(pagina, "Con fallos").dispatch("click");

  assert.deepEqual(visibles(pagina), ["c-falta", "d-riesgo"]);
  assert.equal(filtro(pagina, "Con fallos").getAttribute("aria-pressed"), "true");
  assert.equal(filtro(pagina, "Todas").getAttribute("aria-pressed"), "false");
  const [cuenta] = pagina.resultado.byClass("filtros__cuenta");
  assert.equal(cuenta.textContent, "Mostrando 2 de 5 comprobaciones.");
  assert.equal(cuenta.getAttribute("aria-live"), "polite");

  await filtro(pagina, "Mejorables").dispatch("click");
  assert.deepEqual(visibles(pagina), ["b-mejorable"]);
  assert.equal(cuenta.textContent, "Mostrando 1 de 5 comprobaciones.");

  await filtro(pagina, "Correctas").dispatch("click");
  assert.deepEqual(visibles(pagina), ["a-correcto"]);

  await filtro(pagina, "Informativas").dispatch("click");
  assert.deepEqual(visibles(pagina), ["e-info"]);

  await filtro(pagina, "Todas").dispatch("click");
  assert.equal(visibles(pagina).length, 5);
  assert.equal(cuenta.textContent, "Mostrando 5 de 5 comprobaciones.");
});

test("un estado desconocido solo se ve en «Todas»", async () => {
  const pagina = await conRespuesta(
    201,
    informe({ resultados: [resultado({ estado: "raro" }), resultado({ estado: "falta" })] }),
  );

  await filtro(pagina, "Con fallos").dispatch("click");

  assert.equal(visibles(pagina).length, 1);
});

test("un análisis nuevo vuelve a «Todas»", async () => {
  const respuestas = [respuesta(201, variados()), respuesta(201, variados())];
  const pagina = cargar(async () => respuestas.shift());
  await analizar(pagina);
  await filtro(pagina, "Con fallos").dispatch("click");

  await analizar(pagina);

  assert.equal(visibles(pagina).length, 5);
  assert.equal(filtro(pagina, "Todas").getAttribute("aria-pressed"), "true");
});

// Detalle desplegable

test("cada tarjeta tiene un detalle desplegable con el valor recibido", async () => {
  const pagina = await conRespuesta(
    201,
    informe({
      resultados: [
        resultado({ valor: "max-age=10", correcciones: {} }),
        resultado({ valor: null, correcciones: {} }),
      ],
    }),
  );

  const detalles = pagina.resultado.byTag("details");
  assert.equal(detalles.length, 2);
  const [resumen] = detalles[0].byTag("summary");
  assert.equal(resumen.textContent, "Ver detalle técnico");
  assert.equal(detalles[0].children[0], resumen);
  assert.match(detalles[0].textContent, /Valor recibido/);
  assert.equal(detalles[0].byTag("code")[0].textContent, "max-age=10");
  assert.match(detalles[1].textContent, /no envía esta cabecera/);
  assert.equal(detalles[1].byTag("code").length, 0);
});

test("la referencia es un enlace seguro solo si es https", async () => {
  const buena = await conRespuesta(
    201,
    informe({ resultados: [resultado({ referencia: "https://developer.mozilla.org/x" })] }),
  );
  const mala = await conRespuesta(
    201,
    informe({ resultados: [resultado({ referencia: "javascript:alert(1)" })] }),
  );

  const [enlace] = buena.resultado.byClass("tarjeta")[0].byTag("a");
  assert.ok(enlace);
  assert.equal(enlace.getAttribute("href"), "https://developer.mozilla.org/x");
  assert.equal(enlace.getAttribute("rel"), "noopener noreferrer");
  assert.equal(enlace.getAttribute("target"), null);
  assert.equal(mala.resultado.byClass("tarjeta")[0].byTag("a").length, 0);
  assert.match(mala.resultado.textContent, /javascript:alert\(1\)/);
});

test("el valor recibido hostil se muestra como texto", async () => {
  const hostil = "<img src=x onerror=alert(1)>";
  const pagina = await conRespuesta(
    201,
    informe({ resultados: [resultado({ valor: hostil })] }),
  );

  assert.equal(pagina.resultado.byTag("code")[0].textContent, hostil);
  assert.ok(!pagina.document.created.some((n) => n.tag === "img"));
});

// Correcciones

test("la corrección de nginx se muestra y se copia con un botón", async () => {
  const pagina = await conRespuesta(201, informe());

  const [bloque] = pagina.resultado.byClass("correccion");
  assert.match(bloque.textContent, /nginx/);
  assert.equal(bloque.byTag("pre")[0].textContent, FIX);
  const [copiar] = bloque.byTag("button");
  assert.equal(copiar.textContent, "Copiar");
  assert.equal(copiar.getAttribute("type"), "button");
  assert.match(copiar.getAttribute("aria-label"), /nginx/);

  await copiar.dispatch("click");

  assert.deepEqual(pagina.copiados, [FIX]);
  assert.match(pagina.estado.textContent, /Corrección de nginx copiada/);
  assert.equal(pagina.estado.className, "estado");
});

test("hay una corrección por cada servidor y ninguna si no hay", async () => {
  const dos = await conRespuesta(
    201,
    informe({ resultados: [resultado({ correcciones: { nginx: "a", apache: "b" } })] }),
  );
  const ninguna = await conRespuesta(
    201,
    informe({ resultados: [resultado({ correcciones: {} })] }),
  );

  assert.deepEqual(dos.resultado.byClass("correccion").map((c) => c.byTag("pre")[0].textContent), ["a", "b"]);
  assert.equal(ninguna.resultado.byClass("correccion").length, 0);
});

test("si no se puede copiar lo explica", async () => {
  for (const navegador of [
    { clipboard: { writeText: async () => { throw new Error("denegado"); } } },
    {},
  ]) {
    const pagina = cargar(async () => respuesta(201, informe()), navegador);
    await analizar(pagina);

    await pagina.resultado.byClass("correccion")[0].byTag("button")[0].dispatch("click");

    assert.match(pagina.estado.textContent, /No se pudo copiar/);
    assert.ok(pagina.estado.className.split(" ").includes("estado--error"));
  }
});

test("la corrección hostil se inserta como texto", async () => {
  const hostil = "<script>alert(1)</script>";
  const pagina = await conRespuesta(
    201,
    informe({ resultados: [resultado({ correcciones: { "<b>x</b>": hostil } })] }),
  );

  const [bloque] = pagina.resultado.byClass("correccion");
  assert.equal(bloque.byTag("pre")[0].textContent, hostil);
  assert.ok(bloque.textContent.includes("<b>x</b>"));
  assert.ok(!pagina.document.created.some((n) => n.tag === "script" || n.tag === "b"));
});

// Evolución

function conEvolucion(cambios = []) {
  return informe({
    evolucion: {
      id_anterior: "0b9d3c1a-52e4-4f7b-8a16-7c2e4d9f1b33",
      nota_anterior: "C",
      puntuacion_anterior: 65,
      fecha_anterior: "2026-12-14T09:00:00Z",
      cambios,
    },
  });
}

test("sin análisis anterior no hay bloque de evolución", async () => {
  const pagina = await conRespuesta(201, informe());

  assert.equal(pagina.resultado.byClass("evolucion").length, 0);
});

test("la evolución dice «Antes · Ahora» con la nota, la puntuación y la fecha", async () => {
  const pagina = await conRespuesta(201, conEvolucion());

  const [bloque] = pagina.resultado.byClass("evolucion");
  assert.match(bloque.textContent, /Antes: C · Ahora: B/);
  assert.match(bloque.textContent, /65 → 80 puntos/);
  assert.match(bloque.textContent, /14\/12\/2026/);
  assert.match(bloque.textContent, /Sin cambios en las comprobaciones/);
});

test("la evolución lista qué ha mejorado y qué ha empeorado", async () => {
  const pagina = await conRespuesta(
    201,
    conEvolucion([
      { comprobacion: "strict-transport-security", tendencia: "mejora", estado_anterior: "falta", estado: "correcto", puntos_anteriores: 15, puntos: 0 },
      { comprobacion: "referrer-policy", tendencia: "empeora", estado_anterior: "correcto", estado: "mejorable", puntos_anteriores: 0, puntos: 2 },
      { comprobacion: "coop", tendencia: "mejora", estado_anterior: null, estado: "correcto", puntos_anteriores: 0, puntos: 0 },
      { comprobacion: "vieja", tendencia: "mejora", estado_anterior: "falta", estado: null, puntos_anteriores: 5, puntos: 0 },
    ]),
  );

  const [bloque] = pagina.resultado.byClass("evolucion");
  const lineas = bloque.byTag("li").map((li) => li.textContent);
  assert.equal(lineas.length, 4);
  assert.match(lineas[0], /strict-transport-security/);
  assert.match(lineas[0], /Mejora/);
  assert.match(lineas[0], /Falta → Correcto/);
  assert.match(lineas[0], /−15 puntos → 0 puntos/);
  assert.match(lineas[1], /Empeora/);
  assert.match(lineas[1], /Correcto → Mejorable/);
  assert.match(lineas[2], /no existía → Correcto/);
  assert.match(lineas[3], /Falta → ya no existe/);
  assert.ok(bloque.byClass("cambio--mejora").length >= 1);
  assert.equal(bloque.byClass("cambio--empeora").length, 1);
  assert.doesNotMatch(bloque.textContent, /Sin cambios/);
});

test("una tendencia o un estado inesperados no ponen clases ajenas", async () => {
  const pagina = await conRespuesta(
    201,
    conEvolucion([
      { comprobacion: "x", tendencia: '"><b>', estado_anterior: "<i>", estado: "<u>", puntos_anteriores: 1, puntos: 0 },
    ]),
  );

  for (const nodo of pagina.document.created) {
    assert.match(nodo.className, /^[a-z0-9 _-]*$/);
  }
  assert.ok(!pagina.document.created.some((n) => ["b", "i", "u"].includes(n.tag)));
});

test("una fecha anterior ilegible se muestra tal cual, sin romper", async () => {
  const informeRaro = conEvolucion();
  informeRaro.evolucion.fecha_anterior = "ayer";

  const pagina = await conRespuesta(201, informeRaro);

  assert.match(pagina.resultado.byClass("evolucion")[0].textContent, /ayer/);
});

// Exportación

test("hay enlaces para descargar el informe en HTML y en JSON", async () => {
  const pagina = await conRespuesta(201, informe());

  const enlaces = pagina.resultado.byClass("exportar")[0].byTag("a");
  assert.deepEqual(
    enlaces.map((a) => [a.textContent, a.getAttribute("href")]),
    [
      ["HTML", `/api/v1/analisis/${ID}/exportar?formato=html`],
      ["JSON", `/api/v1/analisis/${ID}/exportar?formato=json`],
    ],
  );
  for (const enlace of enlaces) {
    assert.equal(enlace.getAttribute("download"), `celada-${ID}`.concat(enlace.textContent === "HTML" ? ".html" : ".json"));
  }
});

test("un identificador que no es un UUID no genera enlaces", async () => {
  const pagina = await conRespuesta(
    201,
    informe({ id: '../../x?formato=html"onclick="alert(1)' }),
  );

  assert.equal(pagina.resultado.byClass("exportar").length, 0);
  assert.equal(pagina.resultado.byTag("a").filter((a) => /exportar/.test(a.getAttribute("href"))).length, 0);
});

test("con una sola comprobación el recuento va en singular", async () => {
  const pagina = await conRespuesta(201, informe({ resultados: [resultado()] }));

  assert.equal(
    pagina.resultado.byClass("filtros__cuenta")[0].textContent,
    "Mostrando 1 de 1 comprobación.",
  );
});

test("una referencia http no se convierte en enlace", async () => {
  const pagina = await conRespuesta(
    201,
    informe({ resultados: [resultado({ referencia: "http://ejemplo.com/x" })] }),
  );

  assert.equal(pagina.resultado.byClass("tarjeta")[0].byTag("a").length, 0);
  assert.match(pagina.resultado.textContent, /http:\/\/ejemplo\.com\/x/);
});

test("el identificador debe ser un UUID completo para generar enlaces", async () => {
  for (const id of [`x${ID}`, `${ID}x`, `${ID}"onclick="x`, ID.slice(1), ""]) {
    const pagina = await conRespuesta(201, informe({ id }));

    assert.equal(pagina.resultado.byClass("exportar").length, 0, id);
  }
});
