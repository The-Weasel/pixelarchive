'use strict';
const $=s=>document.querySelector(s), $$=s=>Array.from(document.querySelectorAll(s));
const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;};
const statusLabels={owned:'Im Besitz',wanted:'Wunschliste',ordered:'Bestellt',sold:'Verkauft'};
let statusText={},viewText={},statusCatalog=Object.keys(statusLabels).map(id=>({id,label:'',count:0})),sessionUser=null;
const isAdmin=()=>sessionUser?.role==='admin';
const playLabels={unknown:'Nicht erfasst',unplayed:'Ungespielt',playing:'Aktuell gespielt',played:'Gespielt',completed:'Durchgespielt'};
const defaultStatusIcons={owned:'✓',wanted:'♡',ordered:'↗',sold:'−'},statusIcon={...defaultStatusIcons};
const statusIconChoices=[
  ['','', 'Standard'],['check','✓','Häkchen'],['heart','♡','Herz'],['arrow','↗','Pfeil'],['minus','−','Minus'],['dot','•','Punkt'],['star','★','Stern'],
  ['clean','🧹','Reinigen'],['tools','🔧','Werkzeug'],['test','🧪','Testen'],['gamepad','🎮','Controller'],['box','📦','Paket'],['clock','◷','Uhr'],
  ['cart','🛒','Einkauf'],['tag','🏷️','Etikett'],['truck','🚚','Versand'],['gift','🎁','Geschenk'],['lock','🔒','Schloss'],['flag','🚩','Flagge'],
  ['book','📖','Anleitung'],['disc','💿','Disc'],['sparkles','✨','Glanz'],['search','🔍','Lupe'],['warning','⚠','Warnung'],['fire','🔥','Feuer'],['calendar','📅','Kalender'],['lightning','⚡','Blitz'],['question','?','Fragezeichen']
];
let eur=new Intl.NumberFormat('de-DE',{style:'currency',currency:'EUR'});
let collator=new Intl.Collator('de',{numeric:true,sensitivity:'base'});
let consoles=[],prefs={language:'de',theme:'dark',region:'',sidebar_width:240,card_size:190,currency:'EUR',show_owned:true,show_spent:true},syncing=false,syncAttempted=new Set();
let games=[],platforms=[],view='all',mode='grid',editing=null,coverChange,coverCurrent='',lookupGeneration=0,editGeneration=0,toastTimer;
let igdbEnabled=false,igdbCurrent=null,igdbChanged=false,igdbSeq=0,igdbTimer;
const form=$('#game-form'),dialog=$('#game-dialog');
async function api(path,method='GET',body){
  const options={method,credentials:'same-origin'};
  if(method!=='GET'){options.headers={'Content-Type':'application/json'};options.body=JSON.stringify(body??{});}
  const res=await fetch(path,options);let data;
  try{data=await res.json();}catch(e){throw Error(tr('Der Server hat keine gültige Antwort gesendet.'));}
  if(res.status===401){location.replace('/login');}if(!res.ok){const error=Error(tr(data.error||'Anfrage fehlgeschlagen.'));error.status=res.status;error.data=data;throw error;}return data;
}
// Modal dialogs are in the browser's top layer. A body-level toast cannot overlay them.
const toastDialogs=[];
function placeToast(){
  const node=$('#toast');
  const top=document.activeElement?.closest?.('dialog[open]')||toastDialogs.filter(d=>d.open).at(-1)||$$('dialog[open]').at(-1);
  const host=top?.querySelector('.dialog-footer')||top||document.body;
  if(node.parentNode!==host)host.append(node);
  node.classList.toggle('toast-in-dialog',!!top);
}
new MutationObserver(records=>{
  for(const record of records){
    const d=record.target;if(d.tagName!=='DIALOG')continue;
    const i=toastDialogs.indexOf(d);if(i>=0)toastDialogs.splice(i,1);
    if(d.open)toastDialogs.push(d);
  }
  if(!$('#toast').hidden)placeToast();
}).observe(document.body,{subtree:true,attributes:true,attributeFilter:['open']});
function toast(msg,error=false){
  clearTimeout(toastTimer);const node=$('#toast');node.classList.toggle('error',error);
  placeToast();node.hidden=false;node.textContent=tr(msg);
  toastTimer=setTimeout(()=>node.hidden=true,6500);
}
function platformNames(){return [...new Set([...consoles.map(c=>c.name),...platforms.map(p=>p[0]),...games.map(g=>g.platform)])];}
// Display aliases never replace the canonical console key stored on games and IGDB records.
const nameKey=value=>String(value??'').trim().toLocaleLowerCase('de');
function consoleRecord(platform){const key=nameKey(platform);return consoles.find(c=>nameKey(c.name)===key);}
function consoleLabel(platform){return consoleRecord(platform)?.display_name?.trim()||platform||'';}
function canonicalPlatform(value){
  const text=String(value??'').trim(),key=nameKey(text);
  if(!key)return '';
  const known=platformNames().find(p=>nameKey(p)===key);
  if(known)return known;
  const aliases=consoles.filter(c=>c.display_name&&nameKey(c.display_name)===key);
  return aliases.length===1?aliases[0].name:text;
}
function ambiguousPlatform(value){
  const key=nameKey(value);return !!key&&!platformNames().some(p=>nameKey(p)===key)&&consoles.filter(c=>c.display_name&&nameKey(c.display_name)===key).length>1;
}
function platformInputValue(platform){
  if(!platform)return '';
  const label=consoleLabel(platform);
  // When labels collide, keep the canonical key in editable inputs rather than guessing.
  return nameKey(canonicalPlatform(label))===nameKey(platform)?label:platform;
}
function platformOptionLabel(platform){
  const label=consoleLabel(platform);
  const same=platformNames().filter(p=>nameKey(consoleLabel(p))===nameKey(label));
  return same.length>1&&label!==platform?label+' ('+platform+')':label;
}
function platformFromIGDB(entry){
  if(!entry)return '';
  const matches=consoles.filter(c=>Number(c.igdb?.id)&&Number(c.igdb.id)===Number(entry.id));
  const exact=matches.find(c=>nameKey(c.name)===nameKey(entry.label));
  return exact?.name||(matches.length===1?matches[0].name:entry.label);
}
function metadataPlatform(meta,platform){
  const pid=Number(consoleRecord(platform)?.igdb?.id);
  return (meta?.platforms||[]).find(x=>(pid&&Number(x.id)===pid)||nameKey(x.label)===nameKey(platform));
}

