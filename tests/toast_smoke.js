const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const js=fs.readFileSync(path.join(__dirname,'../static/app.js'),'utf8'),css=fs.readFileSync(path.join(__dirname,'../static/style.css'),'utf8');
let active=null,observer,expiry;
const classes=new Set(),node={hidden:true,textContent:'',parentNode:null,classList:{toggle(name,yes){if(yes)classes.add(name);else classes.delete(name);}}};
const host=()=>({append(child){child.parentNode=this;}});
const body=host(),outer={tagName:'DIALOG',open:false,footer:host(),querySelector(){return this.footer;}},inner={tagName:'DIALOG',open:false,footer:host(),querySelector(){return this.footer;}};
const dialogs=[inner,outer]; // markup order intentionally different from actual modal order
const document={body,get activeElement(){return {closest(){return active;}};}};
const context=vm.createContext({document,$:()=>node,$$:()=>dialogs.filter(d=>d.open),tr:x=>x,toastTimer:null,clearTimeout(){},setTimeout(cb){expiry=cb;return 1;},MutationObserver:class{constructor(cb){observer=cb;}observe(){} }});
vm.runInContext(js.slice(js.indexOf('const toastDialogs='),js.indexOf('function platformNames(')),context);
function message(text,error=false){context.msg=text;context.err=error;vm.runInContext('toast(msg,err)',context);}
function toggle(d,open){d.open=open;active=open?d:dialogs.find(x=>x.open)||null;observer([{target:d}]);}
message('Saved');assert.equal(node.parentNode,body);assert.equal(node.hidden,false);
toggle(outer,true);assert.equal(node.parentNode,outer.footer);assert.ok(classes.has('toast-in-dialog'));
message('IGDB synced');assert.equal(node.textContent,'IGDB synced');assert.equal(node.parentNode,outer.footer);
toggle(inner,true);assert.equal(node.parentNode,inner.footer);message('Error',true);assert.ok(classes.has('error'));
active=null;message('Nested');assert.equal(node.parentNode,inner.footer);assert.ok(!classes.has('error'));
toggle(inner,false);assert.equal(node.parentNode,outer.footer);
toggle(outer,false);assert.equal(node.parentNode,body);assert.ok(!classes.has('toast-in-dialog'));
expiry();assert.equal(node.hidden,true);
assert.match(css,/\.toast\.toast-in-dialog\{position:static;order:-1;flex:0 0 100%/);
assert.match(css,/\.toast\[hidden\]\{display:none\}/);
console.log('Passed: toast moves into active/nested modal footer and back to page, success/error state, timeout, sticky footer placement styles.');
