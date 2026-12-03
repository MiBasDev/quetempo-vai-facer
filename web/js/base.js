const API = location.hostname === 'localhost' ? 'http://localhost:8000' : 'https://quetempo-vai-facer.onrender.com';
const $ = id => document.getElementById(id);

const VARS = {'TA_AVG_1.5m':'temp. media','TA_MAX_1.5m':'temp. máx.','TA_MIN_1.5m':'temp. mín.',
  'PP_SUM_1.5m':'lluvia','HR_AVG_1.5m':'humedad','VV_AVG_2m':'viento'};
const ESPECIALES = {
  media_3d:'media 3 días', media_7d:'media semanal', media_14d:'media 2 semanas', media_30d:'media del mes',
  tend_1d:'cambio desde ayer', tend_3d:'cambio en 3 días', anomalia_30d:'anomalía sobre el mes',
  amplitud:'amplitud térmica de hoy', sin_anual:'época del año (sen)', cos_anual:'época del año (cos)',
};
const nombresFeature = f => {
  if (ESPECIALES[f]) return ESPECIALES[f];
  const m = f.match(/^(.*?)(?:_lag(\d+))?$/);
  const nombre = VARS[m[1]] || m[1];
  const lag = m[2];
  return nombre + (!lag ? ' (hoy)' : lag === '1' ? ' (ayer)' : ` (hace ${lag} días)`);
};

// Mensaje para personas (nunca un "500" a pelo) y, si se puede, un botón
// para volver a intentarlo sin recargar la página.
const MENSAJE_SIN_SERVIDOR = 'No consigo hablar con el servidor de la app. Si llevaba un rato parado '
  + 'puede estar despertándose (tarda hasta un minuto): vuelve a intentarlo enseguida.';

function mostrarError(msg, reintentar){
  const caja = $('error');
  caja.innerHTML = '';
  const p = document.createElement('p');
  p.textContent = msg || 'Algo ha fallado. Vuelve a intentarlo en un momento.';
  caja.appendChild(p);
  if(reintentar){
    const b = document.createElement('button');
    b.type = 'button';
    b.textContent = 'volver a intentarlo ↻';
    b.addEventListener('click', () => { caja.style.display = 'none'; reintentar(); });
    caja.appendChild(b);
  }
  caja.style.display = 'block';
  $('cargando').style.display = 'none';
}

// fetch con tiempo límite: si el servidor no contesta, mejor decirlo que colgarse.
async function pedir(url, ms = 90000){
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), ms);
  try{
    const resp = await fetch(url, {signal: ctl.signal});
    let datos = null;
    try{ datos = await resp.json(); }catch{}
    if(!resp.ok){
      const err = new Error(datos?.detail || MENSAJE_SIN_SERVIDOR);
      err.humano = true;
      throw err;
    }
    return datos;
  }catch(err){
    if(err.humano) throw err;
    throw new Error(MENSAJE_SIN_SERVIDOR); // red caída, CORS o tiempo agotado
  }finally{
    clearTimeout(t);
  }
}
