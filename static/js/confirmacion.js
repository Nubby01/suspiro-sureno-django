(function () {
  var ICONOS = {
    basura:
      '<svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true" focusable="false">' +
        '<path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" d="M4 7h16M9 7V5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2m2 0v12a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V7h12Z"/>' +
        '<path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" d="M10 11v6M14 11v6"/>' +
      '</svg>',
    caja:
      '<svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true" focusable="false">' +
        '<path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/>' +
        '<path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" d="M3.3 7 12 12l8.7-5M12 22V12"/>' +
      '</svg>',
    check:
      '<svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true" focusable="false">' +
        '<circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="1.8"/>' +
        '<path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" d="m8.5 12.5 2.5 2.5 4.5-5"/>' +
      '</svg>',
    rechazo:
      '<svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true" focusable="false">' +
        '<circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="1.8"/>' +
        '<path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" d="m9 9 6 6M15 9l-6 6"/>' +
      '</svg>',
    aviso:
      '<svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true" focusable="false">' +
        '<path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" d="M12 3 2 20h20L12 3Z"/>' +
        '<path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" d="M12 10v4M12 17h.01"/>' +
      '</svg>',
  };

  var dialogo = document.createElement("dialog");
  dialogo.className = "confirmacion-panel";
  dialogo.setAttribute("aria-labelledby", "confirmacion-panel-titulo");
  dialogo.setAttribute("aria-describedby", "confirmacion-panel-detalle confirmacion-panel-aviso");
  dialogo.innerHTML =
    '<form method="dialog" class="confirmacion-panel__caja">' +
      '<button type="submit" value="cancelar" class="confirmacion-panel__cerrar" aria-label="Cerrar">×</button>' +
      '<div class="confirmacion-panel__icono" data-confirm-icono aria-hidden="true">' + ICONOS.basura + '</div>' +
      '<h2 id="confirmacion-panel-titulo"></h2>' +
      '<p id="confirmacion-panel-detalle" class="confirmacion-panel__detalle"></p>' +
      '<div class="confirmacion-panel__resumen" data-confirm-resumen hidden>' +
        '<div class="confirmacion-panel__dato"><span>Cotización</span><strong data-resumen-codigo></strong></div>' +
        '<div class="confirmacion-panel__dato"><span>Cliente</span><strong data-resumen-cliente></strong></div>' +
        '<div class="confirmacion-panel__total"><span>Total</span><strong data-resumen-total></strong></div>' +
      '</div>' +
      '<div class="confirmacion-panel__ficha" data-confirm-ficha hidden>' +
        '<strong data-ficha-nombre></strong>' +
        '<span data-ficha-meta></span>' +
      '</div>' +
      '<p id="confirmacion-panel-aviso" class="confirmacion-panel__aviso"></p>' +
      '<div class="confirmacion-panel__acciones">' +
        '<button type="submit" value="cancelar" class="ui-boton ui-boton--contorno" data-confirm-volver>Cancelar</button>' +
        '<button type="submit" value="aceptar" class="ui-boton ui-boton--peligro" data-confirm-aceptar>Eliminar</button>' +
      '</div>' +
    '</form>';
  document.body.appendChild(dialogo);

  var titulo = dialogo.querySelector("#confirmacion-panel-titulo");
  var detalle = dialogo.querySelector("#confirmacion-panel-detalle");
  var aviso = dialogo.querySelector("#confirmacion-panel-aviso");
  var icono = dialogo.querySelector("[data-confirm-icono]");
  var resumen = dialogo.querySelector("[data-confirm-resumen]");
  var resumenCodigo = dialogo.querySelector("[data-resumen-codigo]");
  var resumenCliente = dialogo.querySelector("[data-resumen-cliente]");
  var resumenTotal = dialogo.querySelector("[data-resumen-total]");
  var ficha = dialogo.querySelector("[data-confirm-ficha]");
  var fichaNombre = dialogo.querySelector("[data-ficha-nombre]");
  var fichaMeta = dialogo.querySelector("[data-ficha-meta]");
  var volver = dialogo.querySelector("[data-confirm-volver]");
  var aceptar = dialogo.querySelector("[data-confirm-aceptar]");
  var pendiente = null;

  function textosPorDefecto(accion, nombre) {
    var mapa = {
      eliminar: {
        titulo: "¿Eliminar " + nombre + "?",
        detalle: "Estás a punto de eliminar " + nombre + ".",
        etiqueta: "Eliminar",
        volver: "Cancelar",
        tono: "peligro",
        icono: "basura",
      },
      quitar: {
        titulo: "¿Quitar producto?",
        detalle: "Se quitará " + nombre + " de tu cotización. Podrás volver a agregarlo desde el catálogo.",
        etiqueta: "Quitar producto",
        volver: "Cancelar",
        tono: "peligro",
        icono: "basura",
      },
      borrar: {
        titulo: "¿Eliminar " + nombre + "?",
        detalle: "Estás a punto de eliminar " + nombre + ".",
        etiqueta: "Eliminar",
        volver: "Cancelar",
        tono: "peligro",
        icono: "basura",
      },
      convertir: {
        titulo: "¿Convertir en pedido?",
        detalle: "Se creará un pedido asociado a esta cotización, según las condiciones acordadas.",
        etiqueta: "Crear pedido",
        volver: "Cancelar",
        tono: "principal",
        icono: "caja",
      },
      confirmar: {
        titulo: "¿Confirmar cotización?",
        detalle: "La cotización quedará confirmada con los precios acordados.",
        etiqueta: "Confirmar",
        volver: "Cancelar",
        tono: "principal",
        icono: "check",
      },
      rechazar: {
        titulo: "¿Rechazar cotización?",
        detalle: "Estás a punto de rechazar la cotización " + nombre + ".",
        etiqueta: "Rechazar cotización",
        volver: "Cancelar",
        tono: "peligro",
        icono: "rechazo",
      },
      cancelar: {
        titulo: "¿Cancelar cotización?",
        detalle: "Estás a punto de cancelar la cotización " + nombre + ".",
        etiqueta: "Cancelar cotización",
        volver: "Volver",
        tono: "cancelar",
        icono: "aviso",
      },
      desactivar: {
        titulo: "¿Desactivar " + nombre + "?",
        detalle: "Estás a punto de desactivar " + nombre + ". Revisa si existen recetas o procesos de producción que dependan de este registro.",
        etiqueta: "Desactivar",
        volver: "Cancelar",
        tono: "principal",
        icono: "aviso",
      },
    };
    return mapa[accion] || {
      titulo: "¿Confirmar acción?",
      detalle: "Estás a punto de continuar con " + nombre + ".",
      etiqueta: "Continuar",
      volver: "Cancelar",
      tono: "peligro",
      icono: "basura",
    };
  }

  function pintarDetalle(detalleTexto, nombre) {
    detalle.textContent = "";
    if (nombre && detalleTexto.indexOf(nombre) !== -1) {
      var partes = detalleTexto.split(nombre);
      if (partes.length === 2) {
        detalle.appendChild(document.createTextNode(partes[0]));
        var fuerte = document.createElement("strong");
        fuerte.textContent = nombre;
        detalle.appendChild(fuerte);
        detalle.appendChild(document.createTextNode(partes[1]));
        return;
      }
    }
    detalle.textContent = detalleTexto;
  }

  function pintarIcono(clave) {
    icono.innerHTML = ICONOS[clave] || ICONOS.basura;
    icono.className = "confirmacion-panel__icono confirmacion-panel__icono--" + (clave || "basura");
  }

  function pintarResumen(boton) {
    var fichaTitulo = (boton.getAttribute("data-confirm-ficha-nombre") || "").trim();
    var fichaDetalle = (boton.getAttribute("data-confirm-ficha-meta") || "").trim();
    if (fichaTitulo || fichaDetalle) {
      resumen.hidden = true;
      fichaNombre.textContent = fichaTitulo || "—";
      fichaMeta.textContent = fichaDetalle || "";
      fichaMeta.hidden = !fichaDetalle;
      ficha.hidden = false;
      return;
    }
    ficha.hidden = true;
    var codigo = (boton.getAttribute("data-confirm-codigo") || "").trim();
    var cliente = (boton.getAttribute("data-confirm-cliente") || "").trim();
    var total = (boton.getAttribute("data-confirm-total") || "").trim();
    if (!codigo && !cliente && !total) {
      resumen.hidden = true;
      return;
    }
    resumenCodigo.textContent = codigo || "—";
    resumenCliente.textContent = cliente || "—";
    resumenTotal.textContent = total || "—";
    resumen.hidden = false;
  }

  function abrirConfirmacion(boton) {
    var accion = (
      boton.getAttribute("data-confirm-accion") ||
      boton.getAttribute("value") ||
      ""
    ).toLowerCase();
    if (boton.hasAttribute("name") && boton.getAttribute("name") === "quitar") {
      accion = "quitar";
    }
    var nombre = (boton.getAttribute("data-confirm-nombre") || "este registro").trim();
    var base = textosPorDefecto(accion, nombre);
    var tituloTexto = boton.getAttribute("data-confirm-titulo") || base.titulo;
    var detalleTexto = boton.getAttribute("data-confirm-detalle") || base.detalle;
    var avisoTexto = boton.getAttribute("data-confirm-aviso");
    if (avisoTexto === null) {
      avisoTexto = accion === "quitar" ? "" : "Esta acción no se puede deshacer.";
    }
    var etiqueta = boton.getAttribute("data-confirm-etiqueta") || base.etiqueta;
    var tono = boton.getAttribute("data-confirm-tono") || base.tono;
    var iconoClave = boton.getAttribute("data-confirm-icono") || base.icono;

    titulo.textContent = tituloTexto;
    pintarDetalle(detalleTexto, nombre);
    pintarIcono(iconoClave);
    pintarResumen(boton);
    aviso.textContent = avisoTexto;
    aviso.hidden = !avisoTexto;
    volver.textContent = base.volver;
    aceptar.textContent = etiqueta;
    aceptar.classList.remove(
      "ui-boton--peligro",
      "ui-boton--cancelar",
      "ui-boton--aviso",
      "ui-boton--principal",
      "confirmacion-panel__aceptar--oscuro"
    );
    if (tono === "cancelar") aceptar.classList.add("ui-boton--cancelar");
    else if (tono === "principal") {
      aceptar.classList.add("ui-boton--principal", "confirmacion-panel__aceptar--oscuro");
    } else aceptar.classList.add("ui-boton--peligro");

    if (typeof dialogo.showModal !== "function") {
      return window.confirm(tituloTexto + "\n\n" + detalleTexto + (avisoTexto ? "\n" + avisoTexto : ""));
    }
    dialogo.showModal();
    window.setTimeout(function () {
      volver.focus();
    }, 0);
    return null;
  }

  function confirmarYEnviar(boton) {
    boton.setAttribute("data-confirm-ok", "1");
    if (boton.form && typeof boton.form.requestSubmit === "function") {
      boton.form.requestSubmit(boton);
    } else {
      boton.click();
    }
  }

  dialogo.addEventListener("close", function () {
    var boton = pendiente;
    pendiente = null;
    if (!boton || dialogo.returnValue !== "aceptar") return;
    confirmarYEnviar(boton);
  });

  dialogo.addEventListener("click", function (evento) {
    if (evento.target !== dialogo) return;
    dialogo.close("cancelar");
  });

  document.addEventListener(
    "click",
    function (evento) {
      var boton = evento.target.closest("[data-confirm], [data-confirm-titulo]");
      if (!boton) return;
      if (boton.getAttribute("data-confirm-ok") === "1") {
        boton.removeAttribute("data-confirm-ok");
        return;
      }
      if (!boton.hasAttribute("data-confirm") && !boton.hasAttribute("data-confirm-titulo")) return;
      evento.preventDefault();
      evento.stopPropagation();
      if (boton.form && typeof boton.form.reportValidity === "function" && !boton.form.reportValidity()) {
        return;
      }
      pendiente = boton;
      var resultado = abrirConfirmacion(boton);
      if (resultado === true) {
        pendiente = null;
        confirmarYEnviar(boton);
      } else if (resultado === false) {
        pendiente = null;
      }
    },
    true
  );
})();
