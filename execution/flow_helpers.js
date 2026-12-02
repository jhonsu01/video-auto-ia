// Ayudantes para automatizar Google Flow (flow.google.com) desde la extension Claude in Chrome.
// Capa 3 (Ejecucion). Pegar TODO este archivo con javascript_tool en la pestana del proyecto de Flow.
// Se pierden al recargar la pagina: volver a pegarlos despues de cada recarga o navegacion.
//
// Flujo por escena (ver directives/video_flow_omni.md):
//   1. __flowAttachInput()            -> abre "Iniciar" > "Subir contenido" y deja visible el <input type=file>
//      luego: find("claude file input") + file_upload(ref, [rutas .png])   (varios archivos a la vez)
//   2. __flowOpenStart(); await __flowPick('nombre.png')   -> pone el fotograma inicial
//   3. clic en la caja "¿Que quieres crear?" + computer.type(prompt)        (type admite tildes y signos)
//   4. __flowSubmit()                                       -> lanza la generacion
//   5. Duracion: abrir "Boton de configuracion" y __flowSetDuration(indice)  (5 = 8 s, 7 = 10 s, 12 = 15 s)
//   6. Descarga (SOLO con permiso explicito del usuario): abrir un video y __dlAll(n)
//
// Nota: __flowPick puede devolver 'sin boton' cuando el fotograma ya estaba seleccionado: comprobar la
// miniatura junto a "Finalizar" con un zoom antes de lanzar.

window.__flowOpenStart = () => {
  const b = [...document.querySelectorAll('button')].find(x => x.textContent.trim() === 'Iniciar');
  if (!b) return 'no';
  b.click();
  return 'ok';
};

window.__flowPick = async (name) => {
  const o = [...document.querySelectorAll('[role=option]')].find(e => e.textContent.trim().endsWith(name));
  if (!o) return 'sin opcion ' + name;
  o.click();
  await new Promise(r => setTimeout(r, 800));
  const b = [...document.querySelectorAll('button')].find(x => x.textContent.trim() === 'Agregar a la instrucción');
  if (!b) return 'sin boton';
  b.click();
  return 'ok';
};

window.__flowSubmit = () => {
  const b = [...document.querySelectorAll('button')].find(
    x => x.getAttribute('aria-label') === 'Iniciar generación' || x.textContent.trim() === 'Iniciar generación');
  if (!b) return 'no';
  if (b.disabled) return 'disabled';
  b.click();
  return 'ok';
};

// Flow no crea el <input type=file> hasta que se pulsa "Subir contenido" y lo abre con .click()
// (dialogo nativo que el agente no puede usar). Se intercepta .click() para dejarlo en el DOM con
// aria-label "claude file input" y luego se usa la herramienta file_upload sobre ese ref.
window.__flowAttachInput = async () => {
  if (!window.__origClick) {
    window.__origClick = HTMLInputElement.prototype.click;
    HTMLInputElement.prototype.click = function () {
      if (this.type === 'file') {
        this.id = 'claude-file-input';
        this.setAttribute('aria-label', 'claude file input');
        this.style.display = 'block';
        if (!this.isConnected) document.body.appendChild(this);
        return;
      }
      return window.__origClick.call(this);
    };
  }
  document.querySelectorAll('#claude-file-input').forEach(e => e.remove());
  let b = [...document.querySelectorAll('button')].find(x => x.textContent.includes('Subir contenido'));
  if (!b) {
    window.__flowOpenStart();
    await new Promise(r => setTimeout(r, 1500));
    b = [...document.querySelectorAll('button')].find(x => x.textContent.includes('Subir contenido'));
  }
  if (!b) return 'sin boton Subir contenido';
  b.click();
  await new Promise(r => setTimeout(r, 600));
  return [...document.querySelectorAll('input[type=file]')].map(i => i.id);
};

// Con el menu de configuracion ABIERTO: indice del deslizador de duracion (0..12).
window.__flowSetDuration = async (idx) => {
  const r = document.querySelectorAll('input[type=range]')[0];
  if (!r) return 'abre antes el Boton de configuracion';
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(r, String(idx));
  r.dispatchEvent(new Event('input', { bubbles: true }));
  r.dispatchEvent(new Event('change', { bubbles: true }));
  await new Promise(x => setTimeout(x, 500));
  return [r.value, document.body.innerText.match(/usará \d+ créditos/)?.[0]];
};

// Errores visibles en la cuadricula (rechazos de politica, "No se pudo generar el audio", ...).
window.__flowErrors = () => [...new Set([...document.querySelectorAll('div')]
  .filter(d => /^No se pudo/.test(d.innerText || '') && d.innerText.length < 400)
  .map(d => d.innerText.replace(/\n/g, ' | ')))];

// Descarga en 720p "Tamano original" los n primeros videos de la tira (los mas nuevos primero).
// Hay que tener un video ABIERTO (vista /edit/). No se espera con await: tarda mas que el limite de
// 45 s de la herramienta. Leer window.__dlLog despues y vigilar la carpeta Descargas.
window.__dlAll = async (n) => {
  const tiles = () => [...document.querySelectorAll('button')].filter(b => /^Woman/.test(b.getAttribute('aria-label') || ''));
  window.__dlLog = [];
  for (let i = 0; i < n; i++) {
    const tb = tiles()[i];
    if (!tb) { window.__dlLog.push(i + ' sin tile'); continue; }
    const name = tb.getAttribute('aria-label');
    tb.click();
    await new Promise(r => setTimeout(r, 2500));
    const d = [...document.querySelectorAll('button')].find(
      b => b.getAttribute('aria-label') === 'Descargar contenido multimedia' || b.textContent.includes('Descargar contenido multimedia'));
    if (!d) { window.__dlLog.push(i + ' sin boton'); continue; }
    d.click();
    await new Promise(r => setTimeout(r, 1000));
    const m = [...document.querySelectorAll('[role=menuitem]')].find(x => x.textContent.includes('Tamaño original'));
    if (!m) { window.__dlLog.push(i + ' sin menu (clip fallido)'); continue; }
    m.click();
    window.__dlLog.push(i + ' ' + name);
    await new Promise(r => setTimeout(r, 4000));
  }
  window.__dlLog.push('fin');
};

'flow_helpers cargados';
