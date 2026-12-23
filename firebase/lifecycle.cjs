const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');
const browserPath=process.env.BRAVE_PATH||'/Applications/Brave Browser.app/Contents/MacOS/Brave Browser';
(async()=>{
 const br=await chromium.launch({headless:true,executablePath:browserPath});
 const page=await br.newPage({viewport:{width:320,height:680}});
 page.setDefaultTimeout(5600);
 try{
  const base='http://127.0.0.1:9519';
  const email='signup@example.test',pw='local-demo-12345';
  await page.goto('http://127.0.0.1:9521/');
  await page.click('#switch');await page.fill('#username','Sample student');
  await page.fill('#email',email);await page.fill('#password',pw);
  await page.click('#go');await page.locator('#authMessage').getByText(/verification link/).waitFor();
  assert.equal(await page.locator('#planner').isVisible(),false);
  const res=await fetch(base+'/emulator/v1/projects/demo-habitos/oobCodes');
  const link=(await res.json()).oobCodes.find(x=>x.email===email);
  assert(link);
  const verified=await fetch(base+'/identitytoolkit.googleapis.com/v1/accounts:update?key=demo-habitos',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({oobCode:link.oobCode})});
  assert.equal(verified.status,200);
  await page.fill('#password',pw);await page.click('#go');await page.locator('#planner').waitFor();
  await page.locator('#view').getByText('Nothing scheduled today.').waitFor();
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  console.log('PASS signup, blocked unverified, email confirmed, empty private planner at 320px');
 }catch(e){console.log('signup state', (await page.locator('body').innerText()).slice(-240));throw e}
 finally{await br.close()}
})().catch(e=>{console.error(e.message.slice(0,160));process.exitCode=1});
