(function () {
  Array.prototype.forEach.call(document.querySelectorAll("[data-coti-linea]"), function (formulario) {
    var stepper = formulario.querySelector("[data-stepper]");
    if (!stepper) return;
    var campo = stepper.querySelector("input[name='cantidad']");
    var menos = stepper.querySelector("[data-stepper-menos]");
    var mas = stepper.querySelector("[data-stepper-mas]");
    if (!campo) return;

    function enviar() {
      if (formulario.requestSubmit) formulario.requestSubmit();
      else formulario.submit();
    }

    function ajustar(delta) {
      var actual = parseInt(campo.value, 10);
      if (!isFinite(actual)) actual = 1;
      var siguiente = Math.min(99, Math.max(1, actual + delta));
      if (siguiente === actual) return;
      campo.value = String(siguiente);
      enviar();
    }

    if (menos) menos.addEventListener("click", function () { ajustar(-1); });
    if (mas) mas.addEventListener("click", function () { ajustar(1); });
    campo.addEventListener("change", enviar);
  });

  var envio = document.getElementById("envio-cotizacion");
  if (envio) {
    function marcarCampo(entrada) {
      var caja = entrada.closest(".coti-campo");
      if (!caja) return;
      var valido = entrada.checkValidity();
      caja.classList.toggle("is-invalido", !valido);
    }

    envio.addEventListener("invalid", function (evento) {
      marcarCampo(evento.target);
    }, true);

    envio.addEventListener("submit", function () {
      Array.prototype.forEach.call(envio.querySelectorAll("input, textarea, select"), marcarCampo);
    });

    envio.addEventListener("input", function (evento) {
      if (evento.target && evento.target.matches("input, textarea, select")) {
        marcarCampo(evento.target);
      }
    });

    envio.addEventListener("change", function (evento) {
      if (evento.target && evento.target.matches("input, textarea, select")) {
        marcarCampo(evento.target);
      }
    });
  }
})();
