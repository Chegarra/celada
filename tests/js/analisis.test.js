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
