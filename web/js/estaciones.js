// La API vive en el plan gratuito de Render, que duerme el servidor tras un rato
// sin uso. La primera petición mientras despierta (~1 min) puede fallar o colgarse,
// así que reintentamos con espera creciente durante un par de minutos antes de rendirnos.
// Si la API SÍ contesta con un motivo (p. ej. MeteoGalicia caída), no tiene sentido
// insistir: se enseña ese mensaje con el botón de reintentar.
const REINTENTOS_ESTACIONES = 8;
const TIMEOUT_PETICION_MS = 20000;

async function cargarEstaciones(){
  const sel = $('estacion');
  sel.disabled = true;
  sel.innerHTML = '<option>cargando estaciones…</option>';
  $('error').style.display = 'none';
  let ultimoError;
  for(let intento = 1; intento <= REINTENTOS_ESTACIONES; intento++){
    try{
      const lista = await pedir(API + '/estaciones', TIMEOUT_PETICION_MS);
      sel.innerHTML = '<option value="">— elige una estación —</option>';
      for(const e of lista){
        const op = document.createElement('option');
        op.value = e.id;
        op.textContent = e.nombre + (e.concello ? ` (${e.concello})` : '');
        sel.appendChild(op);
      }
      sel.disabled = false;
      return;
    }catch(err){
      ultimoError = err;
      if(err.humano && err.message !== MENSAJE_SIN_SERVIDOR) break; // la API ha explicado qué pasa
      sel.innerHTML = `<option>despertando el servidor… (intento ${intento + 1}, puede tardar ~1 min)</option>`;
      await new Promise(r => setTimeout(r, Math.min(2000 * intento, 10000)));
    }
  }
  sel.innerHTML = '<option>estaciones no disponibles</option>';
  const pista = location.hostname === 'localhost' && ultimoError?.message === MENSAJE_SIN_SERVIDOR
    ? ' ¿Está la API corriendo en el puerto 8000?'
    : '';
  mostrarError((ultimoError?.message || '') + pista, cargarEstaciones);
}
