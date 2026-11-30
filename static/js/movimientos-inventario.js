(function () {
  var dialogo = document.getElementById("detalle-movimiento");
  if (!dialogo) return;

  var fecha = dialogo.querySelector("[data-mov-fecha]");
  var insumo = dialogo.querySelector("[data-mov-insumo]");
  var tipo = dialogo.querySelector("[data-mov-tipo]");
  var anterior = dialogo.querySelector("[data-mov-anterior]");
  var cantidad = dialogo.querySelector("[data-mov-cantidad]");
  var final = dialogo.querySelector("[data-mov-final]");
  var motivo = dialogo.querySelector("[data-mov-motivo]");
  var responsable = dialogo.querySelector("[data-mov-responsable]");
  var pedidoBloque = dialogo.querySelector("[data-mov-pedido-bloque]");
  var pedido = dialogo.querySelector("[data-mov-pedido]");
  var pedidoEnlace = dialogo.querySelector("[data-mov-pedido-enlace]");
  var origen = null;

  function texto(valor) {
    return (valor || "").trim() || "—";
  }

  function abrir(boton) {
    origen = boton;
    fecha.textContent = texto(boton.getAttribute("data-fecha"));
    insumo.textContent = texto(boton.getAttribute("data-insumo"));
    tipo.textContent = texto(boton.getAttribute("data-tipo"));
    anterior.textContent = texto(boton.getAttribute("data-anterior"));
    cantidad.textContent = texto(boton.getAttribute("data-movimiento"));
    cantidad.classList.toggle("is-negativa", boton.getAttribute("data-negativo") === "1");
    final.textContent = texto(boton.getAttribute("data-final"));
    motivo.textContent = texto(boton.getAttribute("data-motivo"));
    responsable.textContent = texto(boton.getAttribute("data-responsable"));

    var codigo = (boton.getAttribute("data-pedido") || "").trim();
    var url = (boton.getAttribute("data-pedido-url") || "").trim();
    if (codigo && url) {
      pedidoBloque.hidden = false;
      pedido.textContent = codigo;
      pedidoEnlace.href = url;
    } else {
      pedidoBloque.hidden = true;
      pedidoEnlace.removeAttribute("href");
    }

    if (typeof dialogo.showModal === "function") {
      dialogo.showModal();
    }
  }

  Array.prototype.forEach.call(document.querySelectorAll("[data-abrir-movimiento]"), function (boton) {
    boton.addEventListener("click", function () {
      abrir(boton);
    });
  });

  dialogo.addEventListener("click", function (evento) {
    if (evento.target !== dialogo) return;
    var rect = dialogo.getBoundingClientRect();
    if (
      evento.clientX < rect.left ||
      evento.clientX > rect.right ||
      evento.clientY < rect.top ||
      evento.clientY > rect.bottom
    ) {
      dialogo.close();
    }
  });

  dialogo.addEventListener("close", function () {
    if (origen && typeof origen.focus === "function") origen.focus();
    origen = null;
  });

  var toggle = document.querySelector("[data-mov-toggle-filtros]");
  var extra = document.getElementById("inv-mov-filtros-extra");
  if (toggle && extra) {
    toggle.addEventListener("click", function () {
      var abierto = extra.classList.toggle("is-abierto");
      toggle.setAttribute("aria-expanded", abierto ? "true" : "false");
    });
    if (extra.querySelector("select").value || extra.querySelector('input[name="desde"]').value || extra.querySelector('input[name="hasta"]').value) {
      extra.classList.add("is-abierto");
      toggle.setAttribute("aria-expanded", "true");
    }
  }
})();
