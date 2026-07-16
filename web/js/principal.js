$('estacion').addEventListener('change', e => e.target.value && predecir(e.target.value));
$('reentrenar').addEventListener('click', () => {
  const id = $('estacion').value;
  if(id) predecir(id, true);
});
cargarEstaciones();