function color(platform){return platforms.find(p=>p[0]===platform)?.[2]||'#98aaba';}
function setOptions(select,values){const prev=select.value;select.replaceChildren(new Option(tr('Alle Konsolen'),''));[...values].sort((a,b)=>collator.compare(consoleLabel(a),consoleLabel(b))).forEach(p=>select.add(new Option(platformOptionLabel(p),p)));select.value=values.includes(prev)?prev:'';}
function consolePhoto(name,meta={},custom=''){
  const catalog=hardwarePhoto(name,meta);
  return {urls:[...new Set([custom,catalog?.url,'/pixel/unknown.png'].filter(Boolean))],catalog,custom};
}
function showConsolePhoto(wrapper,name,meta={},custom='',lazy=false){
  const photo=consolePhoto(name,meta,custom);
  wrapper.replaceChildren();
  const fallback=()=>wrapper.replaceChildren(el('span','hardware-placeholder','🎮'));
  if(!photo.urls.length){fallback();return photo;}
  const img=el('img');img.alt='';img.decoding='async';if(lazy)img.loading='lazy';img.referrerPolicy='no-referrer';
  let i=0;
  function selectImage(url){img.classList.toggle('pixel-art',url.startsWith('/pixel/'));img.src=url;}
  img.addEventListener('error',()=>{if(++i<photo.urls.length)selectImage(photo.urls[i]);else fallback();});
  wrapper.append(img);selectImage(photo.urls[0]);
  return photo;
}
function dot(platform,className='platform-dot'){
  const c=consoles.find(x=>x.name.toLowerCase()===platform.toLowerCase());
  const wrapper=el('span','console-badge');
  const photo=showConsolePhoto(wrapper,platform,c?.igdb,c?.photo,true);
  wrapper.title=platform;
  return wrapper;
}
function coverNode(url,platform,title,preview=false){
  const box=el('div','placeholder');box.append(el('span','placeholder-symbol','▦'),el('strong','',platform||'Cover'),el('small','',preview?tr('Noch kein Cover'):tr('Kein Cover')));
  if(!url)return box;
  const img=el('img');img.alt=title?tr('Cover von ')+title:tr('Cover-Vorschau');img.referrerPolicy='no-referrer';img.decoding='async';if(!preview)img.loading='lazy';
  const wrap=el('div');wrap.style.width='100%';wrap.style.height='100%';wrap.style.display='flex';wrap.style.alignItems='center';wrap.style.justifyContent='center';
  img.addEventListener('error',()=>{wrap.replaceChildren(box);});wrap.append(img);img.src=url;return wrap;
}
async function load(){[games,consoles,statusCatalog]=await Promise.all([api('/api/games'),api('/api/consoles'),api('/api/statuses')]);render();if(igdbEnabled&&consoles.some(c=>!c.igdb?.id&&!syncAttempted.has(c.name)))syncConsoles(false);}
function statusName(key){const item=statusCatalog.find(s=>s.id===key);return item?.label||tr(statusLabels[key]||key);}
function applyStatusLabels(){
  statusText=Object.fromEntries(statusCatalog.map(s=>[s.id,statusName(s.id)]));viewText={all:tr('Übersicht'),...statusText};
  for(const key of Object.keys(statusIcon))delete statusIcon[key];
  for(const item of statusCatalog)statusIcon[item.id]=statusIconChoices.find(c=>c[0]===item.icon)?.[1]||defaultStatusIcons[item.id]||'•';
}
function updateStatusOptions(){
  const filter=$('#status-filter'),saved=filter.value;filter.replaceChildren(new Option(tr('Alle Status'),''));
  for(const status of statusCatalog)filter.add(new Option(statusName(status.id),status.id));
  if(!statusCatalog.some(s=>s.id===view))view='all';
  filter.value=view!=='all'?view:statusCatalog.some(s=>s.id===saved)?saved:'';
  const select=form.elements.status,previous=select.value;
  select.replaceChildren(...statusCatalog.map(s=>new Option(statusName(s.id),s.id)));
  select.value=statusCatalog.some(s=>s.id===previous)?previous:'owned';
}
function renderDashboard(counts){
  const nav=$('#collection-nav'),stats=$('#overview-stats');
  nav.replaceChildren();stats.replaceChildren();
  function navButton(key,label,icon){
    const button=el('button','nav-item');button.type='button';button.dataset.view=key;
    button.classList.toggle('active',view===key);
    button.append(el('span','nav-icon',icon),el('span','status-nav-name',label),el('span','nav-count',String(counts[key]||0)));
    button.addEventListener('click',()=>{setView(key);closeMenu();});nav.append(button);
  }
  navButton('all',tr('Übersicht'),'▦');
  for(const item of statusCatalog){
    const key=item.id,label=statusName(key),icon=statusIcon[key]||'•';
    navButton(key,key==='owned'?tr('Mein Besitz'):label,icon);
    if(key==='owned'&&prefs.show_owned===false)continue;
    const card=el('button','stat');card.type='button';card.dataset.view=key;
    const head=el('div','stat-head');head.append(el('span','stat-label',label),el('span','stat-icon '+(Object.hasOwn(defaultStatusIcons,key)?key:'custom-status'),icon));
    card.append(head,el('div','stat-value',String(counts[key]||0)),el('span','stat-foot',key==='owned'?tr('Spiele in deiner Sammlung'):tr('Spiele mit diesem Status')));
    card.addEventListener('click',()=>{setView(key);closeMenu();});stats.append(card);
  }
  if(prefs.show_spent!==false){
    const card=el('div','stat'),head=el('div','stat-head');head.append(el('span','',tr('Investiert')),el('span','stat-icon spent',prefs.currency==='USD'?'$':'€'));
    card.append(head,el('div','stat-value money',eur.format(games.filter(g=>g.status==='owned').reduce((n,g)=>n+(g.price||0),0))),el('span','stat-foot',tr('Kaufpreise im aktuellen Besitz')));stats.append(card);
  }
  stats.hidden=!stats.childNodes.length;
}
function render(){
  applyStatusLabels();updateStatusOptions();
  const counts=Object.fromEntries(statusCatalog.map(s=>[s.id,0]));counts.all=games.length;
  games.forEach(g=>counts[g.status]=(counts[g.status]||0)+1);
  $('#hero-total').textContent=String(games.length).padStart(2,'0');
  renderDashboard(counts);
  const names=platformNames();setOptions($('#platform-filter'),[...new Set(consoles.map(c=>c.name))]);
  const region=$('#region-filter'),prev=region.value;const regions=[...new Set(['PAL','NTSC-U','NTSC-J','Region Free','Unbekannt',...games.map(g=>g.region).filter(Boolean)])];region.replaceChildren(new Option(tr('Alle Regionen'),''));for(const r of regions)region.add(new Option(tr(r),r));region.value=regions.includes(prev)?prev:'';
  const consoleNav=$('#console-nav');consoleNav.replaceChildren();
  const sidebarNames=[...new Set([...consoles.map(c=>c.name),...games.map(g=>g.platform)])].sort((a,b)=>collator.compare(consoleLabel(a),consoleLabel(b)));
  if(!sidebarNames.length)consoleNav.append(el('p','hint',tr('Keine Konsolen eingetragen.')));
  sidebarNames.forEach(p=>{const c=consoles.find(x=>x.name===p),row=el('div','console-row'),b=el('button','nav-item');b.type='button';b.dataset.platform=p;b.title=consoleLabel(p);b.classList.toggle('active',$('#platform-filter').value===p);b.append(dot(p,'console-dot'),el('span','console-name',consoleLabel(p)),el('span','nav-count',String(games.filter(g=>g.platform===p).length)));b.addEventListener('click',()=>{$('#platform-filter').value=p;setView('all',false);closeMenu();});row.append(b);if(c){const info=el('button','console-info','ⓘ');info.type='button';info.title=tr('Infos zu ')+consoleLabel(p);info.setAttribute('aria-label',info.title);info.addEventListener('click',()=>openConsole(c));row.append(info);}consoleNav.append(row);});
  const options=$('#platform-options');options.replaceChildren(...names.map(p=>{const n=el('option');n.value=platformInputValue(p);if(n.value!==p)n.label=p;else if(consoleLabel(p)!==p)n.label=consoleLabel(p);return n;}));
  filter();
}
function filter(){
  const q=$('#search').value.trim().toLocaleLowerCase('de');const p=$('#platform-filter').value,s=$('#status-filter').value,r=$('#region-filter').value,play=$('#play-filter').value,sort=$('#sort').value;
  const effective=view==='all'?s:view;
  let records=games.filter(g=>(!q||[g.title,g.platform,consoleLabel(g.platform),g.edition,g.notes,g.region,g.condition,g.completeness,...(g.igdb?.genres||[]),...(g.igdb?.developers||[]),...(g.igdb?.publishers||[])].join(' ').toLocaleLowerCase('de').includes(q))&&(!p||g.platform===p)&&(!effective||g.status===effective)&&(!r||g.region===r)&&(!play||(g.play_status||'unknown')===play));
  if(sort==='title')records.sort((a,b)=>collator.compare(a.title,b.title));
  if(sort==='platform')records.sort((a,b)=>collator.compare(consoleLabel(a.platform),consoleLabel(b.platform))||collator.compare(a.title,b.title));
  if(sort==='price-high')records.sort((a,b)=>(b.price??-1)-(a.price??-1));
  if(sort==='price-low')records.sort((a,b)=>(a.price??Infinity)-(b.price??Infinity)||collator.compare(a.title,b.title));
  if(sort==='rating')records.sort((a,b)=>(b.rating||0)-(a.rating||0));
  const title=view==='all'?(p?consoleLabel(p):tr('Alle Spiele')):statusText[view];$('#section-title').textContent=title;
  $('#result-count').textContent=records.length+' '+(records.length===1?tr('Spiel'):tr('Spiele'))+(records.length!==games.length?tr(' von ')+games.length:'');
  $('#breadcrumb').textContent=viewText[view];
  $$('.main-nav [data-view]').forEach(b=>b.classList.toggle('active',b.dataset.view===view));
  $$('#console-nav [data-platform]').forEach(b=>b.classList.toggle('active',b.dataset.platform===p));
  const grid=$('#games');grid.classList.toggle('list',mode==='list');grid.replaceChildren();
  const frag=document.createDocumentFragment();for(const g of records)frag.append(gameCard(g));grid.append(frag);
  const empty=$('#empty');empty.hidden=records.length>0;
  if(!records.length){const fresh=!games.length&&!q&&!p&&!s&&!r&&!play&&view==='all';$('#empty-title').textContent=fresh?tr('Dein Archiv wartet auf den ersten Klassiker.'):tr('Keine passenden Spiele gefunden.');$('#empty-text').textContent=fresh?tr('Suche in IGDB nach einem Spiel oder lege einen eigenen Eintrag an.'):tr('Ändere die Filter oder lege einen neuen Eintrag an.');$('#empty-add').textContent=fresh?tr('＋ Erstes Spiel hinzufügen'):tr('＋ Spiel hinzufügen');$('#demo').hidden=!fresh;$('#clear').hidden=fresh;}
}
function gameCard(g){
  const b=el('button','game-card');b.type='button';b.setAttribute('aria-label',tr('Infos zu ')+g.title+' – '+consoleLabel(g.platform));
  const cover=el('div','cover');cover.append(coverNode(g.cover,consoleLabel(g.platform),g.title));cover.append(el('span','status-pill '+g.status,(statusIcon[g.status]||'•')+' '+(statusText[g.status]||g.status)));
  const info=el('div','card-info'),platform=el('div','platform-label');platform.append(dot(g.platform),el('span','console-display-label',consoleLabel(g.platform)));
  const title=el('h3','card-title',g.title);const meta=el('div','card-meta');
  if(g.region)meta.append(el('span','tag',tr(g.region)));if(g.completeness)meta.append(el('span','',tr(g.completeness)));else if(g.condition)meta.append(el('span','',tr(g.condition)));if(g.play_status&&g.play_status!=='unknown')meta.append(el('span','play-pill '+g.play_status,tr(playLabels[g.play_status]||'Nicht erfasst')));if(g.rating)meta.append(el('span','', '★ '+g.rating));if(g.price!==null)meta.append(el('span','price',eur.format(g.price)));if(!meta.childNodes.length)meta.append(el('span','',tr('Details öffnen')));
  info.append(platform,title);
  if(g.igdb?.id){const release=releaseFor(g.igdb,g.platform);const details=[release?release.slice(0,4):'',...(g.igdb.genres||[]).slice(0,2)].filter(Boolean).join(' · ');if(details)info.append(el('div','card-catalog-line',details));}
  info.append(meta);b.append(cover,info);b.addEventListener('click',()=>openGameInfo(g));
  // Separate edit button; clicking the card opens read-only information.
  const tile=el('article','game-tile'),details=el('button','game-info-button','✎');
  details.type='button';details.title=g.title+tr(' bearbeiten');details.setAttribute('aria-label',details.title+' – '+consoleLabel(g.platform));
  details.addEventListener('click',e=>{e.stopPropagation();openGame(g);});
  tile.append(b,details);return tile;
}
function openGameInfo(g){
  const dlg=$('#game-info-dialog'),meta=g.igdb||{},collection=$('#game-info-collection'),catalog=$('#game-info-metadata');
  $('#game-info-title').textContent=g.title;
  $('#game-info-cover').replaceChildren(coverNode(g.cover,consoleLabel(g.platform),g.title,true));
  $('#game-info-platform').replaceChildren(dot(g.platform),el('span','console-display-label',consoleLabel(g.platform)));
  const status=el('span','info-status '+g.status,(statusIcon[g.status]||'')+' '+(statusText[g.status]||g.status));
  $('#game-info-status').replaceChildren(status);
  collection.replaceChildren();
  showMetaItem(collection,tr('Spielfortschritt'),tr(playLabels[g.play_status]||'Nicht erfasst'));
  showMetaItem(collection,tr('Region'),tr(g.region||'Keine Angabe'));
  showMetaItem(collection,tr('Zustand'),g.condition?tr(g.condition):'');
  showMetaItem(collection,tr('Vollständigkeit'),g.completeness?tr(g.completeness):'');
  showMetaItem(collection,tr('Edition / Variante'),g.edition);
  if(g.price!==null&&g.price!==undefined)showMetaItem(collection,tr('Kaufpreis'),eur.format(g.price));
  showMetaItem(collection,tr('Kaufdatum'),g.date);
  showMetaItem(collection,tr('Persönliche Bewertung'),g.rating?'★ '+g.rating+' / 5':tr('Unbewertet'));
  $('#game-info-notes-section').hidden=!g.notes;
  $('#game-info-notes').textContent=g.notes||'';
  catalog.replaceChildren();
  $('#game-info-igdb').hidden=!meta.id;
  $('#game-info-no-igdb').hidden=!!meta.id;
  const summary=$('#game-info-summary'),source=$('#game-info-source');
  summary.textContent='';$('#game-info-summary-section').hidden=true;
  source.href='https://www.igdb.com/';
  if(meta.id){
    const original=meta.release_date,release=releaseFor(meta,g.platform);
    showMetaItem(catalog,tr('Erstveröffentlichung'),original);
    if(release&&release!==original)showMetaItem(catalog,tr('Veröffentlichung auf dieser Konsole'),release);
    for(const [label,key] of [['Genres','genres'],['Entwickler','developers'],['Publisher','publishers'],['Spielmodi','game_modes'],['Reihe','franchises'],['Themen','themes']])showMetaItem(catalog,tr(label),meta[key]);
    showMetaItem(catalog,tr('Verfügbare Plattformen'),(meta.platforms||[]).map(p=>consoleLabel(platformFromIGDB(p))));
    if(meta.rating!==null&&meta.rating!==undefined)showMetaItem(catalog,tr('IGDB-Bewertung'),Math.round(meta.rating)+' / 100'+(meta.rating_count?' ('+meta.rating_count+tr(' Bewertungen)'):''));
    summary.textContent=meta.summary||'';$('#game-info-summary-section').hidden=!meta.summary;
    source.href=meta.url||'https://www.igdb.com/';
  }
  if(!dlg.open)dlg.showModal();
  dlg.scrollTop=0;
}
function setView(next,clearPlatform=true){view=next;$('#status-filter').value=next==='all'?'':next;if(clearPlatform)$('#platform-filter').value='';filter();}
function resetFilters(){view='all';$('#search').value='';$('#platform-filter').value='';$('#status-filter').value='';$('#region-filter').value='';$('#play-filter').value='';$('#sort').value='recent';filter();}
function setMode(m){mode=m;$('#grid-mode').classList.toggle('selected',m==='grid');$('#list-mode').classList.toggle('selected',m==='list');$('#grid-mode').setAttribute('aria-pressed',String(m==='grid'));$('#list-mode').setAttribute('aria-pressed',String(m==='list'));try{localStorage.setItem('pixelarchive-view',m);}catch{}filter();}
function closeMenu(){$('#sidebar').classList.remove('open');$('#menu').setAttribute('aria-expanded','false');}
function setSelect(select,value){if(value&&!Array.from(select.options).some(o=>o.value===value))select.add(new Option(tr(value),value));select.value=value||'';}
function openGame(g=null){
  editing=g;editGeneration++;lookupGeneration++;igdbSeq++;clearTimeout(igdbTimer);form.reset();igdbCurrent=g?.igdb?.id?g.igdb:null;igdbChanged=false;$('#igdb-results').hidden=true;$('#igdb-results-grid').replaceChildren();$('#igdb-lookup').disabled=false;$('#igdb-lookup').textContent=tr('⌕ IGDB durchsuchen');$('#form-error').hidden=true;$('#cover-results').hidden=true;$('#cover-results-grid').replaceChildren();$('#lookup').disabled=false;$('#lookup').textContent=tr('Andere Cover bei Libretro suchen');$('#cover-upload').disabled=false;$('#save-game').disabled=false;$('#localize').disabled=false;$('#localize').textContent=tr('Offline speichern');
  $('#price-label').textContent=tr('Kaufpreis')+' ('+(prefs.currency==='USD'?'$':'€')+')';
  $('#game-dialog-title').textContent=g?tr('Spiel bearbeiten'):tr('Spiel hinzufügen');$('#delete-game').hidden=!g;
  for(const key of ['title','platform','status','region','condition','completeness','edition','price','date','rating','notes','play_status']){const field=form.elements[key];if(g){if(field.tagName==='SELECT')setSelect(field,g[key]);else field.value=key==='platform'?platformInputValue(g.platform):(g[key]??'');}}
  if(!g){form.elements.platform.value=platformInputValue($('#platform-filter').value);form.elements.status.value=view==='all'?($('#status-filter').value||'owned'):view;setSelect(form.elements.region,prefs.region);setSelect(form.elements.play_status,'unplayed');}
  coverCurrent=g?.cover||'';coverChange=undefined;$('#cover-url').value=/^https?:\/\//i.test(coverCurrent)?coverCurrent:'';updateCoverPreview();renderIGDB();showIGDBHint();dialog.showModal();if(!g)$('#game-title').focus();
}
function updateCoverPreview(){
  const url=coverChange===undefined?coverCurrent:coverChange;
  const preview=$('#cover-preview');preview.replaceChildren(coverNode(url,form.elements.platform.value,form.elements.title.value,true));
  $('#localize').hidden=!(url.startsWith('https://thumbnails.libretro.com/')||url.startsWith('https://images.igdb.com/igdb/image/upload/'));$('#remove-cover').disabled=!url;
  $('#cover-info').textContent=url.startsWith('data:')||url.startsWith('/api/games/')?tr('Dieses Cover wird lokal gespeichert.'):url?tr('Dieses Cover wird von seiner externen Quelle geladen.'):tr('Eigene Bilder werden lokal in der Datenbank gespeichert.');
}
function setCover(value){coverChange=value;$('#cover-url').value=/^https?:\/\//i.test(value)?value:'';updateCoverPreview();renderIGDB();}
async function uploadImage(file){
  if(!file)return;const generation=editGeneration;$('#cover-upload').disabled=true;
  try{if(file.size>25*1024*1024)throw Error(tr('Das Originalbild darf maximal 25 MB groß sein.'));const bitmap=await createImageBitmap(file);const ratio=Math.min(1,1100/Math.max(bitmap.width,bitmap.height));const canvas=document.createElement('canvas');canvas.width=Math.max(1,Math.round(bitmap.width*ratio));canvas.height=Math.max(1,Math.round(bitmap.height*ratio));const ctx=canvas.getContext('2d');ctx.fillStyle='#f6f5f2';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.drawImage(bitmap,0,0,canvas.width,canvas.height);bitmap.close();const data=canvas.toDataURL('image/jpeg',.91);if(data.length>4*1024*1024*4/3)throw Error(tr('Das Cover konnte nicht ausreichend komprimiert werden.'));if(generation===editGeneration&&dialog.open)setCover(data);}
  catch(e){if(generation===editGeneration)toast(tr('Bild konnte nicht geladen werden: ')+e.message,true);}finally{if(generation===editGeneration){$('#cover-upload').value='';$('#cover-upload').disabled=false;}}
}
async function lookup(){
  const q=form.elements.title.value.trim(),platform=canonicalPlatform(form.elements.platform.value),region=form.elements.region.value;
  if(q.length<2||!platform){toast(tr('Bitte zuerst Titel und Konsole eingeben.'),true);return;}
  const generation=++lookupGeneration;const button=$('#lookup');button.disabled=true;button.textContent=tr('Suche läuft …');const panel=$('#cover-results'),resultGrid=$('#cover-results-grid'),message=$('#cover-result-info');panel.hidden=false;message.textContent=tr('Libretro-Coverkatalog wird durchsucht …');resultGrid.replaceChildren();
  try{const data=await api('/api/covers?'+new URLSearchParams({q,platform,region}));if(generation!==lookupGeneration||!dialog.open)return;
    message.textContent=data.results.length?(data.partial?tr('Katalog nicht erreichbar. Mögliche Dateinamen werden geprüft.'):tr('Passendes Cover auswählen')+' ('+data.results.length+tr(' Treffer).')):tr('Keine Cover gefunden. Versuche eine andere Schreibweise oder lade ein eigenes Bild hoch.');
    let failed=0;for(const result of data.results){const b=el('button','cover-option');b.type='button';const img=el('img');img.alt=result.name;img.referrerPolicy='no-referrer';img.loading='lazy';b.append(img,el('span','',result.title),el('small','',result.name));img.addEventListener('error',()=>{b.disabled=true;b.classList.add('unavailable');img.replaceWith(el('small','',tr('Bild nicht verfügbar')));failed++;if(failed===data.results.length)message.textContent=tr('Kein Bild erreichbar. Versuche es später erneut oder lade ein eigenes Cover hoch.');});img.src=result.url;b.addEventListener('click',()=>{setCover(result.url);panel.hidden=true;toast(tr('Cover ausgewählt. Optional: offline speichern.'));});resultGrid.append(b);}
  }catch(e){if(generation===lookupGeneration)message.textContent=e.message;}finally{if(generation===lookupGeneration){button.disabled=false;button.textContent=tr('Andere Cover bei Libretro suchen');}}
}
async function localize(){const source=coverChange===undefined?coverCurrent:coverChange;const gen=editGeneration;const button=$('#localize');button.disabled=true;button.textContent=tr('Lädt …');try{const data=await api('/api/covers/cache','POST',{url:source});if(gen===editGeneration&&dialog.open){setCover(data.cover);toast(tr('Cover ist jetzt offline verfügbar.'));}}catch(e){if(gen===editGeneration)toast(e.message,true);}finally{if(gen===editGeneration){button.disabled=false;button.textContent=tr('Offline speichern');}}}
function releaseFor(meta,platform){const p=metadataPlatform(meta,platform);return (p&&meta?.platform_dates?.[String(p.id)])||meta?.release_date||'';}
function showIGDBHint(){
  $('#igdb-hint').textContent=igdbEnabled?tr('Titel eingeben, Treffer wählen und Spieldaten übernehmen.'):tr('IGDB ist noch nicht eingerichtet. Twitch-API-Zugangsdaten in der .env hinterlegen.');
}
function showMetaItem(container,label,value){if(!value||(Array.isArray(value)&&!value.length))return;const item=el('div','metadata-item');item.append(el('span','',label),el('strong','',Array.isArray(value)?value.join(', '):String(value)));container.append(item);}
function renderIGDB(){
  const panel=$('#igdb-details');panel.hidden=!igdbCurrent;if(!igdbCurrent)return;
  const meta=igdbCurrent;const p=canonicalPlatform(form.elements.platform.value);const options=$('#igdb-platform-choice');options.replaceChildren(new Option(tr('Konsole auswählen …'),''));
  for(const entry of meta.platforms||[])options.add(new Option(consoleLabel(platformFromIGDB(entry)),entry.label));
  options.value=metadataPlatform(meta,p)?.label||'';$('#igdb-platform-field').hidden=!(meta.platforms||[]).length;
  const data=$('#igdb-metadata');data.replaceChildren();const original=meta.release_date,release=releaseFor(meta,p);
  showMetaItem(data,tr('Erstveröffentlichung'),original);if(release&&release!==original)showMetaItem(data,tr('Veröffentlichung auf dieser Konsole'),release);
  showMetaItem(data,tr('Genres'),meta.genres);showMetaItem(data,tr('Entwickler'),meta.developers);showMetaItem(data,tr('Publisher'),meta.publishers);showMetaItem(data,tr('Spielmodi'),meta.game_modes);showMetaItem(data,tr('Reihe'),meta.franchises);showMetaItem(data,tr('Themen'),meta.themes);if(meta.rating!==null&&meta.rating!==undefined)showMetaItem(data,tr('IGDB-Bewertung'),Math.round(meta.rating)+' / 100'+(meta.rating_count?' ('+meta.rating_count+tr(' Bewertungen)'):''));
  const summary=$('#igdb-summary');summary.hidden=!meta.summary;summary.textContent=meta.summary||'';const source=$('#igdb-source');source.href=meta.url||'https://www.igdb.com/';source.textContent=tr('Spieldaten & Cover: IGDB ↗');
  const cover=coverChange===undefined?coverCurrent:coverChange;$('#igdb-use-cover').hidden=!meta.cover||cover===meta.cover;$('#igdb-cache').disabled=!cover.startsWith('https://images.igdb.com/igdb/image/upload/');
}
function acceptIGDB(meta){
  igdbSeq++;clearTimeout(igdbTimer);igdbCurrent=meta;igdbChanged=true;
  const p=canonicalPlatform(form.elements.platform.value);form.elements.title.value=meta.title;
  if(metadataPlatform(meta,p))form.elements.platform.value=platformInputValue(p);
  else if(meta.platforms?.length===1)form.elements.platform.value=platformInputValue(platformFromIGDB(meta.platforms[0]));
  else if(meta.platforms?.length>1)form.elements.platform.value='';
  if(meta.edition&&!form.elements.edition.value)form.elements.edition.value=meta.edition;
  // Preserve custom user-uploaded covers on existing records; other covers use IGDB automatically.
  const old=coverChange===undefined?coverCurrent:coverChange;
  if(meta.cover&&!(editing&&old.startsWith('/api/games/'))&&!old.startsWith('data:'))setCover(meta.cover);
  $('#igdb-results').hidden=true;$('#cover-results').hidden=true;$('#igdb-lookup').disabled=false;$('#igdb-lookup').textContent=tr('⌕ IGDB durchsuchen');renderIGDB();
  if(meta.platforms?.length>1&&!form.elements.platform.value){$('#igdb-platform-choice').focus();toast(tr('Spieldaten übernommen. Wähle noch deine Konsole.'));}else toast(tr('IGDB-Spieldaten übernommen.'));
}
async function lookupIGDB(){
  clearTimeout(igdbTimer);const q=form.elements.title.value.trim(),platform=canonicalPlatform(form.elements.platform.value);if(q.length<2){toast(tr('Bitte mindestens zwei Zeichen eingeben.'),true);return;}
  const generation=++igdbSeq;const button=$('#igdb-lookup'),panel=$('#igdb-results'),message=$('#igdb-result-info'),grid=$('#igdb-results-grid');button.disabled=true;button.textContent=tr('Suche läuft …');panel.hidden=false;grid.replaceChildren();message.textContent=tr('IGDB wird durchsucht …');
  try{const data=await api('/api/igdb/search','POST',{q,platform});if(generation!==igdbSeq||!dialog.open)return;
    const list=data.results||[];message.textContent=list.length?(list.length+tr(' Treffer')+(data.platform_filtered?tr(' für ')+consoleLabel(platform):'')+tr(' – passenden Titel auswählen.')):tr('Keine Treffer. Prüfe den Titel oder entferne die Konsoleneingabe für eine breitere Suche.');
    for(const result of list){const b=el('button','igdb-result');b.type='button';b.setAttribute('aria-label',result.title+tr(' aus IGDB übernehmen'));const art=el('div','igdb-result-art');if(result.cover){const img=el('img');img.alt='Cover';img.loading='lazy';img.referrerPolicy='no-referrer';img.addEventListener('error',()=>art.replaceChildren(el('span','',tr('Kein Cover'))));img.src=result.cover;art.append(img);}else art.append(el('span','',tr('Kein Cover')));
      const details=el('div','igdb-result-text');details.append(el('strong','igdb-result-title',result.title+(result.release_date?' ('+result.release_date.slice(0,4)+')':'')),el('span','igdb-result-platforms',(result.platforms||[]).map(p=>consoleLabel(platformFromIGDB(p))).join(' · ')||tr('Konsole nicht angegeben')));
      const already=games.filter(g=>g.igdb?.id===result.id);if(already.length)details.append(el('span','igdb-status-bar',tr('Bereits erfasst: ')+already.map(g=>consoleLabel(g.platform)+' / '+statusText[g.status]).join(', ')));
      b.append(art,details,el('span','take',tr('Übernehmen ›')));b.addEventListener('click',()=>acceptIGDB(result));grid.append(b);}
  }catch(error){if(generation===igdbSeq)message.textContent=error.message;}finally{if(generation===igdbSeq){button.disabled=false;button.textContent=tr('⌕ IGDB durchsuchen');}}
}
function cancelIGDBSearch(){igdbSeq++;clearTimeout(igdbTimer);$('#igdb-results').hidden=true;$('#igdb-lookup').disabled=false;$('#igdb-lookup').textContent=tr('⌕ IGDB durchsuchen');}
$('#igdb-lookup').addEventListener('click',lookupIGDB);
$('#igdb-platform-choice').addEventListener('change',e=>{const entry=(igdbCurrent?.platforms||[]).find(p=>p.label===e.target.value);const current=canonicalPlatform(form.elements.platform.value);form.elements.platform.value=entry?platformInputValue(metadataPlatform(igdbCurrent,current)?.label===entry.label?current:platformFromIGDB(entry)):'';renderIGDB();updateCoverPreview();});
$('#igdb-unlink').addEventListener('click',()=>{igdbCurrent=null;igdbChanged=true;renderIGDB();toast(tr('IGDB-Verknüpfung entfernt. Eigene Daten und Cover bleiben erhalten.'));});
$('#igdb-use-cover').addEventListener('click',()=>{if(igdbCurrent?.cover){setCover(igdbCurrent.cover);renderIGDB();}});
$('#game-title').addEventListener('keydown',e=>{if(e.key==='Enter'&&igdbEnabled){e.preventDefault();lookupIGDB();}});
dialog.addEventListener('close',()=>{igdbSeq++;clearTimeout(igdbTimer);});
// Only explicit confirmation of the displayed entries permits a duplicate save.
function showDuplicateWarning(matches){
  const dlg=$('#duplicate-dialog'),list=$('#duplicate-matches');
  list.replaceChildren();
  for(const match of matches){
    const row=el('div','duplicate-match'),platform=el('div','platform-label');
    platform.append(dot(match.platform),el('span','console-display-label',consoleLabel(match.platform)));
    row.append(el('strong','duplicate-match-title',match.title),platform);
    const meta=el('div','duplicate-match-meta');
    meta.append(el('span','info-status '+match.status,(statusIcon[match.status]||'')+' '+(statusText[match.status]||match.status)));
    if(match.region)meta.append(el('span','tag',tr(match.region)));
    if(match.edition)meta.append(el('span','tag',match.edition));
    row.append(meta);list.append(row);
  }
  dlg.returnValue='cancel';
  return new Promise(resolve=>{
    dlg.addEventListener('close',()=>resolve(dlg.returnValue==='confirm'),{once:true});
    dlg.showModal();
    $('#duplicate-cancel').focus();
  });
}
$('#duplicate-cancel').addEventListener('click',()=>$('#duplicate-dialog').close('cancel'));
$('#duplicate-confirm').addEventListener('click',()=>$('#duplicate-dialog').close('confirm'));
async function saveGameWithWarning(data,savedEntry,generation){
  const path=savedEntry?'/api/games/'+savedEntry.id:'/api/games',method=savedEntry?'PUT':'POST';
  let payload={...data};
  while(generation===editGeneration&&dialog.open){
    try{await api(path,method,payload);return true;}
    catch(error){
      if(error.status!==409||error.data?.code!=='duplicate_game'||!Array.isArray(error.data.matches)||!error.data.matches.length)throw error;
      if(generation!==editGeneration||!dialog.open)return false;
      const confirmed=await showDuplicateWarning(error.data.matches);
      if(!confirmed||generation!==editGeneration||!dialog.open)return false;
      payload={...data,confirm_duplicate_ids:error.data.matches.map(match=>match.id)};
    }
  }
  return false;
}
form.addEventListener('submit',async e=>{
  e.preventDefault();const button=$('#save-game');if(button.disabled)return;if(ambiguousPlatform(form.elements.platform.value)){toast(tr('Dieser Anzeigename ist mehrdeutig. Bitte wähle den Originalnamen der Konsole.'),true);return;}const savedEntry=editing,generation=editGeneration;button.disabled=true;$('#form-error').hidden=true;
  const data=Object.fromEntries(new FormData(form));data.platform=canonicalPlatform(data.platform);delete data.coverUrl;if(coverChange!==undefined)data.cover=coverChange;if(igdbChanged)data.igdb=igdbCurrent||{};
  let cacheFailed=false;
  try{if(typeof data.cover==='string'&&data.cover.startsWith('https://images.igdb.com/igdb/image/upload/')&&$('#igdb-cache').checked){button.textContent=tr('Cover wird gespeichert …');try{const cached=await api('/api/covers/cache','POST',{url:data.cover});data.cover=cached.cover;}catch(error){cacheFailed=true;}}if(generation===editGeneration)button.textContent=tr('Speichert …');if(!await saveGameWithWarning(data,savedEntry,generation))return;if(generation===editGeneration&&dialog.open)dialog.close();toast(cacheFailed?tr('Spiel gespeichert. Cover bleibt als Online-Link erhalten.'):savedEntry?tr('Spiel aktualisiert.'):tr('Spiel hinzugefügt.'));await load();}
  catch(error){if(generation===editGeneration&&dialog.open){$('#form-error').textContent=error.message;$('#form-error').hidden=false;$('#form-error').scrollIntoView({block:'nearest'});}else toast(error.message,true);}finally{if(generation===editGeneration){button.disabled=false;button.textContent=tr('Spiel speichern');}}
});
$('#delete-game').addEventListener('click',async()=>{if(!editing||!confirm(tr('„')+editing.title+tr('“ wirklich löschen?')))return;try{await api('/api/games/'+editing.id,'DELETE');dialog.close();toast(tr('Spiel gelöscht.'));await load();}catch(e){toast(e.message,true);}});
$('#cover-upload').addEventListener('change',e=>uploadImage(e.target.files[0]));$('#cover-url').addEventListener('input',e=>{coverChange=e.target.value.trim();updateCoverPreview();renderIGDB();});$('#remove-cover').addEventListener('click',()=>setCover(''));$('#localize').addEventListener('click',localize);$('#lookup').addEventListener('click',lookup);
$('#game-platform').addEventListener('input',()=>{cancelIGDBSearch();renderIGDB();lookupGeneration++;$('#lookup').disabled=false;$('#lookup').textContent=tr('Andere Cover bei Libretro suchen');$('#cover-results').hidden=true;updateCoverPreview();});
$('#game-title').addEventListener('input',()=>{cancelIGDBSearch();if(igdbEnabled&&!editing&&!igdbCurrent&&form.elements.title.value.trim().length>=3)igdbTimer=setTimeout(lookupIGDB,650);lookupGeneration++;$('#lookup').disabled=false;$('#lookup').textContent=tr('Andere Cover bei Libretro suchen');$('#cover-results').hidden=true;});
$$('.close-dialog').forEach(b=>b.addEventListener('click',()=>b.closest('dialog').close()));
$('#add').addEventListener('click',()=>openGame());$('#empty-add').addEventListener('click',()=>openGame());$('#clear').addEventListener('click',resetFilters);$('#reset-filters').addEventListener('click',resetFilters);
$('#search').addEventListener('input',filter);for(const id of ['platform-filter','region-filter','play-filter','sort'])$('#'+id).addEventListener('change',filter);$('#status-filter').addEventListener('change',()=>{view=$('#status-filter').value||'all';filter();});
$('#grid-mode').addEventListener('click',()=>setMode('grid'));$('#list-mode').addEventListener('click',()=>setMode('list'));
$('#menu').addEventListener('click',()=>{const open=$('#sidebar').classList.toggle('open');$('#menu').setAttribute('aria-expanded',String(open));});
document.addEventListener('click',e=>{if($('#sidebar').classList.contains('open')&&!$('#sidebar').contains(e.target)&&!$('#menu').contains(e.target))closeMenu();});
document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&!dialog.open&&!$('#data-dialog').open&&!$('#console-dialog').open&&!document.querySelector('dialog[open]')){e.preventDefault();$('#search').focus();}});
$('#demo').addEventListener('click',async()=>{if(!confirm(tr('Acht Beispielspiele mit externen Cover-Links in die leere Sammlung eintragen?')))return;try{await api('/api/demo','POST');await load();toast(tr('Beispieldaten geladen.'));}catch(e){toast(e.message,true);}});
async function showStorage(){
  if(!isAdmin())return;
  const source=$('#storage-source'),db=$('#storage-db');source.textContent=tr('Wird geladen …');db.textContent='—';
  try{const data=await api('/api/storage');source.textContent=data.source||tr('Im Docker-Template unter Appdata festgelegt.');db.textContent=data.container_path+'/'+data.database;}
  catch(e){source.textContent=tr('Speicherort nicht verfügbar.');toast(e.message,true);}
}
$('#manage').addEventListener('click',()=>{closeMenu();fillPreferences();renderStatusManagement();$('#data-status').textContent='';$('#data-dialog').showModal();showStorage();});
async function importFile(kind,input){const file=input.files[0];if(!file)return;const message=$('#data-status');if(kind==='restore'&&!confirm(tr('Achtung: Die aktuelle Sammlung wird vollständig durch dieses Backup ersetzt. Fortfahren?'))){input.value='';return;}input.disabled=true;message.textContent=tr('Datei wird verarbeitet …');try{if(file.size>95*1024*1024)throw Error(tr('Die Datei ist größer als 95 MB.'));const text=await file.text();let data;if(kind==='restore')data=await api('/api/restore','POST',JSON.parse(text));else data=await api('/api/import.csv','POST',{csv:text});if(kind==='restore'){prefs=await api('/api/settings');applyPreferences();fillPreferences();}await load();renderStatusManagement();message.textContent=kind==='restore'?data.count+tr(' Spiele wiederhergestellt.'):data.count+tr(' Spiele hinzugefügt; ')+data.skipped+tr(' Dubletten übersprungen.');toast(message.textContent);}catch(e){message.textContent=tr('Fehler: ')+e.message;toast(message.textContent,true);}finally{input.value='';input.disabled=false;}}
$('#restore-file').addEventListener('change',e=>importFile('restore',e.target));$('#csv-file').addEventListener('change',e=>importFile('csv',e.target));
const DEFAULT_LAYOUT={sidebar_width:240,card_size:190};
const dataDialog=$('#data-dialog'),resizer=$('#sidebar-resizer');
const clampInt=(value,lo,hi,fallback)=>Number.isFinite(Number(value))?Math.max(lo,Math.min(hi,Math.round(Number(value)))):fallback;
function layoutValues(data){
  return {sidebar_width:clampInt(data.sidebar_width,180,460,240),card_size:clampInt(data.card_size,130,330,190)};
}
function applyLayout(data){
  const layout=layoutValues(data),root=document.documentElement;
  root.style.setProperty('--sidebar-width',layout.sidebar_width+'px');
  root.style.setProperty('--game-card-size',layout.card_size+'px');
  resizer.setAttribute('aria-valuenow',String(layout.sidebar_width));
  resizer.setAttribute('aria-valuetext',layout.sidebar_width+' px');
}
function applyPreferences(){
  setUILanguage(prefs.language);document.documentElement.dataset.theme=prefs.theme;applyLayout(prefs);
  document.querySelector('meta[name=theme-color]').setAttribute('content',prefs.theme==='light'?'#edf1f0':'#11151d');
  applyStatusLabels();
  const locale=prefs.language==='en'?'en-GB':'de-DE';eur=new Intl.NumberFormat(locale,{style:'currency',currency:prefs.currency==='USD'?'USD':'EUR'});collator=new Intl.Collator(locale,{numeric:true,sensitivity:'base'});
}
function readLayoutFields(){return layoutValues({sidebar_width:$('#pref-sidebar-width').value,card_size:$('#pref-card-size').value});}
function updateLayoutFields(data){
  const layout=layoutValues(data);
  $('#pref-sidebar-width').value=layout.sidebar_width;$('#sidebar-width-value').textContent=layout.sidebar_width+' px';
  $('#pref-card-size').value=layout.card_size;$('#card-size-value').textContent=layout.card_size+' px';
}
function fillPreferences(){
  $('#pref-language').value=prefs.language;$('#pref-theme').value=prefs.theme;$('#pref-region').value=prefs.region;$('#pref-currency').value=prefs.currency||'EUR';$('#pref-show-owned').checked=prefs.show_owned!==false;$('#pref-show-spent').checked=prefs.show_spent!==false;updateLayoutFields(prefs);
}
function previewLayout(){const layout=readLayoutFields();updateLayoutFields(layout);applyLayout(layout);}
for(const id of ['pref-sidebar-width','pref-card-size'])$('#'+id).addEventListener('input',previewLayout);
$('#reset-layout').addEventListener('click',()=>{updateLayoutFields(DEFAULT_LAYOUT);previewLayout();});
dataDialog.addEventListener('close',()=>{applyLayout(prefs);});
let settingsQueue=Promise.resolve();
function writeSettings(changes){
  const job=settingsQueue.then(()=>api('/api/settings','PUT',changes));
  settingsQueue=job.catch(()=>{});
  return job;
}
$('#save-settings').addEventListener('click',async()=>{
  const button=$('#save-settings');if(button.disabled)return;button.disabled=true;
  const changes={language:$('#pref-language').value,theme:$('#pref-theme').value,region:$('#pref-region').value,currency:$('#pref-currency').value,show_owned:$('#pref-show-owned').checked,show_spent:$('#pref-show-spent').checked,...readLayoutFields()};
  try{prefs=await writeSettings(changes);applyPreferences();fillPreferences();render();renderStatusManagement();showIGDBHint();$('#data-status').textContent=tr('Voreinstellungen gespeichert.');toast(tr('Voreinstellungen gespeichert.'));}
  catch(e){toast(e.message,true);}finally{button.disabled=false;}
});
// Drag the desktop separator. Only commit on release; keyboard changes use the same persistent setting.
let sidebarDrag=null,sidebarRevision=0;
function liveSidebarWidth(width){
  const value=clampInt(width,180,460,DEFAULT_LAYOUT.sidebar_width);
  document.documentElement.style.setProperty('--sidebar-width',value+'px');
  resizer.setAttribute('aria-valuenow',String(value));resizer.setAttribute('aria-valuetext',value+' px');
  return value;
}
function currentSidebarWidth(){return clampInt(resizer.getAttribute('aria-valuenow'),180,460,prefs.sidebar_width);}
function maxDragWidth(){return Math.max(180,Math.min(460,Math.floor(window.innerWidth*.46)));}
async function commitSidebarWidth(width){
  if(!isAdmin()){applyLayout(prefs);return;}
  const revision=++sidebarRevision,value=liveSidebarWidth(width);
  try{
    prefs=await writeSettings({sidebar_width:value});
    if(revision===sidebarRevision&&!sidebarDrag&&!dataDialog.open){applyLayout(prefs);updateLayoutFields(prefs);}
  }catch(e){if(revision===sidebarRevision&&!sidebarDrag&&!dataDialog.open)applyLayout(prefs);toast(e.message,true);}
}
resizer.addEventListener('pointerdown',event=>{
  if(!isAdmin())return;
  if(event.button!==0||sidebarDrag||window.innerWidth<=760)return;
  event.preventDefault();resizer.focus({preventScroll:true});resizer.setPointerCapture(event.pointerId);
  sidebarRevision++;
  sidebarDrag={id:event.pointerId,startX:event.clientX,startWidth:$('#sidebar').getBoundingClientRect().width,previous:currentSidebarWidth(),value:currentSidebarWidth(),moved:false};
  document.documentElement.classList.add('sidebar-dragging');
});
resizer.addEventListener('pointermove',event=>{
  if(!sidebarDrag||sidebarDrag.id!==event.pointerId)return;
  const delta=event.clientX-sidebarDrag.startX;
  if(!sidebarDrag.moved&&Math.abs(delta)<2)return;
  sidebarDrag.moved=true;
  sidebarDrag.value=liveSidebarWidth(Math.min(maxDragWidth(),sidebarDrag.startWidth+delta));
});
function endSidebarDrag(event,cancel=false){
  if(!sidebarDrag||sidebarDrag.id!==event.pointerId)return;
  const drag=sidebarDrag;sidebarDrag=null;document.documentElement.classList.remove('sidebar-dragging');
  if(resizer.hasPointerCapture(event.pointerId))resizer.releasePointerCapture(event.pointerId);
  if(cancel)liveSidebarWidth(drag.previous);
  else if(drag.moved)commitSidebarWidth(drag.value);
}
resizer.addEventListener('pointerup',event=>endSidebarDrag(event));
resizer.addEventListener('pointercancel',event=>endSidebarDrag(event,true));
resizer.addEventListener('lostpointercapture',event=>endSidebarDrag(event,true));
resizer.addEventListener('keydown',event=>{
  if(!isAdmin())return;
  if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;
  event.preventDefault();
  const actual=$('#sidebar').getBoundingClientRect().width;
  const current=Math.min(currentSidebarWidth(),Math.round(actual));
  const next=event.key==='Home'?180:event.key==='End'?maxDragWidth():Math.min(maxDragWidth(),current+(event.key==='ArrowRight'?10:-10));
  commitSidebarWidth(next);
});
async function syncConsoles(manual=true){if(syncing)return;syncing=true;const button=$('#sync-consoles');button.disabled=true;for(const c of consoles)if(!c.igdb?.id)syncAttempted.add(c.name);try{const result=await api('/api/consoles/sync','POST');consoles=await api('/api/consoles');render();if(manual){const msg=result.count?result.count+tr(' Konsolen aktualisiert.'):tr('Keine fehlenden bekannten Konsolendaten gefunden.');$('#data-status').textContent=msg;toast(msg);}}catch(e){if(manual)toast(e.message,true);}finally{syncing=false;button.disabled=false;}}
$('#sync-consoles').addEventListener('click',()=>syncConsoles(true));
const consoleDialog=$('#console-dialog'),consoleForm=$('#console-form');
let consoleEditing=null,consoleSelected=null,consoleSeq=0,consoleSession=0,consolePhotoChange,consolePhotoBusy=false;
function makeConsoleArt(meta){const wrapper=el('div','console-result-art');showConsolePhoto(wrapper,meta.label||meta.name,meta);return wrapper;}
function renderConsolePhoto(){
  const name=($('#console-name').value||consoleSelected?.label||'').trim();
  const custom=consolePhotoChange===undefined?(consoleEditing?.photo||''):consolePhotoChange;
  const photo=showConsolePhoto($('#console-photo-preview'),name,consoleSelected||consoleEditing?.igdb,custom);
  const own=!!custom;
  $('#console-photo-status').textContent=own?tr('Eigenes Konsolenbild'):photo.catalog?tr('Integrierte Pixelart · lokal gespeichert'):tr('Kein spezielles Pixelart-Symbol. Du kannst ein eigenes hinzufügen.');
  $('#remove-console-photo').hidden=!own;
}
function renderConsoleDetails(){
  renderConsolePhoto();const d=$('#console-details');d.hidden=!consoleSelected;if(!consoleSelected)return;
  const m=consoleSelected;$('#console-detail-name').textContent=m.name||m.label;$('#console-detail-abbr').textContent=m.abbreviation||'';
  const details=$('#console-meta');details.replaceChildren();showMetaItem(details,tr('Hersteller'),m.manufacturers);showMetaItem(details,tr('Familie'),m.family);showMetaItem(details,tr('Generation'),m.generation);showMetaItem(details,tr('Plattformtyp'),m.type);showMetaItem(details,tr('Erstveröffentlichung'),m.release_date);
  $('#console-summary').hidden=!m.summary;$('#console-summary').textContent=m.summary||'';$('#console-source').href=m.url||'https://www.igdb.com/platforms';
}
function openConsole(c=null){
  closeMenu();consoleSeq++;consoleSession++;consoleEditing=c;consoleSelected=c?.igdb?.id?c.igdb:null;consolePhotoChange=undefined;consolePhotoBusy=false;
  consoleForm.reset();$('#console-title').textContent=c?tr('Konsolendetails'):tr('Konsole hinzufügen');$('#console-name').value=c?.name||'';$('#console-name').readOnly=!!c;$('#console-display-name').value=c?.display_name||'';$('#console-query-field').hidden=!c;$('#console-query').value=c?.name||'';$('#console-results').hidden=true;$('#console-results-list').replaceChildren();$('#console-error').hidden=true;$('#delete-console').hidden=!c;$('#console-search').disabled=false;$('#save-console').disabled=false;$('#console-photo-upload').disabled=false;
  renderConsoleDetails();consoleDialog.showModal();if(!c)$('#console-name').focus();
}
async function uploadConsolePhoto(file){
  if(!file||consolePhotoBusy)return;const session=consoleSession;
  consolePhotoBusy=true;$('#console-photo-upload').disabled=true;$('#save-console').disabled=true;
  try{
    if(file.size>25*1024*1024)throw Error(tr('Das Originalbild darf maximal 25 MB groß sein.'));
    const bitmap=await createImageBitmap(file),ratio=Math.min(1,600/Math.max(bitmap.width,bitmap.height));
    const canvas=el('canvas');canvas.width=Math.max(1,Math.round(bitmap.width*ratio));canvas.height=Math.max(1,Math.round(bitmap.height*ratio));
    const ctx=canvas.getContext('2d');const keepAlpha=file.type==='image/png';
    if(!keepAlpha){ctx.fillStyle='#f6f5f2';ctx.fillRect(0,0,canvas.width,canvas.height);}
    ctx.drawImage(bitmap,0,0,canvas.width,canvas.height);bitmap.close();
    const data=canvas.toDataURL(keepAlpha?'image/png':'image/jpeg',.91);
    if(session===consoleSession&&consoleDialog.open){consolePhotoChange=data;renderConsolePhoto();}
  }catch(e){if(session===consoleSession)toast(tr('Bild konnte nicht geladen werden: ')+e.message,true);}
  finally{if(session===consoleSession){consolePhotoBusy=false;$('#console-photo-upload').value='';$('#console-photo-upload').disabled=false;$('#save-console').disabled=false;}}
}
$('#console-name').addEventListener('input',renderConsolePhoto);
$('#console-photo-upload').addEventListener('change',e=>uploadConsolePhoto(e.target.files[0]));
$('#remove-console-photo').addEventListener('click',()=>{if(!consolePhotoBusy){consolePhotoChange='';renderConsolePhoto();}});
async function searchConsoles(){const q=(consoleEditing?$('#console-query').value:$('#console-name').value).trim();if(q.length<2){toast(tr('Bitte mindestens zwei Zeichen eingeben.'),true);return;}const generation=++consoleSeq;const button=$('#console-search');button.disabled=true;$('#console-results').hidden=false;const message=$('#console-result-info'),grid=$('#console-results-list');message.textContent=tr('IGDB wird durchsucht …');grid.replaceChildren();try{const data=await api('/api/igdb/platforms','POST',{q});if(generation!==consoleSeq||!consoleDialog.open)return;message.textContent=data.results.length?data.results.length+tr(' passende Konsolen – Treffer auswählen.'):tr('Keine passenden Konsolen gefunden.');for(const m of data.results){const b=el('button','igdb-result');b.type='button';const details=el('div','igdb-result-text');details.append(el('strong','igdb-result-title',m.name),el('span','igdb-result-platforms',[m.abbreviation,m.family,m.release_date?.slice(0,4)].filter(Boolean).join(' · ')));b.append(makeConsoleArt(m),details,el('span','take',tr('Übernehmen ›')));b.addEventListener('click',()=>{consoleSelected=m;if(!consoleEditing)$('#console-name').value=m.label||m.name;$('#console-results').hidden=true;renderConsoleDetails();toast(tr('Konsole aus IGDB übernommen.'));});grid.append(b);}}catch(e){if(generation===consoleSeq)message.textContent=e.message;}finally{if(generation===consoleSeq)button.disabled=false;}}
$('#add-console').addEventListener('click',()=>openConsole());$('#console-search').addEventListener('click',searchConsoles);for(const input of [$('#console-name'),$('#console-query')])input.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();searchConsoles();}});
consoleForm.addEventListener('submit',async e=>{e.preventDefault();const button=$('#save-console');if(button.disabled)return;button.disabled=true;const generation=consoleSeq,record=consoleEditing,meta=consoleSelected;const name=(record?.name||$('#console-name').value).trim();const payload={name,igdb:meta||{}};const displayName=$('#console-display-name').value.trim();if(record||displayName)payload.display_name=displayName;if(consolePhotoChange!==undefined)payload.photo=consolePhotoChange;try{await api('/api/consoles','POST',payload);if(generation===consoleSeq&&consoleDialog.open)consoleDialog.close();toast(tr('Konsole gespeichert.'));await load();}catch(e){if(generation===consoleSeq){$('#console-error').hidden=false;$('#console-error').textContent=e.message;}else toast(e.message,true);}finally{if(generation===consoleSeq)button.disabled=false;}});
$('#delete-console').addEventListener('click',async()=>{
  const record=consoleEditing,button=$('#delete-console');
  if(!record||button.disabled||!confirm(platformOptionLabel(record.name)+tr(' wirklich entfernen?')))return;
  button.disabled=true;let payload={};
  try{
    while(consoleDialog.open&&consoleEditing===record){
      try{await api('/api/consoles/'+record.id,'DELETE',payload);consoleDialog.close();toast(tr('Konsole entfernt.'));await load();break;}
      catch(e){
        if(e.status!==409||e.data?.code!=='console_has_games')throw e;
        const message=tr('ACHTUNG: Alle folgenden Einträge werden unwiderruflich gelöscht:')+'\n'+consoleLabel(record.name)+' · '+e.data.count+' '+tr('Spiele')+'\n\n'+tr('Konsole und sämtliche zugehörigen Spiele wirklich löschen?');
        if(!confirm(message))break;
        payload={confirm_game_ids:e.data.game_ids};
      }
    }
  }catch(e){toast(e.message,true);}finally{button.disabled=false;}
});
consoleDialog.addEventListener('close',()=>{consoleSeq++;consoleSession++;});
function fillStatusIconSelect(select,key,value=''){
  select.replaceChildren(...statusIconChoices.map(([id,glyph,label])=>new Option((glyph||defaultStatusIcons[key]||'•')+'  '+tr(label),id)));
  select.value=value;
  select.setAttribute('aria-label',tr('Statussymbol'));
}
function renderStatusManagement(){
  const list=$('#status-list');list.replaceChildren();
  if(!isAdmin())return;
  const newSelect=$('#new-status-icon');fillStatusIconSelect(newSelect,'',newSelect.value);
  for(const status of statusCatalog){
    const key=status.id,count=games.filter(g=>g.status===key).length,protectedStatus=key==='owned';
    const row=el('div','status-management-row'),info=el('div','status-edit-info');
    const label=el('input');label.type='text';label.value=statusName(key);label.maxLength=48;label.disabled=protectedStatus||count>0;label.setAttribute('aria-label',statusName(key));
    const icon=el('select','status-icon-select');fillStatusIconSelect(icon,key,status.icon||'');
    const iconField=el('label','status-icon-field');iconField.append(el('span','hint',tr('Statussymbol')),icon);
    info.append(label,iconField,el('small','hint',count+' '+tr('Spiele')+(protectedStatus?' · '+tr('Standardstatus'):count?' · '+tr('In Verwendung'):'')));
    const actions=el('div','status-actions');
    const save=el('button','secondary small-btn',tr('Speichern'));save.type='button';save.disabled=true;
    const changes=()=>{
      const payload={};if(!label.disabled&&label.value.trim()!==statusName(key))payload.label=label.value;
      if(icon.value!==(status.icon||''))payload.icon=icon.value;
      return payload;
    };
    let saving=false;
    const updateSave=()=>{save.disabled=saving||!Object.keys(changes()).length;};
    label.addEventListener('input',updateSave);icon.addEventListener('change',updateSave);
    save.addEventListener('click',async()=>{
      const payload=changes();if(saving||!Object.keys(payload).length)return;saving=true;updateSave();
      try{await api('/api/statuses/'+key,'PUT',payload);await load();renderStatusManagement();toast(tr('Status gespeichert.'));}
      catch(error){toast(error.message,true);}finally{saving=false;updateSave();}
    });
    actions.append(save);
    if(!protectedStatus){
      const del=el('button','danger small-btn',tr('Löschen'));del.type='button';del.disabled=count>0;
      del.addEventListener('click',async()=>{if(!confirm(statusName(key)+tr(' wirklich entfernen?')))return;del.disabled=true;try{await api('/api/statuses/'+key,'DELETE');await load();renderStatusManagement();toast(tr('Status entfernt.'));}catch(error){toast(error.message,true);del.disabled=false;}});
      actions.append(del);
    }
    row.append(info,actions);list.append(row);
  }
}
async function createStatus(){
  const input=$('#new-status-name'),icon=$('#new-status-icon'),button=$('#add-status');if(button.disabled||!input.value.trim())return;button.disabled=true;
  try{await api('/api/statuses','POST',{label:input.value,icon:icon.value});input.value='';icon.value='';await load();renderStatusManagement();toast(tr('Status hinzugefügt.'));}
  catch(error){toast(error.message,true);}finally{button.disabled=false;}
}
$('#add-status').addEventListener('click',createStatus);
$('#new-status-name').addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();createStatus();}});
const eventNames={
  login:'Angemeldet',login_failed:'Fehlgeschlagene Anmeldung',logout:'Abgemeldet',game_created:'Spiel hinzugefügt',game_updated:'Spiel bearbeitet',game_deleted:'Spiel gelöscht',game_status:'Spielstatus geändert',
  console_created:'Konsole hinzugefügt',console_updated:'Konsole bearbeitet',console_deleted:'Konsole gelöscht',consoles_synced:'Konsolen abgeglichen',settings_changed:'Einstellungen geändert',
  status_created:'Status hinzugefügt',status_renamed:'Status umbenannt',status_icon_changed:'Statussymbol geändert',status_deleted:'Status gelöscht',backup_created:'Backup heruntergeladen',backup_restored:'Backup wiederhergestellt',csv_exported:'CSV exportiert',csv_imported:'CSV importiert',
  demo_loaded:'Beispieldaten geladen',user_created:'Benutzer hinzugefügt',user_deleted:'Benutzer gelöscht',password_changed:'Passwort geändert',password_reset:'Passwort zurückgesetzt',activity_cleared:'Protokoll geleert'
};
const logFields={language:'Sprache',theme:'Design',region:'Standardregion',sidebar_width:'Breite der Seitenleiste',card_size:'Größe der Spiele-Vorschau',currency:'Währung',show_owned:'Im Besitz anzeigen',show_spent:'Investiert anzeigen'};
let activityBefore=null,activityGeneration=0;
function activityDetail(entry){
  const d=entry.details||{},parts=[];
  if(d.platform)parts.push(consoleLabel(d.platform));
  if(Number.isInteger(d.count))parts.push(d.count+' '+(entry.action==='consoles_synced'?tr('Konsolen'):tr('Spiele')));
  if(Number.isInteger(d.skipped))parts.push(d.skipped+tr(' Dubletten übersprungen.'));
  if(d.from&&d.to)parts.push(tr(d.from)+' → '+tr(d.to));
  if(d.new)parts.push('→ '+d.new);
  if(Array.isArray(d.fields))parts.push(d.fields.map(k=>tr(logFields[k]||k)).join(', '));
  return parts.join(' · ');
}
async function loadActivity(reset=true){
  const generation=++activityGeneration,list=$('#activity-list'),more=$('#activity-more'),refresh=$('#activity-refresh');
  if(reset){activityBefore=null;list.replaceChildren();}
  more.disabled=true;refresh.disabled=true;
  try{
    const result=await api('/api/activity'+(activityBefore?'?before='+activityBefore:''));
    if(generation!==activityGeneration)return;
    if(reset&&!result.entries.length)list.append(el('p','hint',tr('Noch keine Aktivitäten.')));
    for(const entry of result.entries){
      const row=el('article','activity-row'),main=el('div','activity-main'),header=el('div','activity-header');
      header.append(el('strong','',tr(eventNames[entry.action]||entry.action)),el('span','activity-time',new Date(entry.at).toLocaleString(prefs.language==='en'?'en-GB':'de-DE')));
      main.append(header);
      if(entry.subject)main.append(el('div','activity-subject',entry.subject));
      const detail=activityDetail(entry);if(detail)main.append(el('small','hint',detail));
      row.append(el('span','activity-dot'),main,el('span','activity-actor',entry.actor));list.append(row);
    }
    if(result.entries.length)activityBefore=result.entries.at(-1).id;
    more.hidden=!result.more;
  }catch(error){toast(error.message,true);}finally{if(generation===activityGeneration){more.disabled=false;refresh.disabled=false;}}
}
$('#activity-open').addEventListener('click',()=>{closeMenu();$('#activity-dialog').showModal();loadActivity();});
$('#activity-refresh').addEventListener('click',()=>loadActivity());
$('#activity-more').addEventListener('click',()=>loadActivity(false));
$('#activity-clear').addEventListener('click',async()=>{if(!confirm(tr('Aktivitätsprotokoll wirklich leeren?')))return;try{await api('/api/activity','DELETE',{confirm:true});await loadActivity();}catch(error){toast(error.message,true);}});
function setFormError(id,error){const node=$(id);node.textContent=error?.message||'';node.hidden=!error;}
function initAccountUI(){
  $('#signed-in-user').textContent=sessionUser.username;
  for(const id of ['admin-prefs','status-settings','users-settings','restore-settings','activity-clear','storage-settings'])$('#'+id).hidden=!isAdmin();
  if(!isAdmin()){resizer.setAttribute('aria-disabled','true');resizer.tabIndex=-1;}
}
$('#logout').addEventListener('click',async()=>{try{await api('/api/logout','POST');location.replace('/login');}catch(error){toast(error.message,true);}});
function checkPasswordConfirmation(form,report=false){
  const password=form.elements.password,confirmation=form.elements.password_confirmation;
  const feedback=form.querySelector('[data-password-feedback]');
  const populated=!!password.value&&!!confirmation.value;
  const mismatch=populated&&password.value!==confirmation.value;
  const valid=populated&&!mismatch&&password.value.length>=10&&password.value.length<=256;
  confirmation.setCustomValidity(mismatch?tr('Die Passwörter stimmen nicht überein.'):'');
  feedback.hidden=!mismatch&&!valid;
  feedback.textContent=mismatch?tr('Die Passwörter stimmen nicht überein.'):valid?tr('Passwörter stimmen überein.'):'';
  feedback.classList.toggle('password-mismatch',mismatch);
  feedback.classList.toggle('password-match-ok',valid);
  if(report&&!valid)form.reportValidity();
  return valid;
}
function bindPasswordConfirmation(form){
  for(const name of ['password','password_confirmation'])form.elements[name].addEventListener('input',()=>checkPasswordConfirmation(form));
}
function resetPasswordForm(form){form.reset();checkPasswordConfirmation(form);}
const accountForm=$('#account-form');
bindPasswordConfirmation(accountForm);
$('#account-open').addEventListener('click',()=>{resetPasswordForm(accountForm);setFormError('#account-error');$('#account-dialog').showModal();});
accountForm.addEventListener('submit',async e=>{e.preventDefault();const button=accountForm.querySelector('button[type=submit]');if(button.disabled||!checkPasswordConfirmation(accountForm,true))return;button.disabled=true;setFormError('#account-error');try{await api('/api/account/password','PUT',Object.fromEntries(new FormData(accountForm)));resetPasswordForm(accountForm);$('#account-dialog').close();toast(tr('Passwort gespeichert.'));}catch(error){setFormError('#account-error',error);}finally{button.disabled=false;}});
let resettingUser=null;
const createUserForm=$('#user-create-form'),resetUserForm=$('#reset-user-form');
bindPasswordConfirmation(createUserForm);bindPasswordConfirmation(resetUserForm);
async function loadUsers(){
  const list=$('#users-list');list.replaceChildren();setFormError('#users-error');
  try{const users=await api('/api/users');for(const user of users){
    const row=el('div','user-row'),who=el('div','user-who');
    who.append(el('strong','',user.username),el('small','hint',tr(user.role==='admin'?'Administrator':'Mitglied')+(user.id===sessionUser.id?' · '+tr('Du'):'')));
    row.append(who);
    if(user.id!==sessionUser.id){
      const reset=el('button','secondary small-btn',tr('Passwort zurücksetzen'));reset.type='button';
      reset.addEventListener('click',()=>{resettingUser=user;resetPasswordForm(resetUserForm);setFormError('#reset-user-error');$('#reset-user-name').textContent=user.username;$('#reset-user-dialog').showModal();});
      const del=el('button','danger small-btn',tr('Löschen'));del.type='button';del.addEventListener('click',async()=>{if(!confirm(user.username+tr(' wirklich entfernen?')))return;del.disabled=true;try{await api('/api/users/'+user.id,'DELETE');await loadUsers();toast(tr('Benutzer gelöscht.'));}catch(error){setFormError('#users-error',error);del.disabled=false;}});
      const actions=el('div','user-actions');actions.append(reset,del);row.append(actions);
    }
    list.append(row);
  }}catch(error){setFormError('#users-error',error);}
}
$('#users-open').addEventListener('click',()=>{resetPasswordForm(createUserForm);$('#users-dialog').showModal();loadUsers();});
createUserForm.addEventListener('submit',async e=>{e.preventDefault();const button=createUserForm.querySelector('button[type=submit]');if(button.disabled||!checkPasswordConfirmation(createUserForm,true))return;button.disabled=true;setFormError('#users-error');try{await api('/api/users','POST',Object.fromEntries(new FormData(createUserForm)));resetPasswordForm(createUserForm);await loadUsers();toast(tr('Benutzer hinzugefügt.'));}catch(error){setFormError('#users-error',error);}finally{button.disabled=false;}});
resetUserForm.addEventListener('submit',async e=>{e.preventDefault();if(!resettingUser)return;const button=resetUserForm.querySelector('button[type=submit]');if(button.disabled||!checkPasswordConfirmation(resetUserForm,true))return;button.disabled=true;setFormError('#reset-user-error');try{await api('/api/users/'+resettingUser.id,'PUT',Object.fromEntries(new FormData(resetUserForm)));resetPasswordForm(resetUserForm);$('#reset-user-dialog').close();toast(tr('Passwort gespeichert.'));}catch(error){setFormError('#reset-user-error',error);}finally{button.disabled=false;}});

(async()=>{try{sessionUser=(await api('/api/session')).user;if(!sessionUser){location.replace('/login');return;}initAccountUI();platforms=await api('/platforms.json');prefs=await api('/api/settings');applyPreferences();try{igdbEnabled=(await api('/api/igdb/status')).configured;}catch{}showIGDBHint();try{mode=localStorage.getItem('pixelarchive-view')==='list'?'list':'grid';}catch{}await load();setMode(mode);}catch(e){toast(tr('Sammlung konnte nicht geladen werden: ')+e.message,true);$('#empty').hidden=false;$('#empty-title').textContent=tr('Verbindung zum Server fehlgeschlagen.');$('#empty-text').textContent=tr('Prüfe, ob der Container läuft, und lade diese Seite neu.');$('#demo').hidden=true;}})();
