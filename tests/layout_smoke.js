const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const js=fs.readFileSync(path.join(__dirname,'../static/app.js'),'utf8');
const ctx=vm.createContext({
  consoles:[{name:'Nintendo 64',display_name:'N64',igdb:{id:4}},{name:'SNES',display_name:'Super Nintendo',igdb:{id:19}},{name:'Switch',display_name:'Nintendo Switch',igdb:{id:130}}],
  platforms:[['NES'],['SNES'],['Nintendo 64'],['Switch']],games:[{platform:'Nintendo 64'}]
});
vm.runInContext(js.slice(js.indexOf('function platformNames('),js.indexOf('function color(')),ctx);
const check=(src,result)=>assert.equal(vm.runInContext(src,ctx),result,src);
check('consoleLabel("Nintendo 64")','N64');
check('canonicalPlatform("n64")','Nintendo 64');
check('platformInputValue("Nintendo 64")','N64');
check('canonicalPlatform("Super Nintendo")','SNES');
check('canonicalPlatform("Unknown Hardware")','Unknown Hardware');
check('platformFromIGDB({id:130,label:"Nintendo Switch"})','Switch');
check('metadataPlatform({platforms:[{id:4,label:"Nintendo 64"}]},canonicalPlatform("N64")).id',4);
vm.runInContext('consoles.push({name:"N64 alternative",display_name:"N64"})',ctx);
check('ambiguousPlatform("N64")',true);
check('platformInputValue("Nintendo 64")','Nintendo 64');
check('platformOptionLabel("Nintendo 64")','N64 (Nintendo 64)');
vm.runInContext('consoles[0].display_name="NES"',ctx);
check('canonicalPlatform("NES")','NES');
check('platformInputValue("Nintendo 64")','Nintendo 64');

const elements={},styles={},root={style:{setProperty:(name,value)=>styles[name]=value},classList:{add(){},remove(){}},dataset:{}};
function make(id){return elements[id]??(elements[id]={id,value:'',textContent:'',open:false,disabled:false,events:{},attrs:{},addEventListener(n,fn){this.events[n]=fn;},setAttribute(n,v){this.attrs[n]=v},getAttribute(n){return this.attrs[n]??null},focus(){},setPointerCapture(){},hasPointerCapture(){return false},releasePointerCapture(){},getBoundingClientRect(){return {width:Number.parseInt(styles['--sidebar-width']||'240')}},classList:{add(){},remove(){}}});}
let saved={language:'de',theme:'dark',region:'PAL',sidebar_width:240,card_size:190,currency:'EUR',show_owned:true,show_spent:true};
const writes=[];
Object.assign(ctx,{
  $:selector=>make(selector.slice(1)),document:{documentElement:root,querySelector:()=>make('theme-color')},
  window:{innerWidth:1280},prefs:{...saved},tr:x=>x,setUILanguage(){},statusLabels:{},statusText:{},viewText:{},render(){},showIGDBHint(){},toast(){},applyStatusLabels(){},renderStatusManagement(){},isAdmin:()=>true,
  api:async(path,method,payload)=>{assert.equal(path,'/api/settings');assert.equal(method,'PUT');writes.push(payload);saved={...saved,...payload};return {...saved};}
});
vm.runInContext(js.slice(js.indexOf('const DEFAULT_LAYOUT='),js.indexOf('async function syncConsoles(')),ctx);
check('layoutValues({sidebar_width:999,card_size:1}).sidebar_width',460);
check('layoutValues({sidebar_width:999,card_size:1}).card_size',130);
vm.runInContext('fillPreferences();applyLayout(prefs)',ctx);
assert.equal(styles['--sidebar-width'],'240px');assert.equal(styles['--game-card-size'],'190px');
make('pref-card-size').value='265';make('pref-card-size').events.input();
assert.equal(styles['--game-card-size'],'265px');
assert.equal(writes.length,0);
make('data-dialog').events.close();
assert.equal(styles['--game-card-size'],'190px');
(async()=>{
 await make('save-settings').events.click();
 assert.equal(saved.card_size,265);
 assert.equal(saved.region,'PAL');
 const res=make('sidebar-resizer');
 res.events.pointerdown({button:0,pointerId:1,clientX:240,preventDefault(){}});
 res.events.pointermove({pointerId:1,clientX:320});
 assert.equal(styles['--sidebar-width'],'320px');
 res.events.pointerup({pointerId:1});
 await vm.runInContext('settingsQueue',ctx);
 await Promise.resolve();
 assert.equal(saved.sidebar_width,320);
 assert.equal(saved.card_size,265);assert.equal(saved.region,'PAL');
 assert.deepEqual(Object.keys(writes.at(-1)),['sidebar_width']);
 res.events.keydown({key:'ArrowRight',preventDefault(){}});
 await vm.runInContext('settingsQueue',ctx);await Promise.resolve();
 assert.equal(saved.sidebar_width,330);
 make('reset-layout').events.click();
 assert.equal(styles['--sidebar-width'],'240px');assert.equal(styles['--game-card-size'],'190px');
 assert.equal(saved.sidebar_width,330);
 console.log('Passed: canonical alias resolution, ambiguity guards, layout previews/cancel, saved settings, drag and keyboard persistence, default sizes.');
})().catch(err=>{console.error(err);process.exit(1);});
