'use strict';
const $=s=>document.querySelector(s),form=$('#login-form'),submit=$('#login-submit'),err=$('#login-error');
let configured=false,language='de',theme='dark';
function applyLoginPreferences(){setUILanguage(language);document.documentElement.dataset.theme=theme;$('#login-language').textContent=language==='en'?'DE':'EN';}
$('#login-language').addEventListener('click',()=>{language=language==='en'?'de':'en';applyLoginPreferences();});
$('#login-theme').addEventListener('click',()=>{theme=theme==='dark'?'light':'dark';applyLoginPreferences();});
form.addEventListener('submit',async e=>{
  e.preventDefault();if(!configured||submit.disabled)return;submit.disabled=true;err.hidden=true;
  const data=Object.fromEntries(new FormData(form));
  try{
    const response=await fetch('/api/login',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
    const result=await response.json();
    if(!response.ok)throw Error(tr(result.error||'Anmeldung fehlgeschlagen.'));
    location.replace('/');
  }catch(error){err.textContent=error.message;err.hidden=false;form.elements.password.value='';form.elements.password.focus();}
  finally{submit.disabled=false;}
});
(async()=>{try{const response=await fetch('/api/session',{credentials:'same-origin',cache:'no-store'});if(!response.ok)throw Error();const status=await response.json();
if(status.user){location.replace('/');return;}configured=status.configured;language=status.language||'de';theme=status.theme||'dark';applyLoginPreferences();$('#login-setup').hidden=configured;submit.disabled=!configured;
}catch{err.textContent=tr('Verbindung zum Server fehlgeschlagen.');err.hidden=false;}})();
