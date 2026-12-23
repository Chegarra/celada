"use strict";

// Análisis interactivo de la página (especificación 8.1).
//
// Es un script clásico, sin módulos ni dependencias. Todo lo que llega de la API
// se inserta con `textContent` (8.2): nunca se construye HTML a partir de una
// cadena, y los valores que acaban en un atributo `class` salen de listas fijas.
(function () {
  const RUTA = "/api/v1/analisis";
  const TIEMPO_MAXIMO_MS = 60000;
  const NOTAS = ["A", "B", "C", "D", "E", "F"];
  const ESTADOS = {
    correcto: "Correcto",
    mejorable: "Mejorable",
    falta: "Falta",
    riesgo: "Riesgo",
    informativo: "Informativo",
  };

  // Filtros por estado: nombre en plural, y qué estados incluye cada uno.
  const FILTROS = [
    ["fallos", "Con fallos", ["falta", "riesgo"]],
    ["mejorables", "Mejorables", ["mejorable"]],
    ["correctas", "Correctas", ["correcto"]],
    ["informativas", "Informativas", ["informativo"]],
  ];
  const TENDENCIAS = { mejora: "Mejora", empeora: "Empeora" };
  const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

  const formulario = document.getElementById("formulario");
  if (!formulario) {
    return;
  }
  const campo = document.getElementById("url");
  const boton = document.getElementById("analizar");
  const estado = document.getElementById("estado");
  const resultado = document.getElementById("resultado");
  let enCurso = false;

  function elemento(etiqueta, clase, texto) {
    const nodo = document.createElement(etiqueta);
    if (clase) {
      nodo.className = clase;
    }
    if (texto !== undefined) {
      nodo.textContent = texto;
    }
    return nodo;
  }

  function plural(cantidad, singular, varios) {
    return cantidad + " " + (cantidad === 1 ? singular : varios);
  }

  // --- Estado y errores -------------------------------------------------------

  function mostrarEstado(texto, clase) {
    estado.className = clase ? "estado " + clase : "estado";
    estado.textContent = texto;
  }

  function mostrarError(texto) {
    resultado.hidden = true;
    resultado.replaceChildren();
    mostrarEstado(texto, "estado--error");
  }

  function mostrarCarga() {
    estado.className = "estado";
    const indicador = elemento("span", "cargando");
    indicador.setAttribute("aria-hidden", "true");
    estado.replaceChildren(
      indicador,
      "Analizando… Puede tardar unos segundos.",
    );
  }

  function esperaLegible(segundos) {
    if (segundos < 60) {
      return plural(segundos, "segundo", "segundos");
    }
    const minutos = Math.ceil(segundos / 60);
    return plural(minutos, "minuto", "minutos");
  }

  function mensajeDeLimite(respuesta) {
    const segundos = Number.parseInt(respuesta.headers.get("retry-after"), 10);
    const espera =
      segundos > 0 ? "en " + esperaLegible(segundos) : "en unos minutos";
    return "Has hecho demasiados análisis seguidos. Vuelve a intentarlo " + espera + ".";
  }

  // Un mensaje por código. No se muestra el texto del servidor: es la API la que
  // define el código y esta página la que explica qué hacer.
  function mensajeDeError(respuesta) {
    switch (respuesta.status) {
      case 403:
        return "Celada no puede analizar esa dirección: el destino no está permitido (por ejemplo, una red privada).";
      case 422:
        return "La dirección no es válida. Escribe una URL completa que empiece por http:// o https:// y use el puerto 80 o 443.";
      case 429:
        return mensajeDeLimite(respuesta);
      case 502:
        return "No se pudo analizar la web: no se pudo encontrar, no respondió bien o redirige demasiadas veces.";
      case 504:
        return "La web tardó demasiado en responder. Inténtalo de nuevo más tarde.";
      default:
        if (respuesta.status >= 500) {
          return "Celada ha tenido un error interno. Inténtalo de nuevo en unos minutos.";
        }
        return "No se pudo completar el análisis (código " + respuesta.status + ").";
    }
  }

  function mensajeDeFallo(error) {
    if (error && error.name === "TimeoutError") {
      return "El análisis tarda demasiado. Inténtalo de nuevo más tarde.";
    }
    if (error && error.name === "SyntaxError") {
      return "Celada ha devuelto una respuesta inesperada. Inténtalo de nuevo.";
    }
    return "No se pudo contactar con Celada. Comprueba tu conexión.";
  }

  // --- Resultado ------------------------------------------------------------

  function claseDeNota(nota) {
    return NOTAS.includes(nota) ? " nota--" + nota.toLowerCase() : "";
  }

  function claseDeEstado(valor) {
    return Object.hasOwn(ESTADOS, valor) ? valor : "desconocido";
  }

  // --- Detalle de cada comprobación ---------------------------------------------

  async function copiar(servidor, texto) {
    try {
      await navigator.clipboard.writeText(texto);
      mostrarEstado("Corrección de " + servidor + " copiada.");
    } catch (error) {
      mostrarEstado(
        "No se pudo copiar. Selecciona el texto de la corrección y cópialo a mano.",
        "estado--error",
      );
    }
  }

  function dibujarCorreccion(servidor, texto) {
    const bloque = elemento("div", "correccion");
    const cabecera = elemento("div", "correccion__cabecera");
    const copiarBoton = elemento("button", "boton-secundario", "Copiar");
    copiarBoton.setAttribute("type", "button");
    copiarBoton.setAttribute("aria-label", "Copiar la corrección de " + servidor);
    copiarBoton.addEventListener("click", () => copiar(servidor, texto));
    cabecera.append(
      elemento("p", "correccion__servidor", "Corrección para " + servidor),
      copiarBoton,
    );
    const pre = elemento("pre", "correccion__codigo");
    pre.append(elemento("code", "", texto));
    bloque.append(cabecera, pre);
    return bloque;
  }

  function dibujarReferencia(referencia) {
    const parrafo = elemento("p", "tarjeta__texto", "Más información: ");
    if (/^https:\/\/\S+$/.test(referencia)) {
      const enlace = elemento("a", "", referencia);
      enlace.setAttribute("href", referencia);
      enlace.setAttribute("rel", "noopener noreferrer");
      parrafo.append(enlace);
    } else {
      parrafo.append(referencia);
    }
    return parrafo;
  }

  function dibujarDetalle(item) {
    const detalle = elemento("details", "tarjeta__detalle");
    detalle.append(elemento("summary", "", "Ver detalle técnico"));
    const recibido = elemento("p", "tarjeta__texto", "Valor recibido: ");
    if (item.valor === null || item.valor === undefined) {
      recibido.append("la web no envía esta cabecera.");
    } else {
      recibido.append(elemento("code", "valor", item.valor));
    }
    detalle.append(recibido);
    for (const [servidor, texto] of Object.entries(item.correcciones || {})) {
      detalle.append(dibujarCorreccion(servidor, texto));
    }
    detalle.append(dibujarReferencia(item.referencia));
    return detalle;
  }

  function dibujarTarjeta(item) {
    const tipo = claseDeEstado(item.estado);
    const tarjeta = elemento("article", "tarjeta tarjeta--" + tipo);
    const cabecera = elemento("div", "tarjeta__cabecera");
    cabecera.append(elemento("h3", "tarjeta__nombre", item.comprobacion));
    cabecera.append(
      elemento("span", "etiqueta", ESTADOS[tipo] || "Desconocido"),
    );
    tarjeta.append(cabecera);
    if (item.puntos > 0) {
      tarjeta.append(
        elemento("p", "tarjeta__puntos", "−" + plural(item.puntos, "punto", "puntos")),
      );
    }
    tarjeta.append(elemento("p", "tarjeta__texto", item.explicacion));
    const consejo = elemento("p", "tarjeta__texto");
    consejo.append(elemento("strong", "", "Qué hacer: "), item.recomendacion);
    tarjeta.append(consejo);
    tarjeta.append(dibujarDetalle(item));
    return tarjeta;
  }

  // --- Filtro por estado ------------------------------------------------------

  // Devuelve la barra de filtros y la lista de tarjetas ya enlazadas.
  function dibujarComprobaciones(resultados) {
    const lista = elemento("ul", "tarjetas");
    const celdas = [];
    for (const item of resultados) {
      const celda = elemento("li");
      celda.append(dibujarTarjeta(item));
      lista.append(celda);
      celdas.push({ celda, tipo: claseDeEstado(item.estado) });
    }

    const grupo = elemento("div", "filtros");
    grupo.setAttribute("role", "group");
    grupo.setAttribute("aria-label", "Filtrar comprobaciones por estado");
    const cuenta = elemento("p", "filtros__cuenta");
    cuenta.setAttribute("aria-live", "polite");
    const botones = [];

    function aplicar(activo, incluidos) {
      let visibles = 0;
      for (const { celda, tipo } of celdas) {
        celda.hidden = incluidos !== null && !incluidos.includes(tipo);
        if (!celda.hidden) {
          visibles += 1;
        }
      }
      for (const [boton, clave] of botones) {
        boton.setAttribute("aria-pressed", clave === activo ? "true" : "false");
      }
      cuenta.textContent =
        "Mostrando " + visibles + " de " +
        plural(celdas.length, "comprobación", "comprobaciones") + ".";
    }

    function añadir(clave, nombre, incluidos) {
      const total = incluidos === null
        ? celdas.length
        : celdas.filter(({ tipo }) => incluidos.includes(tipo)).length;
      if (incluidos !== null && total === 0) {
        return;
      }
      const boton = elemento("button", "filtro", nombre + " (" + total + ")");
      boton.setAttribute("type", "button");
      boton.addEventListener("click", () => aplicar(clave, incluidos));
      botones.push([boton, clave]);
      grupo.append(boton);
    }

    añadir("todas", "Todas", null);
    for (const [clave, nombre, incluidos] of FILTROS) {
      añadir(clave, nombre, incluidos);
    }
    aplicar("todas", null);
    grupo.append(cuenta);
    return [grupo, lista];
  }

  // --- Evolución y exportación ----------------------------------------------

  function fechaLegible(fecha) {
    const partes = /^(\d{4})-(\d{2})-(\d{2})/.exec(fecha);
    return partes ? partes[3] + "/" + partes[2] + "/" + partes[1] : fecha;
  }

  function puntosLegibles(puntos) {
    return puntos > 0 ? "−" + plural(puntos, "punto", "puntos") : "0 puntos";
  }

  function nombreDeEstado(valor, vacio) {
    if (valor === null || valor === undefined) {
      return vacio;
    }
    return Object.hasOwn(ESTADOS, valor) ? ESTADOS[valor] : String(valor);
  }

  function dibujarCambio(cambio) {
    const tendencia = Object.hasOwn(TENDENCIAS, cambio.tendencia)
      ? cambio.tendencia
      : null;
    const linea = elemento("li", tendencia ? "cambio cambio--" + tendencia : "cambio");
    linea.append(
      elemento("code", "", cambio.comprobacion),
      " — ",
      elemento("strong", "", tendencia ? TENDENCIAS[tendencia] : "Cambio"),
      ": " +
        nombreDeEstado(cambio.estado_anterior, "no existía") +
        " → " +
        nombreDeEstado(cambio.estado, "ya no existe") +
        " (" +
        puntosLegibles(cambio.puntos_anteriores) +
        " → " +
        puntosLegibles(cambio.puntos) +
        ")",
    );
    return linea;
  }

  function dibujarEvolucion(informe, anterior) {
    const bloque = elemento("section", "evolucion");
    bloque.append(
      elemento("h2", "", "Evolución"),
      elemento("p", "evolucion__notas", "Antes: " + anterior.nota_anterior + " · Ahora: " + informe.nota),
      elemento(
        "p",
        "ayuda",
        anterior.puntuacion_anterior + " → " + informe.puntuacion +
          " puntos · análisis anterior del " + fechaLegible(anterior.fecha_anterior),
      ),
    );
    if (anterior.cambios.length === 0) {
      bloque.append(elemento("p", "", "Sin cambios en las comprobaciones."));
      return bloque;
    }
    const lista = elemento("ul", "cambios");
    for (const cambio of anterior.cambios) {
      lista.append(dibujarCambio(cambio));
    }
    bloque.append(lista);
    return bloque;
  }

  function dibujarExportacion(id) {
    if (!UUID.test(id)) {
      return null;
    }
    const bloque = elemento("p", "exportar", "Descargar el informe: ");
    for (const [formato, nombre] of [["html", "HTML"], ["json", "JSON"]]) {
      const enlace = elemento("a", "enlace-boton", nombre);
      enlace.setAttribute("href", RUTA + "/" + id + "/exportar?formato=" + formato);
      enlace.setAttribute("download", "celada-" + id + "." + formato);
      bloque.append(enlace);
    }
    return bloque;
  }

  function dibujarInforme(informe) {
    const titulo = elemento("h2", "resultado__titulo", "Resultado del análisis");
    titulo.setAttribute("tabindex", "-1");

    const nota = elemento("div", "nota-grande" + claseDeNota(informe.nota));
    nota.setAttribute("role", "img");
    nota.setAttribute(
      "aria-label",
      "Nota " + (NOTAS.includes(informe.nota) ? informe.nota : "desconocida"),
    );
    nota.textContent = informe.nota;

    const datos = elemento("div", "resultado__datos");
    datos.append(
      elemento("p", "puntuacion", informe.puntuacion + " de 100 puntos"),
      elemento("p", "resultado__url", informe.url_final),
    );
    if (informe.tope_aplicado) {
      datos.append(
        elemento("p", "tope", "Nota limitada: " + informe.tope_aplicado),
      );
    }
    if (informe.desde_cache) {
      datos.append(
        elemento(
          "p",
          "ayuda",
          "Informe reciente reutilizado: no se ha vuelto a conectar con la web.",
        ),
      );
    }

    const cabecera = elemento("div", "resultado__cabecera");
    cabecera.append(nota, datos);

    const resumen = elemento("ul", "resumen");
    for (const [cantidad, singular, varios] of [
      [informe.resumen.correctas, "correcta", "correctas"],
      [informe.resumen.mejorables, "mejorable", "mejorables"],
      [informe.resumen.con_fallos, "con fallos", "con fallos"],
    ]) {
      resumen.append(elemento("li", "", plural(cantidad, singular, varios)));
    }

    const [filtros, lista] = dibujarComprobaciones(informe.resultados);
    const partes = [titulo, cabecera];
    const exportacion = dibujarExportacion(informe.id);
    if (exportacion) {
      partes.push(exportacion);
    }
    if (informe.evolucion) {
      partes.push(dibujarEvolucion(informe, informe.evolucion));
    }
    partes.push(
      resumen,
      elemento("h2", "", "Comprobaciones"),
      filtros,
      lista,
    );
    resultado.replaceChildren(...partes);
    resultado.hidden = false;
    mostrarEstado(
      "Análisis completado: nota " +
        informe.nota +
        ", " +
        informe.puntuacion +
        " de 100 puntos.",
    );
    titulo.focus();
  }

  // --- Envío ----------------------------------------------------------------

  function empezar() {
    enCurso = true;
    boton.disabled = true;
    resultado.hidden = true;
    resultado.replaceChildren();
    resultado.setAttribute("aria-busy", "true");
    mostrarCarga();
  }

  function terminar() {
    enCurso = false;
    boton.disabled = false;
    resultado.setAttribute("aria-busy", "false");
  }

  async function analizar(evento) {
    evento.preventDefault();
    if (enCurso) {
      return;
    }
    const direccion = campo.value.trim();
    if (!direccion) {
      mostrarError("Escribe la dirección de la web que quieres analizar.");
      campo.focus();
      return;
    }
    empezar();
    try {
      const respuesta = await fetch(RUTA, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
        },
        body: JSON.stringify({ url: direccion }),
        signal: AbortSignal.timeout(TIEMPO_MAXIMO_MS),
      });
      if (!respuesta.ok) {
        mostrarError(mensajeDeError(respuesta));
        return;
      }
      dibujarInforme(await respuesta.json());
    } catch (error) {
      mostrarError(mensajeDeFallo(error));
    } finally {
      terminar();
    }
  }

  formulario.addEventListener("submit", analizar);
})();
