// Pedaggio stimato per un'auto (classe A), IVA compresa: chilometri su ogni autostrada per la sua tariffa. Si aggiorna solo questo elenco.
// [autostrada, euro al km, condizione sul punto (lat, lon)]: vale la prima riga che corrisponde.
// Tariffe 2026: Autostrade per l'Italia (pianura 0,0787, montagna 0,0932); SATAP; CAV; Consorzio Autostrade Siciliane; tratte pubblicate da Altroconsumo.
// Dove non c'e' un dato pubblicato (segnate con ?) la tariffa e' indicativa.
const PEDAGGI_DEL='31/12/2026',PEDAGGI=[
[1,.0918,(a,o)=>a>43.85&&a<44.45],[1,.0787],
[2,0],
[3,.1045,a=>a>40.68],[3,0],                                   // Napoli-Salerno, poi gratuita
[4,0,(a,o)=>o<7.93],[4,.1386,(a,o)=>o<8.66],[4,.1408,(a,o)=>o<9.1],[4,0,(a,o)=>o<9.29],[4,.0795,(a,o)=>o<10.2],[4,.0707,(a,o)=>o<11.94],[4,.1317,(a,o)=>o<12.13],
[4,.1317,(a,o)=>o<12.42],[4,.08],                                // Padova Est-Mestre (3,10 euro) e Passante, poi Alto Adriatico (?)
[5,.17],[6,.125],                                                // (?)
[7,.0775],[8,.0787],[9,.0787],
[10,.0787,(a,o)=>o>8.45],[10,.135],                              // Savona-Ventimiglia (?)
[11,.0787],
[12,.0787,(a,o)=>a>44.27],[12,.14,a=>a>43.5],[12,0,a=>a>42.35],[12,.0787],
[13,.0787],[14,.0785],[15,.1364],[16,.0831],
[18,.0487,a=>a>37.5],[18,0],
[19,0],[20,.0594],
[21,.0929,(a,o)=>o<9.75],[21,.08],
[22,.0745],[23,.0932],[24,.1048],[25,.1029],[26,.0787],[27,.0787],
[28,0],[29,0],[30,.0787],[31,.0707],
[32,.17],[33,.13],                                               // (?)
[34,0],[35,.2323],[36,.23],[57,.0679],[58,.15]];                 // A58 (?)
const kmFra=(a,b)=>{const r=Math.PI/180,x=Math.sin((b[1]-a[1])*r/2)**2+Math.cos(a[1]*r)*Math.cos(b[1]*r)*Math.sin((b[0]-a[0])*r/2)**2;return 12742*Math.asin(Math.sqrt(x))};
/** passi: legs[].steps di OSRM. Restituisce {euro, tratti: [[nome, km, euro]]} per la sola andata. */
function pedaggio(route){const v=[],passi=(route.legs||[]).flatMap(l=>l.steps||[]);
  passi.forEach((s,i)=>{const m=/(?:^|[;\s,/])A ?(\d+)/.exec(s.ref||'');if(!m)return;const n=+m[1],p=(s.intersections||[]).map(x=>x.location),d=passi[i+1]?.intersections?.[0]?.location;if(d)p.push(d);
    let tot=0;const h=p.slice(1).map((b,j)=>{const k=kmFra(p[j],b);tot+=k;return k});if(!tot)return;
    h.forEach((k,j)=>{const km=k/tot*s.distance/1000,lo=(p[j][0]+p[j+1][0])/2,la=(p[j][1]+p[j+1][1])/2,q=Math.max(1,Math.ceil(km/4));   // i tratti lunghi si dividono, per i confini fra gestori
      for(let z=0;z<q;z++){const f=(z+.5)/q,o=p[j][0]+(p[j+1][0]-p[j][0])*f,a=p[j][1]+(p[j+1][1]-p[j][1])*f,r=PEDAGGI.find(x=>x[0]===n&&(!x[2]||x[2](a,o)));const e=r?r[1]*km/q:0;let t=v.find(x=>x[0]==='A'+n);if(!t)v.push(t=['A'+n,0,0]);t[1]+=km/q;t[2]+=e}})});
  const euro=v.reduce((s,x)=>s+x[2],0);return{euro:euro<.4?0:Math.round(euro*10)/10,tratti:v.filter(x=>x[2]>=.1)}}
