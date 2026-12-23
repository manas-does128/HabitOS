const fs=require('node:fs'),path=require('node:path'),esbuild=require('esbuild');
const source='..';
const test=process.argv.includes('--test');
const out=test?'test-public':'public';
const copy=(a,b)=>fs.copyFileSync(a,path.join(out,b));
for(const child of ['art','css','static/icons'])fs.mkdirSync(path.join(out,child),{recursive:true});
for(const file of ['index.html','planner.css','sw.js'])copy('site/'+file,file);
for(const file of ['ridges.webp','stars.png','swifts.svg','moon.svg'])copy(source+'/static/art/'+file,'art/'+file);
for(const file of ['icon-192.png','icon-512.png'])copy(source+'/static/icons/'+file,'static/icons/'+file);
copy(source+'/static/vendor/chart-4.4.3.js','chart.js');
copy('site/brand.css','css/brand.css');
copy(source+'/static/js/install.js','install.js');
const manifest=JSON.parse(fs.readFileSync(source+'/static/manifest.json','utf8'));
fs.writeFileSync(out+'/manifest.json',JSON.stringify(manifest));
esbuild.buildSync({alias:{'base-sky':path.resolve(source,'static/js/sky.js')},entryPoints:['main.mjs'],outfile:out+'/app.js',define:{TEST_MODE:JSON.stringify(test)},bundle:true,minify:true,platform:'browser',target:['safari16','chrome105'],format:'iife',legalComments:'inline'});
if(test){
  const cfg=require('./firebase.json');
  cfg.hosting.public=out;
  const csp=cfg.hosting.headers[0].headers.find(x=>x.key==='Content-Security-Policy');
  csp.value=csp.value.replace("connect-src","connect-src http://127.0.0.1:9519 http://127.0.0.1:9520").replace("frame-src","frame-src http://127.0.0.1:9519");
  fs.writeFileSync('emulator.json',JSON.stringify(cfg));
}
