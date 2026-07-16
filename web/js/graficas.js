function dibujarGrafica(fechas, real, pred){
  const svg = $('grafica');
  const W=660, H=240, m={t:14, r:12, b:26, l:34};
  const todos = real.concat(pred);
  const min = Math.floor(Math.min(...todos))-1, max = Math.ceil(Math.max(...todos))+1;
  const x = i => m.l + i*(W-m.l-m.r)/(fechas.length-1||1);
  const y = v => H-m.b - (v-min)*(H-m.t-m.b)/(max-min||1);
  const linea = serie => serie.map((v,i)=>`${i?'L':'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join('');
  let ejes = '';
  for(let t=min; t<=max; t+=Math.ceil((max-min)/5)){
    ejes += `<line x1="${m.l}" y1="${y(t)}" x2="${W-m.r}" y2="${y(t)}" stroke="#dfe5e5"/>`
          + `<text x="${m.l-6}" y="${y(t)+3}" text-anchor="end" font-size="9" fill="#8a9797" font-family="Courier New">${t}°</text>`;
  }
  const et = i => `<text x="${x(i)}" y="${H-8}" text-anchor="middle" font-size="9" fill="#8a9797" font-family="Courier New">${fechas[i].slice(5)}</text>`;
  svg.innerHTML = ejes
    + `<path d="${linea(real)}" fill="none" stroke="#4a7c8c" stroke-width="2.2"/>`
    + `<path d="${linea(pred)}" fill="none" stroke="#e8b830" stroke-width="2.2" stroke-dasharray="5 4"/>`
    + et(0) + et(Math.floor(fechas.length/2)) + et(fechas.length-1);
}

function dibujarCurva(arboles, mae, persistencia, svgId='curva'){
  const svg = $(svgId);
  if(arboles.length < 2) return;
  const W=660, H=200, m={t:12, r:12, b:26, l:40};
  const todos = mae.concat([persistencia]);
  const min = Math.min(...todos)*0.95, max = Math.max(...todos)*1.05;
  const x = i => m.l + i*(W-m.l-m.r)/(arboles.length-1||1);
  const y = v => H-m.b - (v-min)*(H-m.t-m.b)/(max-min||1);
  let ejes = '';
  for(let k=0;k<=4;k++){
    const v = min + k*(max-min)/4;
    ejes += `<line x1="${m.l}" y1="${y(v)}" x2="${W-m.r}" y2="${y(v)}" stroke="#dfe5e5"/>`
          + `<text x="${m.l-6}" y="${y(v)+3}" text-anchor="end" font-size="9" fill="#8a9797" font-family="Courier New">${v.toFixed(2)}</text>`;
  }
  const linea = mae.map((v,i)=>`${i?'L':'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join('');
  const et = i => `<text x="${x(i)}" y="${H-8}" text-anchor="middle" font-size="9" fill="#8a9797" font-family="Courier New">${arboles[i]}</text>`;
  svg.innerHTML = ejes
    + `<line x1="${m.l}" y1="${y(persistencia)}" x2="${W-m.r}" y2="${y(persistencia)}" stroke="#e8b830" stroke-width="2" stroke-dasharray="5 4"/>`
    + `<path d="${linea}" fill="none" stroke="#4a7c8c" stroke-width="2.2"/>`
    + et(0) + et(Math.floor(arboles.length/2)) + et(arboles.length-1);
}
