function pintarResultado(d){
  $('pred').textContent = d.prediccion_manana;
  $('aviso').textContent = d.aviso || '';
  $('aviso').style.display = d.aviso ? 'block' : 'none';
  $('hoy').textContent = d.hoy;
  $('fechaBase').textContent = d.fecha_base;
  $('mejora').textContent = (d.mejora_pct>0?'+':'') + d.mejora_pct + '%';
  $('maeModelo').textContent = d.mae_modelo;
  $('maePersistencia').textContent = d.mae_persistencia;
  dibujarGrafica(d.test_fechas, d.test_real, d.test_pred);
  $('banda').textContent = d.mae_modelo;
  dibujarCurva(d.curva_arboles, d.curva_mae, d.mae_persistencia);
  const ul = $('importancia'); ul.innerHTML='';
  const maxPeso = d.importancia[0]?.peso || 1;
  for(const f of d.importancia){
    const li = document.createElement('li');
    li.innerHTML = `<span class="barra" style="width:${(f.peso/maxPeso*140).toFixed(0)}px"></span>`
                 + `${nombresFeature(f.feature)} · ${f.peso}`;
    ul.appendChild(li);
  }
  $('cargando').style.display='none';
  $('entrenamiento').style.display='none';
  $('resultado').style.display='block';
}
