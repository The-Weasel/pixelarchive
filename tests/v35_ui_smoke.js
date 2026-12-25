const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const js=fs.readFileSync(path.join(__dirname,'../static/app.js'),'utf8'),html=fs.readFileSync(path.join(__dirname,'../static/index.html'),'utf8'),login=fs.readFileSync(path.join(__dirname,'../static/login.html'),'utf8');
class Node{
 constructor(tag,cls='',text=''){this.tagName=tag.toUpperCase();this.className=cls;this.textContent=text;this.childNodes=[];this.dataset={};this.events={};this.value='';this.hidden=false;this.disabled=false;this.classList={toggle(){}};}
 append(...nodes){this.childNodes.push(...nodes);}
 replaceChildren(...nodes){this.childNodes=nodes;this.value='';}
 add(node){this.append(node);}
 addEventListener(name,fn){this.events[name]=fn;}
 setAttribute(){}
}
const nodes={},$=selector=>nodes[selector]??(nodes[selector]=new Node('div')),el=(tag,cls,text)=>new Node(tag,cls,text);
function Option(text,value){const n=el('option','',text);n.value=value;return n;}
const custom='s_abcdef0123456789abcdef0123456789';
let statusCatalog=[{id:'owned',label:''},{id:'wanted',label:'Gesucht'},{id:'ordered',label:''},{id:'sold',label:''},{id:custom,label:'Reserviert',icon:'clean'}];
let actions=[];
const form={elements:{status:el('select')}},games=[{status:'owned',price:12.5},{status:custom,price:8}];
const ctx=vm.createContext({$,el,Option,form,view:'all',games,statusCatalog,statusLabels:{owned:'Im Besitz',wanted:'Wunschliste',ordered:'Bestellt',sold:'Verkauft'},statusIcon:{owned:'✓',wanted:'♡',ordered:'↗',sold:'−'},statusText:{},viewText:{},prefs:{currency:'USD',show_owned:false,show_spent:false},eur:new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'}),tr:x=>x,setView:key=>actions.push(key),closeMenu(){},isAdmin:()=>true});
vm.runInContext(js.slice(js.indexOf('const defaultStatusIcons='),js.indexOf('let eur=')),ctx);
vm.runInContext(js.slice(js.indexOf('function statusName('),js.indexOf('function render(){')),ctx);
vm.runInContext('applyStatusLabels();updateStatusOptions();renderDashboard({all:2,owned:1,wanted:0,ordered:0,sold:0,"'+custom+'":1})',ctx);
assert.equal(ctx.statusText.wanted,'Gesucht');
const nav=$('#collection-nav').childNodes;
assert.deepEqual(nav.map(n=>n.dataset.view),['all','owned','wanted','ordered','sold',custom]);
assert.equal(nav[2].childNodes[1].textContent,'Gesucht');
const stats=$('#overview-stats');
assert.deepEqual(stats.childNodes.map(n=>n.dataset.view),['wanted','ordered','sold',custom]); // owned and invested hidden
assert.equal(stats.childNodes[3].childNodes[0].childNodes[0].textContent,'Reserviert');
assert.equal(stats.childNodes[3].childNodes[0].childNodes[1].textContent,'🧹');
assert.equal(nav.at(-1).childNodes[0].textContent,'🧹');
stats.childNodes[3].events.click();assert.deepEqual(actions,[custom]);
assert.equal(form.elements.status.childNodes.find(n=>n.value===custom).textContent,'Reserviert');
assert.equal($('#status-filter').childNodes.find(n=>n.value==='wanted').textContent,'Gesucht');
ctx.prefs.show_owned=true;ctx.prefs.show_spent=true;
vm.runInContext('renderDashboard({all:2,owned:1,wanted:0,ordered:0,sold:0,"'+custom+'":1})',ctx);
assert.equal(stats.childNodes.length,6);
assert.equal(stats.childNodes.at(-1).childNodes[1].textContent,'$12.50');
assert.equal(stats.childNodes.at(-1).childNodes[0].childNodes[1].textContent,'$');
vm.runInContext(js.slice(js.indexOf('function fillStatusIconSelect('),js.indexOf('async function createStatus(')),ctx);
vm.runInContext('renderStatusManagement()',ctx);
const rows=$('#status-list').childNodes;
assert.equal(rows.length,5);assert.equal(rows[0].childNodes[0].childNodes[0].disabled,true);assert.equal(rows[1].childNodes[0].childNodes[0].disabled,false);
assert.equal(rows[0].childNodes[1].childNodes.length,1);
for(const index of [1,2,3]){
 assert.equal(rows[index].childNodes[0].childNodes[0].disabled,false);
 assert.equal(rows[index].childNodes[1].childNodes.length,2);
 assert.equal(rows[index].childNodes[1].childNodes[1].disabled,false);
}
const customRow=rows.at(-1);assert.equal(customRow.childNodes[0].childNodes[0].disabled,true);assert.ok(customRow.childNodes[1].childNodes.every(n=>n.disabled));
const icon=customRow.childNodes[0].childNodes[1].childNodes[1];assert.equal(icon.value,'clean');assert.equal(icon.disabled,false);icon.value='tools';icon.events.change();assert.equal(customRow.childNodes[1].childNodes[0].disabled,false);assert.equal(customRow.childNodes[1].childNodes[1].disabled,true);
assert.match(js,/setOptions\(\$\('#platform-filter'\),\[\.\.\.new Set\(consoles\.map\(c=>c.name\)\)\]\)/);
for(const label of ['Modul + Anleitung','Nur Anleitung','Disc + Anleitung','Custom Case (UGC)'])assert.ok(html.includes('<option>'+label+'</option>'));
assert.ok(html.includes('id="activity-dialog"')&&html.includes('id="users-dialog"')&&html.includes('id="pref-currency"'));
assert.ok((login.match(/src="\/pixel\//g)||[]).length>=12);
assert.ok(login.includes('id="login-form"'));
console.log('Passed: status dashboard rendering, user-defined labels, hide/show, custom status chooser, USD formatting, disabled occupied/locked status controls, console filtering, completeness, login sprite markup.');
