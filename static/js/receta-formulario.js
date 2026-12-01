/* Filtra variantes por producto y sincroniza unidad al elegir insumo. */
(function () {
  "use strict";
  var form = document.querySelector(".producto-editar__form");
  if (!form) return;

  var producto = form.querySelector("#id_producto");
  var variante = form.querySelector("#id_variante");
  var insumo = form.querySelector("#id_insumo");
  var unidad = form.querySelector("#id_unidad");

  function refrescarSelectCalido(select) {
    if (!select) return;
    if (select._selectCalido && typeof select._selectCalido.actualizar === "function") {
      select._selectCalido.actualizar();
      return;
    }
    select.dispatchEvent(new Event("select-calido:actualizar", { bubbles: true }));
    select.dispatchEvent(new Event("change", { bubbles: true }));
  }

  function filtrarVariantes() {
    if (!producto || !variante || variante.disabled) return;
    var productoId = producto.value || "";
    var seleccionado = variante.value;
    Array.prototype.forEach.call(variante.options, function (opcion) {
      if (!opcion.value) {
        opcion.disabled = false;
        opcion.hidden = false;
        return;
      }
      var pertenece = !productoId || opcion.getAttribute("data-producto") === productoId;
      opcion.hidden = !pertenece;
      opcion.disabled = !pertenece;
    });
    if (seleccionado) {
      var actual = variante.options[variante.selectedIndex];
      if (actual && (actual.disabled || actual.hidden)) {
        variante.value = "";
      }
    }
    refrescarSelectCalido(variante);
  }

  function sincronizarUnidad() {
    if (!insumo || !unidad || unidad.disabled) return;
    var opcion = insumo.options[insumo.selectedIndex];
    if (!opcion || !opcion.value) return;
    var valor = opcion.getAttribute("data-unidad");
    if (!valor) return;
    var mapa = {
      Gramos: "g",
      Kilogramos: "kg",
      Mililitros: "ml",
      Litros: "l",
      Unidades: "unidad",
      g: "g",
      kg: "kg",
      ml: "ml",
      l: "l",
      unidad: "unidad",
    };
    var codigo = mapa[valor] || valor;
    if (Array.prototype.some.call(unidad.options, function (o) { return o.value === codigo; })) {
      unidad.value = codigo;
      refrescarSelectCalido(unidad);
    }
  }

  if (producto) producto.addEventListener("change", filtrarVariantes);
  if (insumo) insumo.addEventListener("change", sincronizarUnidad);
  filtrarVariantes();
  sincronizarUnidad();
})();
