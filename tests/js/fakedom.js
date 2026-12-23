"use strict";
// DOM falso mínimo para probar `analisis.js` sin navegador ni dependencias.
// Cualquier intento de insertar HTML como cadena falla, para que un test
// detecte el uso de `innerHTML` y similares (especificación 8.2).

const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");

const SCRIPT = path.join(
  __dirname, "..", "..", "app", "web", "static", "js", "analisis.js",
);

class Text {
  constructor(data) {
    this.data = String(data);
  }
  get textContent() {
    return this.data;
  }
}

class Node {
  constructor(tag, document) {
    this.tag = tag;
    this.ownerDocument = document;
    this.children = [];
    this.attributes = {};
    this.listeners = {};
    this.className = "";
    this.hidden = false;
    this.disabled = false;
    this.value = "";
  }

  get textContent() {
    return this.children.map((child) => child.textContent).join("");
  }

  set textContent(value) {
    this.children = [new Text(value)];
  }

  append(...items) {
    for (const item of items) {
      this.children.push(typeof item === "string" ? new Text(item) : item);
    }
  }

  replaceChildren(...items) {
    this.children = [];
    this.append(...items);
  }

  setAttribute(name, value) {
    this.attributes[name] = String(value);
  }

  getAttribute(name) {
    return name in this.attributes ? this.attributes[name] : null;
  }

  removeAttribute(name) {
    delete this.attributes[name];
  }

  addEventListener(type, listener) {
    (this.listeners[type] ||= []).push(listener);
  }

  // Lanza el evento y devuelve lo que devuelven los manejadores (promesas).
  dispatch(type, event = {}) {
    const fired = { preventDefault() { this.prevented = true; }, ...event };
    const results = (this.listeners[type] || []).map((fn) => fn(fired));
    return Promise.all(results).then(() => fired);
  }

  focus() {
    this.ownerDocument.activeElement = this;
  }

  // Todos los nodos descendientes (sin texto), en orden.
  descendants() {
    return this.children.flatMap((child) =>
      child instanceof Node ? [child, ...child.descendants()] : [],
    );
  }

  find(predicate) {
    return this.descendants().filter(predicate);
  }

  byClass(name) {
    return this.find((node) => node.className.split(" ").includes(name));
  }

  byTag(tag) {
    return this.find((node) => node.tag === tag);
  }
}

for (const name of ["innerHTML", "outerHTML"]) {
  Object.defineProperty(Node.prototype, name, {
    get() { throw new Error(`${name} no está permitido`); },
    set() { throw new Error(`${name} no está permitido`); },
  });
}
for (const name of ["insertAdjacentHTML", "write"]) {
  Node.prototype[name] = () => { throw new Error(`${name} no está permitido`); };
}

class FakeDocument {
  constructor() {
    this.byId = {};
    this.activeElement = null;
    this.created = [];
  }

  createElement(tag) {
    const node = new Node(tag, this);
    this.created.push(node);
    return node;
  }

  add(tag, id, attributes = {}) {
    const node = this.createElement(tag);
    node.setAttribute("id", id);
    Object.entries(attributes).forEach(([k, v]) => node.setAttribute(k, v));
    this.byId[id] = node;
    return node;
  }

  getElementById(id) {
    return this.byId[id] || null;
  }
}

// Respuesta falsa de `fetch`.
function respuesta(status, cuerpo, cabeceras = {}) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => cabeceras[name.toLowerCase()] ?? null },
    json: async () => {
      if (cuerpo instanceof Error) throw cuerpo;
      return cuerpo;
    },
  };
}

// Carga la página falsa y ejecuta `analisis.js` como un script clásico.
// `fetchImpl` recibe (ruta, opciones) y devuelve una respuesta falsa.
function cargar(fetchImpl, navegador) {
  const document = new FakeDocument();
  const formulario = document.add("form", "formulario");
  const campo = document.add("input", "url");
  const boton = document.add("button", "analizar");
  const estado = document.add("div", "estado");
  const resultado = document.add("section", "resultado");
  resultado.hidden = true;
  const llamadas = [];
  const copiados = [];
  const contexto = {
    navigator: navegador || {
      clipboard: { writeText: async (texto) => { copiados.push(texto); } },
    },
    document,
    fetch: (ruta, opciones) => {
      llamadas.push({ ruta, opciones });
      return fetchImpl(ruta, opciones);
    },
    AbortSignal: { timeout: (ms) => ({ timeout: ms }) },
  };
  vm.runInNewContext(fs.readFileSync(SCRIPT, "utf8"), contexto, {
    filename: "analisis.js",
  });
  return {
    document, formulario, campo, boton, estado, resultado, llamadas, copiados,
  };
}

module.exports = { cargar, respuesta, SCRIPT };
