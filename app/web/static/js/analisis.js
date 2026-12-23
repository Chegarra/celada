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
    return tarjeta;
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

    const lista = elemento("ul", "tarjetas");
    for (const item of informe.resultados) {
      const celda = elemento("li");
      celda.append(dibujarTarjeta(item));
      lista.append(celda);
    }

    resultado.replaceChildren(
      titulo,
      cabecera,
      resumen,
      elemento("h2", "", "Comprobaciones"),
      lista,
    );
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
