const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const js=fs.readFileSync(path.join(__dirname,'../static/app.js'),'utf8');
const html=fs.readFileSync(path.join(__dirname,'../static/index.html'),'utf8');
const i18n=fs.readFileSync(path.join(__dirname,'../static/i18n.js'),'utf8');
const nodes=new Map();
class Node{
  constructor(tag,cls='',text=''){this.tagName=tag.toUpperCase();this.className=cls;this.textContent=text;this.childNodes=[];this.events={};this.open=false;this.returnValue='';}
  append(...children){this.childNodes.push(...children);}
  replaceChildren(...children){this.childNodes=children;}
  addEventListener(name,fn,opts){(this.events[name]??=[]).push({fn,once:opts?.once});}
  emit(name){const entries=[...(this.events[name]||[])];for(const e of entries){if(e.once)this.events[name]=this.events[name].filter(x=>x!==e);e.fn();}}
  showModal(){this.open=true;}
  close(value){if(value!==undefined)this.returnValue=value;this.open=false;this.emit('close');}
  focus(){this.focused=true;}
}
const $=s=>{if(!nodes.has(s))nodes.set(s,new Node('div'));return nodes.get(s);};
const el=(tag,cls,text)=>new Node(tag,cls,text);
const matches=[{id:7,title:'Existing <game>',platform:'SNES',status:'owned',region:'PAL',edition:'First'}];
let calls=[],responses=[];
const duplicateError=matches=>Object.assign(new Error('warning'),{status:409,data:{code:'duplicate_game',matches}});
const ctx=vm.createContext({
  $,el,tr:x=>x,dot:p=>el('span','console-badge',p),consoleLabel:p=>p==='SNES'?'Super Nintendo':p,
  statusText:{owned:'Im Besitz'},statusIcon:{owned:'✓'},editGeneration:1,dialog:{open:true},
  api:async(path,method,data)=>{calls.push({path,method,data:JSON.parse(JSON.stringify(data))});const response=responses.shift();if(response instanceof Error)throw response;return response||{};}
});
vm.runInContext(js.slice(js.indexOf('function showDuplicateWarning('),js.indexOf("form.addEventListener('submit'")),ctx);
const flush=()=>new Promise(resolve=>setImmediate(resolve));
const game={title:'New game',platform:'SNES'};
(async()=>{
  ctx.game=game;
  responses=[duplicateError(matches)];
  let work=vm.runInContext('saveGameWithWarning(game,null,1)',ctx);
  await flush();
  const dlg=$('#duplicate-dialog');assert.ok(dlg.open);assert.ok($('#duplicate-cancel').focused);
  assert.equal($('#duplicate-matches').childNodes[0].childNodes[0].textContent,matches[0].title);
  assert.equal($('#duplicate-matches').childNodes[0].childNodes[1].childNodes[1].textContent,'Super Nintendo');
  assert.equal($('#duplicate-matches').childNodes[0].childNodes[2].childNodes[2].textContent,'First');
  $('#duplicate-cancel').emit('click');assert.equal(await work,false);assert.equal(calls.length,1);
  assert.equal(ctx.dialog.open,true);
  calls=[];responses=[duplicateError(matches),{id:8}];
  work=vm.runInContext('saveGameWithWarning(game,null,1)',ctx);
  await flush();$('#duplicate-confirm').emit('click');
  assert.equal(await work,true);assert.equal(calls.length,2);
  assert.deepEqual(calls[1].data.confirm_duplicate_ids,[7]);assert.equal(calls[1].method,'POST');
  assert.equal(game.confirm_duplicate_ids,undefined);
  calls=[];responses=[duplicateError(matches),duplicateError([...matches,{...matches[0],id:9}]),{}];
  work=vm.runInContext('saveGameWithWarning(game,{id:5},1)',ctx);
  await flush();$('#duplicate-confirm').emit('click');await flush();
  assert.ok(dlg.open);assert.equal($('#duplicate-matches').childNodes.length,2);
  $('#duplicate-confirm').emit('click');assert.equal(await work,true);
  assert.deepEqual(calls[2].data.confirm_duplicate_ids,[7,9]);assert.equal(calls[2].method,'PUT');assert.equal(calls[2].path,'/api/games/5');
  // Escape / close must cancel even after a prior confirmation.
  calls=[];responses=[duplicateError(matches)];
  work=vm.runInContext('saveGameWithWarning(game,null,1)',ctx);
  await flush();dlg.close();assert.equal(await work,false);assert.equal(calls.length,1);
  calls=[];responses=[{}];assert.equal(await vm.runInContext('saveGameWithWarning(game,null,1)',ctx),true);assert.equal(calls.length,1);
  calls=[];responses=[new Error('Server error')];await assert.rejects(vm.runInContext('saveGameWithWarning(game,null,1)',ctx),/Server error/);
  const markup=html.match(/<dialog id="duplicate-dialog"[\s\S]*?<\/dialog>/)[0];
  assert.ok(markup.includes('id="duplicate-cancel"')&&markup.includes('id="duplicate-confirm"'));
  for(const label of ['DUPLIKATWARNUNG','Spiel bereits vorhanden','Zurück','Trotzdem speichern'])assert.ok(i18n.includes(JSON.stringify(label)+':'));
  console.log('Passed: real warning-rendering and save-flow functions; cancel/escape keeps editor open, explicit confirm resubmits once, updated conflicts re-confirmed, ordinary saves and errors unchanged, English labels present.');
})().catch(err=>{console.error(err);process.exit(1);});
