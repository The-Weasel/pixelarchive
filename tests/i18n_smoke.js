// Minimal DOM-independent unit check for static text, select values and language reversal.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const texts=[{nodeValue:'  Daten verwalten ',isConnected:true},{nodeValue:'Gut',isConnected:true},{nodeValue:'PAL',isConnected:true}];
let index=0;
const option={value:'Gut',setAttribute(k,v){this[k]=v;}};
const attr={isConnected:true,values:{placeholder:'Meine Sammlung suchen …'},hasAttribute(k){return k in this.values;},getAttribute(k){return this.values[k];},setAttribute(k,v){this.values[k]=v;}};
const root={lang:'de'};
const document={documentElement:root,createTreeWalker(){return {nextNode(){this.currentNode=texts[index++];return this.currentNode;}};},querySelectorAll(q){return q.startsWith('option')?[option]:[attr];}};
const context=vm.createContext({document,NodeFilter:{SHOW_TEXT:4}});vm.runInContext(fs.readFileSync(path.join(__dirname,'../static/i18n.js'),'utf8'),context);
vm.runInContext("setUILanguage('en')",context);
assert.equal(texts[0].nodeValue,'  Manage data ');assert.equal(texts[1].nodeValue,'Good');assert.equal(option.value,'Gut');assert.equal(attr.values.placeholder,'Search my collection …');assert.equal(root.lang,'en');assert.equal(vm.runInContext("tr('Durchgespielt')",context),'Completed');
vm.runInContext("setUILanguage('de')",context);assert.equal(texts[0].nodeValue,'  Daten verwalten ');assert.equal(texts[1].nodeValue,'Gut');assert.equal(root.lang,'de');
console.log('Passed: reversible German/English UI translation and stable option values.');
