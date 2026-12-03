function predecir(id, forzar=false){
  $('error').style.display='none';
  $('resultado').style.display='none';
  $('entrenamiento').style.display='none';
  $('cargando').style.display='block';
  $('mensajeCarga').textContent = 'conectando con la API… (si el servidor estaba dormido, ~1 min)';
  $('barra').style.width = '0%';
  $('curvaVivo').innerHTML = '';

  const viva = {arboles: [], mae: [], persistencia: null};
  const otraVez = () => predecir(id, forzar);
  let terminado = false;
  const es = new EventSource(`${API}/entrenar/${id}${forzar?'?forzar=true':''}`);

  es.onmessage = ev => {
    const d = JSON.parse(ev.data);
    switch(d.fase){
      case 'cache':
        $('mensajeCarga').textContent = 'modelo en caché, cargando…';
        break;
      case 'aviso':
        $('mensajeCarga').textContent = d.detalle;
        break;
      case 'descarga':
        $('mensajeCarga').textContent = 'descargando 2 años de histórico de MeteoGalicia…';
        break;
      case 'features':
        $('mensajeCarga').textContent = `preparando features (${d.dias} días de datos)…`;
        break;
      case 'inicio_entrenamiento':
        viva.persistencia = d.mae_persistencia;
        $('cargando').style.display = 'none';
        $('entrenamiento').style.display = 'block';
        $('fase').textContent = `entrenando con ${d.dias_train} días · evaluando sobre ${d.dias_test} · objetivo a batir: MAE ${d.mae_persistencia} °C`;
        break;
      case 'entrenando':
        viva.arboles.push(d.arboles);
        viva.mae.push(d.mae);
        $('barra').style.width = (d.arboles/d.total*100).toFixed(0) + '%';
        $('fase').textContent = `árbol ${d.arboles}/${d.total} · MAE en test: ${d.mae} °C` +
          (viva.persistencia !== null && d.mae < viva.persistencia ? ' · ¡ya gana al baseline!' : '');
        dibujarCurva(viva.arboles, viva.mae, viva.persistencia, 'curvaVivo');
        break;
      case 'fin':
        terminado = true;
        es.close();
        pintarResultado(d);
        break;
      case 'error':
        terminado = true;
        es.close();
        mostrarError(d.detalle, otraVez);
        $('entrenamiento').style.display = 'none';
        break;
    }
  };

  es.onerror = () => {
    if(terminado) return;
    es.close();
    $('entrenamiento').style.display = 'none';
    $('cargando').style.display = 'none';
    mostrarError('Se ha cortado la conexión con el servidor mientras entrenaba. Suele ser que estaba '
      + 'despertándose (tarda hasta un minuto) o que MeteoGalicia va lenta: vuelve a intentarlo.', otraVez);
  };
}
