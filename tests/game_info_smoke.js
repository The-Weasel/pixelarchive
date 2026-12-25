const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const js=fs.readFileSync(path.join(__dirname,'../static/app.js'),'utf8');
const html=fs.readFileSync(path.join(__dirname,'../static/index.html'),'utf8');
const translations=fs.readFileSync(path.join(__dirname,'../static/i18n.js'),'utf8');
const css=fs.readFileSync(path.join(__dirname,'../static/style.css'),'utf8');
const nodes=new Map();
class Node{
  constructor(tag,cls='',text=''){this.tagName=tag.toUpperCase();this.className=cls;this.textContent=text;this.childNodes=[];this.attributes={};this.events={};this.hidden=false;this.open=false;}
  append(...children){this.childNodes.push(...children);}
  replaceChildren(...children){this.childNodes=children;}
  setAttribute(name,value){this.attributes[name]=value;}
  addEventListener(name,fn){this.events[name]=fn;}
  click(){let stopped=false;this.events.click?.({stopPropagation(){stopped=true;}});return stopped;}
  showModal(){this.open=true;}
  close(){this.open=false;}
}
const $=s=>{if(!nodes.has(s))nodes.set(s,new Node('div'));return nodes.get(s);};
const el=(tag,cls,text)=>new Node(tag,cls,text);
let edits=[];
const ctx=vm.createContext({
  $,el,openGame:g=>edits.push(g),tr:x=>x,consoleLabel:p=>p==='SNES'?'Super Nintendo':p,
  dot:p=>el('span','console-badge',p),coverNode:(url,p,t)=>el('img','',url||p),
  statusIcon:{owned:'✓',wanted:'♡'},statusText:{owned:'Im Besitz',wanted:'Wunschliste'},
  playLabels:{unknown:'Nicht erfasst',completed:'Durchgespielt',unplayed:'Ungespielt'},
  eur:new Intl.NumberFormat('de-DE',{style:'currency',currency:'EUR'}),
  releaseFor:(meta,p)=>meta.platform_dates?.[p]||meta.release_date,
  platformFromIGDB:p=>p.label
});
vm.runInContext(js.slice(js.indexOf('function gameCard('),js.indexOf('function setView(')),ctx);
vm.runInContext(js.slice(js.indexOf('function showMetaItem('),js.indexOf('function renderIGDB(')),ctx);
const g={title:'Testspiel <b>',platform:'SNES',status:'owned',play_status:'completed',region:'PAL',condition:'Sehr gut',completeness:'Komplett (CIB)',edition:'Special',price:0,date:'2024-01-02',rating:5,notes:'<script>test</script>\nZeile 2',cover:'/api/games/1/cover',igdb:{id:5,url:'https://www.igdb.com/games/test',release_date:'1991-01-01',platform_dates:{SNES:'1992-02-02'},genres:['Action'],developers:['Studio'],publishers:['Publisher'],game_modes:['Single player'],franchises:['Series'],themes:['Fantasy'],platforms:[{label:'SNES'}],rating:87.4,rating_count:123,summary:'Database summary <img>'}};
ctx.g=g;
const tile=vm.runInContext('gameCard(g)',ctx);
assert.equal(tile.tagName,'ARTICLE');
assert.equal(tile.childNodes.length,2);
const [card,button]=tile.childNodes;
assert.equal(card.tagName,'BUTTON');assert.equal(button.tagName,'BUTTON');
assert.equal(button.className,'game-info-button');assert.match(button.attributes['aria-label'],/Testspiel.*bearbeiten/);assert.match(card.attributes['aria-label'],/Infos zu Testspiel/);
card.click();
assert.equal(edits.length,0);
assert.equal($('#game-info-dialog').open,true);
assert.equal($('#game-info-title').textContent,g.title);
assert.equal($('#game-info-cover').childNodes[0].textContent,g.cover);
assert.equal($('#game-info-platform').childNodes[1].textContent,'Super Nintendo');
assert.match($('#game-info-status').childNodes[0].textContent,/Im Besitz/);
assert.equal($('#game-info-notes').textContent,g.notes);
assert.equal($('#game-info-summary').textContent,g.igdb.summary);
assert.equal($('#game-info-source').href,g.igdb.url);
const fields=s=>Object.fromEntries($(s).childNodes.map(n=>n.childNodes.map(n=>n.textContent)));
const collection=fields('#game-info-collection'),catalog=fields('#game-info-metadata');
assert.equal(collection['Spielfortschritt'],'Durchgespielt');
assert.equal(collection['Kaufpreis'],ctx.eur.format(0));
assert.equal(collection['Persönliche Bewertung'],'★ 5 / 5');
assert.equal(catalog['Veröffentlichung auf dieser Konsole'],'1992-02-02');
assert.equal(catalog['Erstveröffentlichung'],'1991-01-01');
assert.equal(catalog['Verfügbare Plattformen'],'Super Nintendo');
assert.equal(catalog['IGDB-Bewertung'],'87 / 100 (123 Bewertungen)');
assert.equal(catalog['Entwickler'],'Studio');
$('#game-info-dialog').close();
assert.equal(button.click(),true);assert.deepEqual(edits,[g]);assert.equal($('#game-info-dialog').open,false);
ctx.other={title:'Manual entry',platform:'NES',status:'wanted',play_status:'unknown',price:null,cover:'',igdb:{}};
vm.runInContext('gameCard(other).childNodes[0].click()',ctx);
assert.equal($('#game-info-dialog').open,true);
assert.equal($('#game-info-title').textContent,'Manual entry');
assert.equal($('#game-info-igdb').hidden,true);
assert.equal($('#game-info-no-igdb').hidden,false);
assert.equal($('#game-info-notes-section').hidden,true);
assert.equal($('#game-info-notes').textContent,'');
assert.equal($('#game-info-summary').textContent,'');
assert.equal($('#game-info-summary-section').hidden,true);
assert.equal($('#game-info-metadata').childNodes.length,0);
assert.equal($('#game-info-source').href,'https://www.igdb.com/');
assert.equal(fields('#game-info-collection')['Kaufpreis'],undefined);
assert.equal(fields('#game-info-collection')['Spielfortschritt'],'Nicht erfasst');
assert.equal(edits.length,1);
const markup=html.match(/<dialog id="game-info-dialog"[\s\S]*?<\/dialog>/)[0];
assert.doesNotMatch(markup,/<(?:form|input|textarea|select)\b|\bcontenteditable\b/);
assert.equal((markup.match(/<button\b/g)||[]).length,2);
assert.equal((markup.match(/class="[^"]*close-dialog[^"]*"/g)||[]).length,2);
assert.match(css,/\.game-grid\.list \.game-card \.card-info\{padding-right:48px\}/);
assert.match(css,/\.game-grid:not\(\.list\) \.status-pill\{max-width:calc\(100% - 51px\)\}/);
for(const label of ['SPIELINFORMATIONEN','Spieldaten (IGDB)','Beschreibung','Verfügbare Plattformen','Für dieses Spiel sind noch keine IGDB-Informationen gespeichert.'])assert.ok(translations.includes(JSON.stringify(label)+':'));
console.log('Passed: independent card/edit and info actions, read-only dialog, cover, personal and IGDB data, zero price, stale-state reset, missing data, translations, grid and list rules.');
