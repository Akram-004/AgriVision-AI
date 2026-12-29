"use strict";
const scenes={overview:0,map:4,scanner:5,history:7,library:7,analytics:10,weather:8,planner:2,assistant:14,profile:1,admin:13,};
for(const [page,id] of Object.entries(scenes)){
 const panel=$('page-'+page);
 panel.style.setProperty('--scene',page==='library'?'url(assets/valley.jpg)':'url(assets/scene'+id+'.jpg)');
}
const paths=[
'M3 3h7v8H3z M14 3h7v5h-7z M3 15h7v6H3z M14 12h7v9h-7z',
'M3 8V4h5m8 0h5v4M3 16v4h5m8 0h5v-4M3 12h18',
'M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v6l4 2',
'M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14',
'M4 20V10m8 10V4m8 16v-7',
'M6 19a4 4 0 0 1 0-8 6 6 0 0 1 12 1 3.5 3.5 0 1 1 0 7ZM5 3l1 2M2 8h2M11 2v1',
'M5 4h14q2 0 2 2v13q0 2-2 2H5q-2 0-2-2V6q0-2 2-2M7 2v4m10-4v4M3 9h18M8 15l3 3 5-6',
'M10 4q1 8 8 9-7 1-8 9-1-8-8-9 7-1 8-9ZM19 2v6m-3-3h6',
'M8 7a4 4 0 1 1 8 0 4 4 0 0 1-8 0M4 21a8 7 0 0 1 16 0Z',
'M3 6h5m4 0h9M3 17h10m4 0h4M8 6a2 2 0 1 0 4 0 2 2 0 1 0-4 0m5 11a2 2 0 1 0 4 0 2 2 0 1 0-4 0'];
const svg=path=>'<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+path+'"/></svg>';
document.querySelectorAll('.nav-icon').forEach((el,i)=>el.innerHTML=svg(paths[i]));
document.querySelectorAll('.logo-mark').forEach(el=>el.innerHTML=svg('M4 21 16 9M7 18C1 5 15 6 21 3c0 12-4 18-14 15Z'));
$('swap').onclick=()=>showAuth(authMode==='signup'?'signin':'signup');
let expanded=false;
const order='Tomato Corn Grape Strawberry Apple Potato Pepper Orange Peach Soybean Raspberry Blueberry Cherry Squash'.split(' ');
function paintCrops(){
 const q=$('findCrop').value.trim().toLowerCase();
 const filtered=order.map(n=>guides.find(g=>g.crop===n)).filter(g=>(g.crop+' '+localCrop(g.crop)+' '+g.botanical+' '+g.type).toLowerCase().includes(q));
 const visible=q||expanded?filtered:filtered.slice(0,4);
 $('expand').hidden=!!q;
 $('expand').textContent=expanded?'Show fewer ↑':'View all 14 →';
 $('resultCount').textContent=q?filtered.length+' matching crops':'Growing guides and leaf disease photos';
 localSearch(q);$('tiles').innerHTML=visible.map(g=>`<a class="tile" href="#crop/${g.id}"><img src="${g.photo}" alt=""><span class="arrow">↗</span><span class="tileTitle"><small>${g.type}</small><b>${localCrop(g.crop)}</b></span></a>`).join('')||'<p class="muted">No match. Try a crop name or category.</p>';
}
$('expand').onclick=()=>{expanded=!expanded;paintCrops()};
$('findCrop').oninput=paintCrops;
$('tiles').onpointermove=e=>{
 const tile=e.target.closest('.tile');if(!tile||e.pointerType!=='mouse')return;
 const r=tile.getBoundingClientRect();
 tile.style.setProperty('--pitch',(.5-(e.clientY-r.top)/r.height)*14+'deg');tile.style.setProperty('--light',(e.clientX-r.left)+'px '+(e.clientY-r.top)+'px');tile.style.setProperty('--tilt',((e.clientX-r.left)/r.width-.5)*8+'deg');
};
function cropPage(g){
 const panel=$('page-crop');
 const diseases=diseaseData.filter(d=>d.crop===g.crop);
 panel.style.setProperty('--scene','url("'+g.photo+'")');
 panel.innerHTML=`<button class="text-btn" id="backCrops">← All crops</button>
 <div class="hero-banner cropHero"><div class="hero-copy"><p class="eyebrow">${g.type} · Crop guide</p><h1>${g.crop}</h1><p><i>${g.botanical}</i></p><button class="btn primary" id="scanCrop">Scan a leaf ↗</button> <button class="btn jump" id="toCompare">Compare leaves ↓</button> <button class="btn jump" id="toDiseases">Common diseases ↓</button></div></div>
 <div class="facts">${[['Sunlight','Full sun'],['Climate',g.climate],['Soil pH',g.ph]].map(([k,v])=>`<div><small>${k}</small><strong>${v}</strong></div>`).join('')}</div>
 <div class="section-head"><h2>Growing guide</h2></div>
 <div class="steps">${[['Planting',g.plant],['Irrigation',g.water],['Seasonal care',g.care],['Harvest',g.harvest]].map(([k,v],i)=>`<article class="panel"><h3><small>0${i+1}</small> ${k}</h3><p>${v}</p></article>`).join('')}</div>
 <div class="section-head" id="conditions"><div><h2>Common diseases</h2><p class="muted">Select a photo to inspect the full leaf.</p></div></div>
 <div class="steps">${diseases.map((d,i)=>`<article class="panel condition"><button class="zoom" data-photo="${i}" aria-label="Enlarge ${d.name}"><img src="${d.photo}" alt="${g.crop} foliage with ${d.name}"><span>⤢</span></button><div><small>${d.level}</small><h2>${d.name}</h2><h4>Symptoms</h4><p>${d.symptoms}</p><h4>Cause</h4><p>${d.desc}</p><h4>Treatment and management</h4><p>${d.care}</p></div></article>`).join('')}</div>
 <p class="notice">These examples are a starting point. Local conditions and cultivars vary. Confirm the diagnosis with an agricultural adviser before treatment. <a href="https://plantvillage.psu.edu/topics/${g.slug}/infos" target="_blank" rel="noopener">PlantVillage reference ↗</a></p>`;
 $('backCrops').onclick=()=>{expanded=true;$('findCrop').value='';showPage('overview');$('explore').scrollIntoView()};
 $('scanCrop').onclick=()=>{resetImage();$('cropSelect').value=g.crop;showPage('scanner')};
 $('toDiseases').onclick=()=>$('conditions').scrollIntoView();
 panel.querySelectorAll('.zoom').forEach(btn=>btn.onclick=()=>{
  const d=diseases[+btn.dataset.photo];$('dialogTitle').textContent=g.crop+' · '+d.name;
  $('dialogBody').innerHTML=`<img class="inspect" alt="${d.name}" src="${d.photo}"><p>${d.symptoms}</p>`;
  $('diseaseDialog').showModal();
 });
 addStages(g);pageNames.crop=g.crop+' guide';showPage('crop',false);
}
function route(){
 if(!$('appShell').classList.contains('hidden')){
 const key=location.hash.slice(1);
 const g=guides.find(x=>key==='crop/'+x.id);
 if(g)cropPage(g);else showPage(Object.hasOwn(scenes,key)?key:'overview',false);
 }
}
window.addEventListener('hashchange',route);
function paintTrend(){
 const n=+$('period').value;
 const points=Array.from({length:n},(_,i)=>{
  const day=new Date();day.setDate(day.getDate()-n+1+i);
  const list=scans.filter(s=>new Date(s.timestamp).toDateString()===day.toDateString());
  return {label:day.toLocaleDateString(undefined,{month:'short',day:'numeric'}),total:list.length,demo:list.filter(s=>s.status==='demo').length};
 });
 const max=Math.max(1,...points.map(p=>p.total));
 $('trend').innerHTML='<p class="muted" id="readout" aria-live="polite"></p><div class="plot">'+points.map(p=>`<button aria-label="${p.label}, ${p.total} scans"><span style="height:${p.total/max*100}%"><i style="height:${p.demo/(p.total||1)*100}%"></i></span></button>`).join('')+'</div><div class="axis"><span>'+points[0].label+'</span><span>Green · Model &nbsp; Blue · Demo</span><span>'+points[n-1].label+'</span></div>';
 $('trend').querySelectorAll('button').forEach((btn,i)=>{
 const p=points[i];btn.onfocus=btn.onmouseenter=btn.onclick=()=>$('readout').textContent=p.label+' · '+(p.total-p.demo)+' model scans · '+p.demo+' demo scans';
 if(i===n-1)btn.onclick();
 });
}
$('period').onchange=paintTrend;
if(location.protocol==='file:'){
 show($('preview'),true);setAuthBusy(false);
 $('preview').onclick=()=>{enter({name:'Farmer',role:'farmer',email:'',id:'offline-preview'});$('roleTitle').textContent='Offline preview'};
 $('logoutBtn').onclick=()=>{persist();location.hash='';location.reload()};
}
