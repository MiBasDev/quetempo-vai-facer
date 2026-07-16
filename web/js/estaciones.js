async function cargarEstaciones(){
  try{
    const resp = await fetch(API + '/estaciones');
    if(!resp.ok) throw new Error((await resp.json()).detail || resp.status);
    const lista = await resp.json();
    const sel = $('estacion');
    sel.innerHTML = '<option value="">— elige una estación —</option>';
    for(const e of lista){
      const op = document.createElement('option');
      op.value = e.id;
      op.textContent = e.nombre + (e.concello ? ` (${e.concello})` : '');
      sel.appendChild(op);
    }
  }catch(err){ mostrarError('No pude cargar las estaciones: ' + err.message + ' — ¿está la API corriendo en el puerto 8000?'); }
}
