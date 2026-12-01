/* Selectores cálidos globales: un solo listado abierto, sin buscador interno.
 * Conserva el <select> nativo (nombre, valor, validación y envío).
 */
(function () {
  'use strict';

  var activo = null;

  function normalizar(texto) {
    return String(texto || '').toLocaleLowerCase('es').normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  }

  function esLineaVacia(texto) {
    var t = String(texto || '').trim();
    return !t || /^[\s\-–—_·.]+$/.test(t);
  }

  function etiquetaDe(opcion) {
    var t = String(opcion && opcion.textContent || '').trim();
    return esLineaVacia(t) ? 'Selecciona una opción' : t;
  }

  function cerrarActivo() {
    if (activo) activo.cerrar(false);
  }

  document.querySelectorAll('select:not([multiple])').forEach(function (select, numero) {
    if (select.size > 1 || select.options.length === 0) return;
    if (select.closest('.select-calido')) return;
    var label = select.labels && select.labels[0];
    if (!label) return;
    if (!select.id) select.id = 'selector-calido-' + numero;
    if (!label.id) label.id = select.id + '-etiqueta';

    var marco = document.createElement('div');
    marco.className = 'select-calido';
    select.parentNode.insertBefore(marco, select);
    marco.appendChild(select);

    var boton = document.createElement('button');
    boton.type = 'button';
    boton.className = 'select-calido__control';
    boton.id = select.id + '-control';
    boton.setAttribute('role', 'combobox');
    boton.setAttribute('aria-haspopup', 'listbox');
    boton.setAttribute('aria-expanded', 'false');
    boton.setAttribute('aria-required', String(!!select.required));

    var texto = document.createElement('span');
    texto.id = select.id + '-texto';
    texto.className = 'select-calido__texto';
    boton.appendChild(texto);
    boton.setAttribute('aria-labelledby', label.id + ' ' + texto.id);

    var lista = document.createElement('div');
    lista.className = 'select-calido__lista';
    lista.id = select.id + '-lista';
    lista.hidden = true;
    lista.setAttribute('role', 'listbox');
    lista.setAttribute('aria-labelledby', label.id);
    boton.setAttribute('aria-controls', lista.id);

    var error = document.createElement('p');
    error.className = 'select-calido__error';
    error.id = select.id + '-error';
    error.hidden = true;
    error.setAttribute('role', 'alert');

    marco.appendChild(boton);
    // Fuera de <dialog>: en body. Dentro de dialog abierto: dentro del dialog (top layer).
    function anclarLista() {
      var dialogo = select.closest('dialog');
      var destino = dialogo && (dialogo.open || dialogo.hasAttribute('open')) ? dialogo : document.body;
      if (lista.parentNode !== destino) destino.appendChild(lista);
    }
    anclarLista();
    marco.appendChild(error);

    var items = [];
    var activoIdx = select.selectedIndex;
    var abierto = false;
    var buffer = '';
    var ultimoTipo = 0;

    Array.from(select.options).forEach(function (opcion, index) {
      var item = document.createElement('div');
      item.className = 'select-calido__opcion';
      item.id = lista.id + '-' + index;
      item.setAttribute('role', 'option');
      item.textContent = etiquetaDe(opcion);
      item.dataset.texto = normalizar(opcion.textContent);
      items.push(item);
      lista.appendChild(item);

      item.addEventListener('pointerdown', function (e) {
        e.preventDefault();
        e.stopPropagation();
      });
      item.addEventListener('click', function (e) {
        e.preventDefault();
        e.stopPropagation();
        if (item.hidden || opcion.disabled) return;
        if (esLineaVacia(opcion.textContent) && !opcion.value) return;
        elegir(index);
      });
    });

    function opcionesUtiles() {
      var out = [];
      for (var i = 0; i < items.length; i += 1) {
        var op = select.options[i];
        if (!op || op.disabled || op.hidden || items[i].hidden) continue;
        out.push(i);
      }
      return out;
    }

    function refrescarItems() {
      items.forEach(function (item, index) {
        var op = select.options[index];
        if (!op) {
          item.hidden = true;
          return;
        }
        var sinValor = !String(op.value || '');
        var linea = esLineaVacia(op.textContent);
        // En campos obligatorios el placeholder vacío no se lista; en opcionales sí (p. ej. Sin variante).
        var ocultarPlaceholder = sinValor && (select.required || linea);
        item.textContent = etiquetaDe(op);
        item.dataset.texto = normalizar(op.textContent);
        item.hidden = !!(op.hidden || op.disabled || ocultarPlaceholder);
        item.setAttribute('aria-disabled', String(!!op.disabled));
        item.setAttribute('aria-selected', String(index === select.selectedIndex));
        item.classList.toggle('select-calido__opcion--activa', abierto && index === activoIdx);
      });
    }

    function limpiarError() {
      error.hidden = true;
      boton.removeAttribute('aria-invalid');
      boton.removeAttribute('aria-describedby');
    }

    function sincronizar() {
      texto.textContent = select.selectedOptions.length
        ? etiquetaDe(select.selectedOptions[0])
        : 'Selecciona una opción';
      boton.disabled = !!select.disabled;
      refrescarItems();
      if (select.validity.valid) limpiarError();
    }

    function resaltar(index) {
      var utiles = opcionesUtiles();
      if (utiles.indexOf(index) === -1) return;
      activoIdx = index;
      items.forEach(function (item, i) {
        item.classList.toggle('select-calido__opcion--activa', i === index);
      });
      boton.setAttribute('aria-activedescendant', items[index].id);
      var item = items[index];
      if (item.offsetTop < lista.scrollTop) lista.scrollTop = item.offsetTop;
      else if (item.offsetTop + item.offsetHeight > lista.scrollTop + lista.clientHeight) {
        lista.scrollTop = item.offsetTop + item.offsetHeight - lista.clientHeight;
      }
    }

    function elegir(index) {
      if (!select.options[index] || select.options[index].disabled || items[index].hidden) return;
      if (select.selectedIndex !== index) {
        select.selectedIndex = index;
        select.dispatchEvent(new Event('input', { bubbles: true }));
        select.dispatchEvent(new Event('change', { bubbles: true }));
      }
      api.cerrar(false);
      sincronizar();
      boton.focus();
    }

    function posicionar() {
      if (!abierto) return;
      var rect = boton.getBoundingClientRect();
      var margen = 8;
      var ancho = Math.max(rect.width, 180);
      var maxAltura = Math.min(280, Math.max(120, window.innerHeight - 24));
      lista.style.width = Math.min(ancho, window.innerWidth - margen * 2) + 'px';
      lista.style.maxHeight = maxAltura + 'px';

      var left = Math.min(
        Math.max(margen, rect.left),
        window.innerWidth - lista.offsetWidth - margen
      );
      lista.style.left = left + 'px';

      var espacioAbajo = window.innerHeight - rect.bottom - margen;
      var espacioArriba = rect.top - margen;
      var haciaArriba = espacioAbajo < 140 && espacioArriba > espacioAbajo;
      if (haciaArriba) {
        var h = Math.min(maxAltura, Math.max(96, espacioArriba - 6));
        lista.style.maxHeight = h + 'px';
        lista.style.top = Math.max(margen, rect.top - lista.offsetHeight - 6) + 'px';
      } else {
        var h2 = Math.min(maxAltura, Math.max(96, espacioAbajo - 6));
        lista.style.maxHeight = h2 + 'px';
        lista.style.top = (rect.bottom + 6) + 'px';
      }
    }

    var api = {
      contiene: function (nodo) {
        return !!(nodo && (marco.contains(nodo) || lista.contains(nodo)));
      },
      actualizar: function () {
        sincronizar();
        if (abierto) posicionar();
      },
      abrir: function () {
        if (select.disabled || !boton.getClientRects().length) return;
        var utiles = opcionesUtiles();
        if (!utiles.length) {
          refrescarItems();
          utiles = opcionesUtiles();
          if (!utiles.length) return;
        }
        if (abierto) return;
        cerrarActivo();
        anclarLista();
        abierto = true;
        activo = api;
        lista.hidden = false;
        lista.classList.add('is-abierto');
        boton.setAttribute('aria-expanded', 'true');
        marco.classList.add('is-abierto');
        sincronizar();
        var base = utiles.indexOf(select.selectedIndex) >= 0 ? select.selectedIndex : utiles[0];
        resaltar(base);
        posicionar();
      },
      cerrar: function () {
        if (!abierto && lista.hidden) return;
        abierto = false;
        if (activo === api) activo = null;
        lista.hidden = true;
        lista.classList.remove('is-abierto');
        boton.setAttribute('aria-expanded', 'false');
        boton.removeAttribute('aria-activedescendant');
        marco.classList.remove('is-abierto');
        items.forEach(function (item) { item.classList.remove('select-calido__opcion--activa'); });
        sincronizar();
      },
      alternar: function () {
        if (abierto) api.cerrar();
        else api.abrir();
      }
    };

    select._selectCalido = api;

    boton.addEventListener('click', function (e) {
      e.preventDefault();
      e.stopPropagation();
      api.alternar();
    });

    boton.addEventListener('keydown', function (e) {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      var key = e.key;
      var utiles = opcionesUtiles();

      if (key === 'Escape') {
        if (!abierto) return;
        e.preventDefault();
        api.cerrar();
        return;
      }
      if (key === 'Tab') {
        if (abierto) api.cerrar();
        return;
      }
      if (key === 'Enter' || key === ' ') {
        e.preventDefault();
        if (abierto) {
          if (utiles.indexOf(activoIdx) >= 0) elegir(activoIdx);
          else api.cerrar();
        } else api.abrir();
        return;
      }
      if (key === 'ArrowDown' || key === 'ArrowUp' || key === 'Home' || key === 'End') {
        e.preventDefault();
        var ya = abierto;
        api.abrir();
        utiles = opcionesUtiles();
        if (!utiles.length) return;
        if (key === 'Home') resaltar(utiles[0]);
        else if (key === 'End') resaltar(utiles[utiles.length - 1]);
        else if (ya) {
          var pos = utiles.indexOf(activoIdx);
          if (pos < 0) resaltar(utiles[0]);
          else {
            var next = pos + (key === 'ArrowDown' ? 1 : -1);
            resaltar(utiles[Math.max(0, Math.min(next, utiles.length - 1))]);
          }
        } else if (key === 'ArrowUp') resaltar(utiles[0]);
        return;
      }
      if (key.length === 1) {
        e.preventDefault();
        var ahora = Date.now();
        buffer = ahora - ultimoTipo < 900 ? buffer + key : key;
        ultimoTipo = ahora;
        api.abrir();
        utiles = opcionesUtiles();
        var consulta = normalizar(buffer);
        var repetido = Array.from(consulta).every(function (c) { return c === consulta[0]; });
        if (repetido) consulta = consulta[0];
        var inicio = repetido ? utiles.indexOf(activoIdx) + 1 : 0;
        var orden = utiles.slice(Math.max(0, inicio)).concat(utiles.slice(0, Math.max(0, inicio)));
        for (var i = 0; i < orden.length; i += 1) {
          var idx = orden[i];
          if (normalizar(select.options[idx].textContent).indexOf(consulta) === 0) {
            resaltar(idx);
            break;
          }
        }
      }
    });

    select.addEventListener('change', sincronizar);
    select.addEventListener('select-calido:actualizar', function () { api.actualizar(); });
    select.addEventListener('invalid', function (e) {
      e.preventDefault();
      error.textContent = select.validity.valueMissing
        ? 'Elige una opción para continuar.'
        : select.validationMessage;
      error.hidden = false;
      boton.setAttribute('aria-invalid', 'true');
      boton.setAttribute('aria-describedby', error.id);
      if (!select.form || select.form.querySelector(':invalid') === select) boton.focus();
    });
    if (select.form) {
      select.form.addEventListener('reset', function () {
        api.cerrar();
        setTimeout(function () { limpiarError(); sincronizar(); }, 0);
      });
    }
    var dialogo = select.closest('dialog');
    if (dialogo) dialogo.addEventListener('close', function () { api.cerrar(); });

    select.classList.add('select-calido__nativo');
    select.tabIndex = -1;
    select.setAttribute('aria-hidden', 'true');
    label.htmlFor = boton.id;
    sincronizar();
    // Garantiza cerrado al iniciar.
    api.cerrar();
  });

  document.addEventListener('pointerdown', function (e) {
    if (!activo) return;
    if (activo.contiene(e.target)) return;
    activo.cerrar();
  }, true);

  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape' || !activo) return;
    e.preventDefault();
    var actual = activo;
    actual.cerrar();
  }, true);

  window.addEventListener('resize', function () {
    if (activo) activo.actualizar();
  });
  document.addEventListener('scroll', function () {
    if (activo) activo.actualizar();
  }, true);
})();
