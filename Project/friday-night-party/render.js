const {chromium}=require('playwright');
const [,,html,out,mode,...rest]=process.argv;
(async()=>{
  const b=await chromium.launch();const p=await b.newPage({viewport:{width:720,height:1280}});
  p.on('pageerror',e=>console.log('ERR',e.message));
  await p.goto('file://'+html);await p.evaluate(()=>window.ready);
  const el=await p.$('#v');
  if(mode==='stills'){for(const t of rest){await p.evaluate(t=>render(+t),t);await el.screenshot({path:`${out}/s_${t}.png`})}}
  else{const [a,bb]=rest.map(Number);for(let f=a;f<bb;f++){await p.evaluate(t=>render(t),f/30);await el.screenshot({path:`${out}/${String(f).padStart(4,'0')}.png`});}}
  await b.close();
})();
