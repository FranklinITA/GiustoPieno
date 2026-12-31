// Cose comuni ad Auto, Airport e Treno: il consumo vero ricavato dal diario dei pieni e la divisione della spesa.
const CONSUMI={benzina:6.5,gasolio:5.5,gpl:8.5,metano:4.5,hvo:5.5,elettrica:18},NOMI={benzina:'benzina',gasolio:'diesel',gpl:'GPL',metano:'metano',hvo:'HVO',elettrica:'ricarica'};
const leggiDiario=()=>{try{const v=JSON.parse(localStorage.diario||'[]');return Array.isArray(v)?v.filter(x=>x&&CONSUMI[x.f]&&x.l>0&&x.km>0&&x.e>=0&&/^\d{4}-\d\d-\d\d$/.test(x.g)):[]}catch{return[]}};
/** Tra due pieni fino all'orlo i litri messi sono quelli consumati. Si usano gli ultimi cinque intervalli credibili; null se non bastano i dati. */
function consumoVero(f,v=leggiDiario()){let da=null,litri=0,rotto=false;const t=[];
  for(const x of[...v].sort((a,b)=>a.km-b.km)){if(x.f!==f){if(da!==null)rotto=true;continue}
    if(da!==null)litri+=x.l;if(!x.p)continue;
    if(da!==null&&!rotto){const km=x.km-da,c=litri/km*100;if(km>=30&&c>CONSUMI[f]*.35&&c<CONSUMI[f]*2.5)t.push([litri,km])}
    da=x.km;litri=0;rotto=false}
  const u=t.slice(-5),k=u.reduce((a,x)=>a+x[1],0);return k?{c:u.reduce((a,x)=>a+x[0],0)/k*100,km:k,n:u.length}:null}
const consumo=f=>consumoVero(f)?.c??CONSUMI[f];

/** Riquadro "Dividi la spesa". dati() restituisce {da,a,carb,ped,altro,f,stima,avviso} per la sola andata (altro: totale), oppure null. */
function dividi(box,dati,inizio=2){
  const eu=x=>x.toLocaleString('it-IT',{style:'currency',currency:'EUR'}),crea=(t,x,c)=>{const e=document.createElement(t);if(x!=null)e.textContent=x;if(c)e.className=c;return e};
  let n=Math.min(9,Math.max(2,inizio)),ar=false;const st=document.createElement('style');
  st.textContent='.dvs{background:var(--fill);border-radius:22px;padding:18px;display:grid;gap:12px}.dvs h2,.dvs p{margin:0}.dvs .dr{display:flex;align-items:center;justify-content:space-between;gap:10px}.dvs .dp{display:flex;align-items:center;gap:8px}.dvs .dp b{min-width:28px;text-align:center;font-size:22px;font-weight:800}.dvs button{border:0;border-radius:14px;min-height:46px;background:var(--bg);color:var(--ink);font:inherit;font-weight:600;cursor:pointer}.dvs .dp button{width:46px;font-size:22px}.dvs .dt{display:grid;grid-template-columns:1fr 1fr;gap:6px}.dvs .dt [aria-pressed=true]{background:var(--ink);color:var(--bg)}.dvs .dq{font-size:34px;font-weight:800;letter-spacing:-.03em;line-height:1.1}.dvs .ds{color:var(--soft);font-size:15px}.dvs a{display:flex;align-items:center;justify-content:center;min-height:54px;border-radius:16px;background:#0f7a3d;color:#fff;font-weight:600;text-decoration:none}';
  if(!document.getElementById('stdv')){st.id='stdv';document.head.append(st)}
  const s=crea('section',null,'dvs'),r=crea('div',null,'dr'),p=crea('div',null,'dp'),meno=crea('button','−'),num=crea('b'),piu=crea('button','+'),t=crea('div',null,'dt'),b1=crea('button','Solo andata'),b2=crea('button','Andata e ritorno'),q=crea('p',null,'dq'),d=crea('p',null,'ds'),w=crea('a','Manda su WhatsApp');
  for(const b of[meno,piu,b1,b2])b.type='button';meno.setAttribute('aria-label','Una persona in meno');piu.setAttribute('aria-label','Una persona in più');q.setAttribute('role','status');w.target='_blank';w.rel='noopener';
  p.append(meno,num,piu);r.append(crea('span','Persone in auto'),p);t.append(b1,b2);s.append(crea('h2','Dividi la spesa'),r,t,q,d,w);box.replaceChildren(s);
  const mostra=()=>{const x=dati();box.hidden=!x;if(!x)return;const k=ar?2:1,carb=x.carb*k,ped=(x.ped||0)*k,alt=x.altro||0,tot=Math.round((carb+ped+alt)*100)/100,testa=Math.ceil(tot*100/n-1e-6)/100,F=NOMI[x.f];
    num.textContent=n;meno.disabled=n<=2;piu.disabled=n>=9;b1.setAttribute('aria-pressed',!ar);b2.setAttribute('aria-pressed',ar);q.textContent=`${eu(testa)} a testa`;
    d.textContent=`Totale circa ${eu(tot)}: ${eu(carb)} di ${F}${ped?`, ${eu(ped)} di pedaggio`:''}${alt?`, ${eu(alt)} di altre spese`:''}.${x.avviso?' '+x.avviso:''}`;
    w.href='https://wa.me/?text='+encodeURIComponent([`Viaggio in auto ${x.da} → ${x.a}, ${ar?'andata e ritorno':'solo andata'}`,`${F[0].toUpperCase()+F.slice(1)}: circa ${eu(carb)}`,ped&&`Pedaggio: circa ${eu(ped)}`,alt&&`Altre spese: ${eu(alt)}`,`Totale: circa ${eu(tot)}`,`Siamo in ${n}: ${eu(testa)} a testa`,'',`Calcolato con GiustoPieno: https://franklinita.github.io/GiustoPieno/`].filter(z=>z||z==='').join('\n'))};
  meno.onclick=()=>{n--;mostra()};piu.onclick=()=>{n++;mostra()};b1.onclick=()=>{ar=false;mostra()};b2.onclick=()=>{ar=true;mostra()};mostra();return mostra}
