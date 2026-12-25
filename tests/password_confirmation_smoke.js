const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const js=fs.readFileSync(path.join(__dirname,'../static/app.js'),'utf8'),html=fs.readFileSync(path.join(__dirname,'../static/index.html'),'utf8');
const ctx=vm.createContext({tr:x=>x});
vm.runInContext(js.slice(js.indexOf('function checkPasswordConfirmation('),js.indexOf("const accountForm=")),ctx);
const makeInput=()=>({value:'',error:'',listener:null,setCustomValidity(v){this.error=v;},addEventListener(e,fn){assert.equal(e,'input');this.listener=fn;}});
const feedback={hidden:true,textContent:'',classList:{toggle(){}}};
const form={elements:{password:makeInput(),password_confirmation:makeInput()},querySelector(){return feedback;},reportValidity(){this.reported=true;},reset(){this.elements.password.value='';this.elements.password_confirmation.value='';}};
ctx.form=form;
const run=src=>vm.runInContext(src,ctx);
run('bindPasswordConfirmation(form)');
form.elements.password.value='a-secure-password';form.elements.password_confirmation.value='a-different-password';
form.elements.password_confirmation.listener();
assert.equal(run('checkPasswordConfirmation(form,true)'),false);
assert.equal(form.reported,true);assert.match(feedback.textContent,/nicht überein/);assert.notEqual(form.elements.password_confirmation.error,'');
form.elements.password_confirmation.value='a-secure-password';form.elements.password_confirmation.listener();
assert.equal(run('checkPasswordConfirmation(form)'),true);assert.equal(form.elements.password_confirmation.error,'');assert.equal(feedback.hidden,false);
form.elements.password.value='different-password';form.elements.password.listener();assert.match(feedback.textContent,/nicht überein/);
run('resetPasswordForm(form)');assert.equal(feedback.hidden,true);assert.equal(form.elements.password_confirmation.error,'');
for(const id of ['account-form','user-create-form','reset-user-form']){
  const fragment=html.slice(html.indexOf('id="'+id+'"')).split('</form>')[0];
  assert.match(fragment,/name="password_confirmation" required minlength="10"/);
}
for(const name of ['accountForm','createUserForm','resetUserForm'])assert.ok(js.includes('!checkPasswordConfirmation('+name+',true)'));
console.log('Passed: live password match/mismatch, reset clears validation, three mandatory confirmation inputs and guarded submissions.');
