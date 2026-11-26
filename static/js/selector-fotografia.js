(function () {
  var raiz = document.querySelector("[data-foto-selector]");
  if (!raiz) return;

  var etiqueta = raiz.querySelector("[data-foto-etiqueta]");
  var detalle = raiz.querySelector("[data-foto-detalle]");
  var vista = raiz.querySelector("[data-foto-vista]");
  var archivo = raiz.querySelector('input[type="file"]');
  var radios = raiz.querySelectorAll('input[type="radio"]');
  var notaArchivo = raiz.querySelector("[data-foto-archivo]");
  var nombreRadio = radios.length ? radios[0].name : "";

  function iconoPlaceholder() {
    return (
      '<span class="foto-selector__icono" aria-hidden="true" data-foto-placeholder>' +
      '<svg viewBox="0 0 24 24" width="28" height="28" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">' +
      '<rect x="3" y="5" width="18" height="14" rx="2"></rect>' +
      '<circle cx="8.5" cy="10" r="1.5"></circle>' +
      '<path d="M21 16l-5.5-5.5L7 19"></path>' +
      "</svg></span>"
    );
  }

  function mostrarImagen(src, nombre) {
    if (!vista) return;
    vista.innerHTML =
      '<img src="' +
      src +
      '" alt="" width="72" height="48" data-foto-preview>';
    if (etiqueta) etiqueta.textContent = "Fotografía seleccionada";
    if (detalle) detalle.textContent = nombre || "Imagen lista para guardar";
  }

  function mostrarVacio() {
    if (!vista) return;
    vista.innerHTML = iconoPlaceholder();
    if (etiqueta) etiqueta.textContent = "Elegir fotografía";
    if (detalle) detalle.textContent = "Catálogo existente o subir desde el dispositivo";
  }

  function sincronizarRadio() {
    var elegido = nombreRadio
      ? raiz.querySelector('input[type="radio"][name="' + nombreRadio + '"]:checked')
      : null;
    if (!elegido) {
      mostrarVacio();
      return;
    }
    if (archivo && archivo.files && archivo.files.length) return;
    var src = elegido.getAttribute("data-foto-src");
    var nombre = elegido.getAttribute("data-foto-nombre");
    if (src) {
      mostrarImagen(src, nombre || "");
    } else {
      mostrarVacio();
    }
  }

  radios.forEach(function (radio) {
    radio.addEventListener("change", function () {
      if (archivo) archivo.value = "";
      if (notaArchivo) notaArchivo.textContent = "JPG, PNG o WEBP · máx. 5 MB";
      sincronizarRadio();
    });
  });

  if (archivo) {
    archivo.addEventListener("change", function () {
      if (!archivo.files || !archivo.files.length) {
        if (notaArchivo) notaArchivo.textContent = "JPG, PNG o WEBP · máx. 5 MB";
        sincronizarRadio();
        return;
      }
      var file = archivo.files[0];
      if (notaArchivo) notaArchivo.textContent = file.name;
      if (etiqueta) etiqueta.textContent = "Archivo listo para subir";
      if (detalle) detalle.textContent = file.name;
      if (window.URL && file.type.indexOf("image/") === 0) {
        var url = URL.createObjectURL(file);
        mostrarImagen(url, file.name);
      }
    });
  }
})();
