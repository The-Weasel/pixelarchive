const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const ctx=vm.createContext({});
const staticdir=path.join(__dirname,'../static');
vm.runInContext(fs.readFileSync(path.join(staticdir,'hardware.js'),'utf8'),ctx);
const photo=(name,meta={})=>vm.runInContext('hardwarePhoto('+JSON.stringify(name)+','+JSON.stringify(meta)+')',ctx);
const known=vm.runInContext('HARDWARE_PHOTOS',ctx);
assert.equal(known.length,37);
const paths=new Set();
for(const entry of known){
  const p=photo(entry.names[0]);assert(p);assert.match(p.url,/^\/pixel\/[a-z0-9-]+\.png$/);paths.add(p.url);
  const bytes=fs.readFileSync(path.join(staticdir,p.url));assert.equal(bytes.subarray(0,8).toString('hex'),'89504e470d0a1a0a');
  assert.equal(bytes.readUInt32BE(16),56);assert.equal(bytes.readUInt32BE(20),36);
  for(const name of entry.names)assert.equal(photo(name).url,p.url);
}
assert.equal(paths.size,37);
assert.equal(photo('NES').url,'/pixel/nes.png');
assert.equal(photo('SNES').url,'/pixel/snes.png');
assert.equal(photo('Nintendo 64').url,'/pixel/n64.png');
assert.notEqual(photo('Switch').url,photo('Nintendo Switch 2').url);
assert.notEqual(photo('Nintendo Switch Lite',{id:130}).url,photo('Switch').url);
assert.equal(photo('My N64',{id:4}).url,photo('Nintendo 64').url);
assert.equal(photo('custom',{name:'Super Nintendo Entertainment System'}).url,photo('SNES').url);
assert.equal(photo('unknown system'),null);
// Test actual image-selection UI code (including fallback and absence of external logos).
const el=(tag,cls)=>({tag,cls,children:[],classList:{toggle(){}},addEventListener(n,fn){this[n]=fn},replaceChildren(...kids){this.children=kids},append(kid){this.children.push(kid)}});
ctx.el=el;ctx.consoles=[{name:'NES',logo:'https://external.test/logo.png',igdb:{id:18}},{name:'Switch',photo:'/api/consoles/1/photo'}];
const js=fs.readFileSync(path.join(staticdir,'app.js'),'utf8');
vm.runInContext(js.slice(js.indexOf('function consolePhoto('),js.indexOf('function coverNode(')),ctx);
const badge=vm.runInContext('dot("NES")',ctx),img=badge.children[0];assert.equal(img.src,'/pixel/nes.png');
img.error();assert.equal(img.src,'/pixel/unknown.png');
assert.equal(vm.runInContext('dot("Switch")',ctx).children[0].src,'/api/consoles/1/photo');
assert.equal(vm.runInContext('dot("unknown")',ctx).children[0].src,'/pixel/unknown.png');
console.log('Passed: 37 distinct bundled PNG sprites, aliases/IGDB IDs, console display, uploaded photo and offline fallback.');
