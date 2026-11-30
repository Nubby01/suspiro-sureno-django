(function () {
  if (!window.HTMLDialogElement) return;
  var campos = document.querySelectorAll('input[type="date"]');
  if (!campos.length) return;

  var HOY = new Date();
  var ANIO_MIN = 2000;
  var ANIO_MAX = HOY.getFullYear() + 2;
  var ISO_MIN = ANIO_MIN + '-01-01';
  var ISO_MAX = ANIO_MAX + '-12-31';

  var modal = document.createElement('dialog');
  modal.className = 'calendario';
  modal.setAttribute('aria-labelledby', 'calendario-titulo');
  modal.innerHTML = '<header><h2 id="calendario-titulo">Seleccionar fecha</h2><button type="button" data-cerrar aria-label="Cerrar calendario">×</button></header><nav aria-label="Cambiar mes"><button type="button" data-mes="-1" aria-label="Mes anterior">‹</button><p aria-live="polite" data-periodo></p><button type="button" data-mes="1" aria-label="Mes siguiente">›</button></nav><div class="calendario__semana" aria-hidden="true"><span>L</span><span>M</span><span>X</span><span>J</span><span>V</span><span>S</span><span>D</span></div><div class="calendario__dias" role="group" aria-label="Días del mes"></div><footer><button type="button" data-hoy>Hoy</button><button type="button" data-limpiar>Quitar fecha</button></footer>';
  document.body.appendChild(modal);
  var activo, origen, mes;
  var dias = modal.querySelector('.calendario__dias');
  var formato = new Intl.DateTimeFormat('es-CL', {month:'long', year:'numeric'});
  var completo = new Intl.DateTimeFormat('es-CL', {weekday:'long', day:'numeric', month:'long', year:'numeric'});

  function iso(d) {
    return d.getFullYear() + '-' + String(d.getMonth()+1).padStart(2,'0') + '-' + String(d.getDate()).padStart(2,'0');
  }
  function fecha(s) { return s ? new Date(s + 'T12:00:00') : new Date(); }
  function limiteMin(campo) { return campo.min || ISO_MIN; }
  function limiteMax(campo) { return campo.max || ISO_MAX; }
  function permitido(valor) {
    return valor >= limiteMin(activo) && valor <= limiteMax(activo);
  }

  function isoValido(valor) {
    return /^\d{4}-\d{2}-\d{2}$/.test(valor || '');
  }

  function asegurarLimites(campo) {
    var minAttr = campo.getAttribute('min');
    var maxAttr = campo.getAttribute('max');
    if (!isoValido(minAttr) || minAttr < ISO_MIN || minAttr.slice(0, 4) < String(ANIO_MIN)) {
      campo.min = ISO_MIN;
    }
    if (!isoValido(maxAttr) || maxAttr > ISO_MAX || maxAttr < ISO_MIN || Number(maxAttr.slice(0, 4)) > ANIO_MAX) {
      campo.max = ISO_MAX;
    }
  }

  function formatearIso(valor) {
    if (!isoValido(valor)) return valor || '';
    var p = valor.split('-');
    return p[2] + '-' + p[1] + '-' + p[0];
  }

  function mensajeCampo(campo) {
    if (campo.disabled || campo.readOnly) return '';
    var valor = (campo.value || '').trim();
    if (!valor) {
      return campo.required ? 'Indica una fecha.' : '';
    }
    if (!isoValido(valor)) {
      return 'Fecha inválida. Usa el formato día-mes-año o el calendario.';
    }
    var parseada = fecha(valor);
    if (Number.isNaN(parseada.getTime()) || iso(parseada) !== valor) {
      return 'Esa fecha no existe. Revísala e inténtalo de nuevo.';
    }
    var anio = parseada.getFullYear();
    if (anio < ANIO_MIN || anio > ANIO_MAX) {
      return 'La fecha debe estar entre ' + ANIO_MIN + ' y ' + ANIO_MAX + '.';
    }
    var minimo = limiteMin(campo);
    var maximo = limiteMax(campo);
    if (valor < minimo) {
      return 'La fecha no puede ser anterior a ' + formatearIso(minimo) + '.';
    }
    if (valor > maximo) {
      return 'La fecha no puede ser posterior a ' + formatearIso(maximo) + '.';
    }
    return '';
  }

  function bandejaErrores(campo) {
    var grupo = campo.closest('[data-fechas-grupo], .cotiz-panel-filtros__fechas, .inv-mov__filtros-extra');
    if (!grupo) return null;
    var bandeja = grupo.querySelector('[data-fechas-errores]');
    if (!bandeja) {
      bandeja = document.createElement('div');
      bandeja.className = 'fechas-errores';
      bandeja.setAttribute('data-fechas-errores', '');
      bandeja.setAttribute('role', 'alert');
      grupo.appendChild(bandeja);
    }
    return bandeja;
  }

  function mostrarError(campo, mensaje) {
    var marco = campo.closest('.fecha-control');
    if (marco) {
      marco.classList.toggle('is-invalido', Boolean(mensaje));
      if (mensaje) campo.setAttribute('aria-invalid', 'true');
      else campo.removeAttribute('aria-invalid');
    }
    var bandeja = bandejaErrores(campo);
    if (bandeja) {
      var clave = campo.name || campo.id || 'fecha';
      bandeja._mensajes = bandeja._mensajes || {};
      if (mensaje) bandeja._mensajes[clave] = mensaje;
      else delete bandeja._mensajes[clave];
      var lista = Object.keys(bandeja._mensajes).map(function (k) { return bandeja._mensajes[k]; });
      // Evita mensajes duplicados idénticos.
      lista = lista.filter(function (txt, i) { return lista.indexOf(txt) === i; });
      if (lista.length) {
        bandeja.hidden = false;
        bandeja.innerHTML = lista.map(function (txt) { return '<p>' + txt + '</p>'; }).join('');
      } else {
        bandeja.hidden = true;
        bandeja.innerHTML = '';
      }
      return;
    }
    if (!marco) return;
    var aviso = marco.parentElement
      ? marco.parentElement.querySelector('[data-fecha-error][data-para="' + (campo.id || campo.name || '') + '"]')
      : null;
    if (!aviso) {
      aviso = document.createElement('p');
      aviso.className = 'fecha-control__error';
      aviso.setAttribute('data-fecha-error', '');
      aviso.setAttribute('data-para', campo.id || campo.name || '');
      aviso.setAttribute('role', 'alert');
      marco.insertAdjacentElement('afterend', aviso);
    }
    if (mensaje) {
      aviso.textContent = mensaje;
      aviso.hidden = false;
    } else {
      aviso.textContent = '';
      aviso.hidden = true;
    }
  }

  function validar(form) {
    if (!form) return true;
    var compra = form.querySelector('[name="fecha_compra"]');
    var caducidad = form.querySelector('[name="caducidad"]');
    if (compra && caducidad) {
      caducidad.min = compra.value || ISO_MIN;
    }
    var ok = true;
    Array.prototype.forEach.call(form.querySelectorAll('input[type="date"]'), function (campo) {
      asegurarLimites(campo);
      var mensaje = mensajeCampo(campo);
      if (!mensaje && compra && caducidad && campo === caducidad && compra.value && caducidad.value && caducidad.value < compra.value) {
        mensaje = 'La caducidad no puede ser anterior a la fecha de compra.';
      }
      campo.setCustomValidity(mensaje);
      mostrarError(campo, mensaje);
      if (mensaje) ok = false;
    });
    return ok;
  }

  function dibujar() {
    modal.querySelector('[data-periodo]').textContent = formato.format(mes);
    dias.replaceChildren();
    var offset = (mes.getDay()+6)%7;
    for (var i=0;i<offset;i++) dias.appendChild(document.createElement('span'));
    var total = new Date(mes.getFullYear(), mes.getMonth()+1, 0).getDate();
    for (var n=1;n<=total;n++) {
      var d = new Date(mes.getFullYear(),mes.getMonth(),n,12), valor = iso(d);
      var boton = document.createElement('button');
      boton.type='button'; boton.textContent=n; boton.dataset.fecha=valor;
      boton.disabled=!permitido(valor);
      boton.setAttribute('aria-label',completo.format(d));
      boton.setAttribute('aria-pressed',String(valor===activo.value));
      if (valor===iso(new Date())) boton.setAttribute('aria-current','date');
      dias.appendChild(boton);
    }
    modal.querySelector('[data-hoy]').disabled = !permitido(iso(new Date()));
  }
  function cerrar() { modal.close(); }
  function elegir(valor) {
    activo.value=valor;
    activo.dispatchEvent(new Event('input',{bubbles:true}));
    activo.dispatchEvent(new Event('change',{bubbles:true}));
    validar(activo.form);
    cerrar();
  }

  campos.forEach(function (campo) {
    asegurarLimites(campo);
    var marco=document.createElement('div'); marco.className='fecha-control';
    campo.before(marco); marco.appendChild(campo);
    var boton=document.createElement('button'); boton.type='button'; boton.className='fecha-control__abrir';
    var etiqueta=campo.labels.length ? campo.labels[0].textContent.trim() : 'Fecha';
    boton.setAttribute('aria-label','Abrir calendario: '+etiqueta);
    boton.setAttribute('aria-haspopup','dialog');
    boton.innerHTML='<svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 2v6m10-6v6M3 11h18M7 15h3m4 0h3m-10 3h3"/></svg>';
    marco.appendChild(boton);

    function abrir() {
      if(campo.disabled || campo.readOnly || modal.open) return;
      activo=campo; origen=boton;
      asegurarLimites(campo);
      var base = fecha(campo.value);
      if (!campo.value || campo.value < limiteMin(campo) || campo.value > limiteMax(campo)) {
        base = new Date();
      }
      if (iso(base) < limiteMin(campo)) base = fecha(limiteMin(campo));
      if (iso(base) > limiteMax(campo)) base = fecha(limiteMax(campo));
      mes=new Date(base.getFullYear(),base.getMonth(),1,12);
      modal.querySelector('h2').textContent=etiqueta;
      dibujar();modal.showModal();
      var foco=dias.querySelector('[aria-pressed="true"]:not(:disabled)') || dias.querySelector('button:not(:disabled)');
      if(foco) foco.focus();
    }

    boton.addEventListener('click', function (evento) {
      evento.preventDefault();
      abrir();
    });
    campo.addEventListener('keydown', function (evento) {
      if (evento.key === 'F4' || (evento.altKey && evento.key === 'ArrowDown')) {
        evento.preventDefault();
        abrir();
      }
    });
    campo.addEventListener('input',function () { validar(campo.form); });
    campo.addEventListener('change',function () { validar(campo.form); });
    campo.addEventListener('blur',function () { validar(campo.form); });
    if(campo.form) {
      campo.form.addEventListener('reset',function () { setTimeout(function () { validar(campo.form); },0); });
      if (!campo.form.dataset.fechaValidacion) {
        campo.form.dataset.fechaValidacion = '1';
        campo.form.addEventListener('submit', function (evento) {
          if (!validar(campo.form)) {
            evento.preventDefault();
            var invalido = campo.form.querySelector('input[type="date"]:invalid');
            if (invalido) {
              invalido.reportValidity();
              invalido.focus();
            }
          }
        });
      }
    }
    validar(campo.form);
  });

  modal.querySelector('[data-cerrar]').addEventListener('click',cerrar);
  modal.addEventListener('close',function () { if(origen) origen.focus(); });
  modal.addEventListener('click',function (e) {
    if(e.target===modal) {
      var r=modal.getBoundingClientRect();
      if(e.clientX<r.left || e.clientX>r.right || e.clientY<r.top || e.clientY>r.bottom) cerrar();
    }
    var boton=e.target.closest('[data-fecha]');
    if(boton && !boton.disabled) elegir(boton.dataset.fecha);
  });
  modal.querySelectorAll('[data-mes]').forEach(function (b) { b.addEventListener('click',function () {
    mes=new Date(mes.getFullYear(),mes.getMonth()+Number(b.dataset.mes),1,12);dibujar();
  }); });
  dias.addEventListener('keydown',function(e) {
    var cambios={ArrowLeft:-1,ArrowRight:1,ArrowUp:-7,ArrowDown:7};
    if(!e.target.dataset.fecha || !(e.key in cambios)) return;
    e.preventDefault();
    var d=fecha(e.target.dataset.fecha); d.setDate(d.getDate()+cambios[e.key]);
    if(!permitido(iso(d))) return;
    mes=new Date(d.getFullYear(),d.getMonth(),1,12);dibujar();
    dias.querySelector('[data-fecha="'+iso(d)+'"]').focus();
  });
  modal.querySelector('[data-hoy]').addEventListener('click',function () { elegir(iso(new Date())); });
  modal.querySelector('[data-limpiar]').addEventListener('click',function () { elegir(''); });
})();
