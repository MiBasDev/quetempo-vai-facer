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

function mostrarError(msg){
  $('error').textContent = msg;
  $('error').style.display = 'block';
  $('cargando').style.display = 'none';
}
