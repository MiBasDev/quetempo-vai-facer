const API = location.hostname === 'localhost' ? 'http://localhost:8000' : 'https://quetempo-vai-facer.onrender.com';
const $ = id => document.getElementById(id);

const nombresFeature = f => f
  .replace('TA_AVG_1.5m','temp. media').replace('TA_MAX_1.5m','temp. máx.')
  .replace('TA_MIN_1.5m','temp. mín.').replace('PP_SUM_1.5m','lluvia')
  .replace('HR_AVG_1.5m','humedad').replace('VV_AVG_2m','viento')
  .replace('_lag1',' (ayer)').replace('_lag2',' (hace 2 días)').replace('_lag7',' (hace 7 días)')
  .replace('media_7d','media semanal').replace('sin_anual','estación del año (sen)')
  .replace('cos_anual','estación del año (cos)');

function mostrarError(msg){
  $('error').textContent = msg;
  $('error').style.display = 'block';
  $('cargando').style.display = 'none';
}
