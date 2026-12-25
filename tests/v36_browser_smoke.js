/* Optional real Chromium test: start app.py locally with disposable DATA_DIR, TEST_BASE and testadmin. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium',headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
 try{
  const page=await browser.newPage({viewport:{width:1480,height:940}});
  const errors=[];page.on('pageerror',e=>errors.push(String(e)));
  const base=process.env.TEST_BASE||'http://127.0.0.1:18360';
  const login=await page.request.post(base+'/api/login',{data:{username:'testadmin',password:'fixture-test-password'}});
  assert.equal(login.status(),200);
  await page.goto(base);await page.locator('#collection-nav .nav-item').first().waitFor();
  await page.locator('#manage').click();
  await page.waitForFunction(()=>document.querySelector('#storage-source').textContent==='pixelarchive_data');
  await page.locator('#new-status-name').fill('Reinigen/Testen');
  await page.locator('#new-status-icon').selectOption('clean');
  await page.locator('#add-status').click();
  const toast=page.locator('#toast');
  await toast.waitFor({state:'visible'});
  assert.equal(await toast.textContent(),'Status hinzugefügt.');
  assert.equal(await toast.evaluate(n=>n.closest('dialog')?.id),'data-dialog');
  assert.equal(await toast.evaluate(n=>getComputedStyle(n).position),'static');
  // The actual toast is hit-testable in front of the backdrop.
  assert.equal(await toast.evaluate(n=>{const r=n.getBoundingClientRect();return (document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)===n)}),true);
  const statuses=await(await page.request.get(base+'/api/statuses')).json();
  const custom=statuses.find(s=>s.label==='Reinigen/Testen');assert.equal(custom.icon,'clean');
  assert.equal(await page.locator('.stat').filter({hasText:'Reinigen/Testen'}).locator('.stat-icon').textContent(),'🧹');
  await page.locator('#data-dialog .close-dialog').last().click();
  await page.waitForFunction(()=>document.querySelector('#toast').parentNode===document.body);
  // Add a game and confirm that icon-only editing remains available.
  assert.equal((await page.request.post(base+'/api/games',{data:{title:'Test game',platform:'NES',status:custom.id}})).status(),201);
  await page.reload();await page.locator('#collection-nav .nav-item').first().waitFor();await page.locator('#manage').click();
  const row=page.locator('.status-management-row').last();
  assert.equal(await row.locator('input').isDisabled(),true);
  await row.locator('select').selectOption('tools');
  await row.getByRole('button',{name:'Speichern',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('#toast').textContent==='Status gespeichert.');
  assert.equal(await page.locator('.stat').filter({hasText:'Reinigen/Testen'}).locator('.stat-icon').textContent(),'🔧');
  // Nested modal and error toast (using actual central notification function).
  await page.evaluate(()=>{document.querySelector('#account-dialog').showModal();toast('Fehler im Dialog.',true);});
  await page.waitForFunction(()=>document.querySelector('#toast').closest('dialog')?.id==='account-dialog');
  assert.equal(await toast.evaluate(n=>n.classList.contains('error')),true);
  await page.evaluate(()=>document.querySelector('#account-dialog').close());
  await page.waitForFunction(()=>document.querySelector('#toast').closest('dialog')?.id==='data-dialog');
  // IGDB failure (no live credentials needed) must still be readable inside settings.
  await page.locator('#sync-consoles').click();
  await page.waitForFunction(()=>document.querySelector('#toast').textContent!=='Fehler im Dialog.');
  assert.equal(await toast.evaluate(n=>n.closest('dialog')?.id),'data-dialog');
  if(process.env.SCREENSHOT)await page.screenshot({path:process.env.SCREENSHOT});
  await page.setViewportSize({width:390,height:844});
  assert.equal(await page.locator('#data-dialog').evaluate(d=>d.scrollWidth>d.clientWidth+1),false);
  assert.deepEqual(errors,[]);
  console.log('Passed: real Chromium login, storage display, creation and occupied icon editing, overview symbols, nested modal toast reparenting, IGDB error in foreground, mobile dialog layout.');
 }finally{await browser.close();}
})().catch(err=>{console.error(err);process.exit(1)});
