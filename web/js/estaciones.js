// La API vive en el plan gratuito de Render, que duerme el servidor tras un rato
// sin uso. La primera petición mientras despierta (~1 min) puede fallar o colgarse,
// así que reintentamos con espera creciente durante un par de minutos antes de rendirnos.
const REINTENTOS_ESTACIONES = 8;
const TIMEOUT_PETICION_MS = 20000;

async function pedirEstaciones(){
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), TIMEOUT_PETICION_MS);
  try{
    const resp = await fetch(API + '/estaciones', {signal: ctrl.signal});
    if(!resp.ok){
      let detalle = resp.status;
      try{ detalle = (await resp.json()).detail || detalle; }catch{}
      throw new Error(detalle);
    }
    return await resp.json();
  }finally{ clearTimeout(t); }
}

async function cargarEstaciones(){
  const sel = $('estacion');
  let ultimoError;
  for(let intento = 1; intento <= REINTENTOS_ESTACIONES; intento++){
    try{
      const lista = await pedirEstaciones();
      sel.innerHTML = '<option value="">— elige una estación —</option>';
      for(const e of lista){
        const op = document.createElement('option');
        op.value = e.id;
        op.textContent = e.nombre + (e.concello ? ` (${e.concello})` : '');
        sel.appendChild(op);
      }
      return;
    }catch(err){
      ultimoError = err;
      sel.innerHTML = `<option>despertando el servidor… (intento ${intento + 1}, puede tardar ~1 min)</option>`;
      await new Promise(r => setTimeout(r, Math.min(2000 * intento, 10000)));
    }
  }
  sel.innerHTML = '<option>sin estaciones</option>';
  const pista = location.hostname === 'localhost'
    ? ' — ¿está la API corriendo en el puerto 8000?'
    : ' — el servidor no respondió; recarga la página en un momento.';
  mostrarError('No pude cargar las estaciones: ' + (ultimoError?.name === 'AbortError' ? 'tiempo agotado' : ultimoError?.message) + pista);
}
