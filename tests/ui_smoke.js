// Usage: node tests/ui_smoke.js   (needs `npm i jsdom` somewhere on NODE_PATH)
const {JSDOM,VirtualConsole}=require('jsdom'),fs=require('fs'),{spawn}=require('child_process');
const PORT=8791,BASE=`http://127.0.0.1:${PORT}`,sleep=ms=>new Promise(r=>setTimeout(r,ms));
const srv=spawn(process.env.PY||'python3',[__dirname+'/stub_server.py',PORT],{stdio:['ignore','pipe','inherit']});
const errs=[],T=(n,c)=>{console.log((c?'PASS':'FAIL')+'  '+n);if(!c)process.exitCode=1};
(async()=>{
 await new Promise(r=>srv.stdout.once('data',r));
 const html=fs.readFileSync(__dirname+'/../web/index.html','utf8').replace('<script src="config.js"></script>','<script>window.KK_API=""</script>');
 const vc=new VirtualConsole();vc.on('jsdomError',e=>errs.push(e.message));
 const dom=new JSDOM(html,{runScripts:'dangerously',url:BASE+'/',virtualConsole:vc,pretendToBeVisual:true,beforeParse(w){
  w.fetch=async(u,o={})=>{if(o.body instanceof w.Blob){o={...o,body:await new Promise(r=>{const fr=new w.FileReader();fr.onload=()=>r(Buffer.from(fr.result));fr.readAsArrayBuffer(o.body)})}}return fetch(new URL(u,BASE),o)};w.HTMLCanvasElement.prototype.getContext=()=>null;w.matchMedia=()=>({matches:false});
  w.HTMLMediaElement.prototype.play=function(){setTimeout(()=>this.onended&&this.onended(),5);return Promise.resolve()};
  w.HTMLMediaElement.prototype.pause=()=>{};w.scrollTo=()=>{};w.Audio=function(){return w.document.createElement('audio')};
  w.URL.createObjectURL=()=>'blob:x'}});
 const w=dom.window,d=w.document;await sleep(400);
 T('home: no demo button, no backend-down banner',!/Try the demo/.test(d.body.textContent)&&!d.querySelector('#bn .card'));
 // create a story through the real UI code path: fake the recording blob, click Make
 w.location.hash='#/new';await sleep(200);
 d.querySelector('#gc').value='Aarav';d.querySelector('#gp').value='Dadi';
 const fl=d.querySelector('#fl');Object.defineProperty(fl,'files',{value:[new w.File([new Uint8Array(3000)],'s.m4a',{type:'audio/mp4'})]});fl.onchange({target:fl});
 T('go button enabled after audio chosen',!d.querySelector('#go').disabled);
 d.querySelector('#go').click();await sleep(800);
 const id=(w.location.hash.match(/#\/s\/(.+)/)||[])[1];T('uploaded + started -> status page for real story id',!!id&&id!=='demo');
 for(let i=0;i<60&&!d.querySelector('.pv');i++)await sleep(250);
 T('status page reached READY and shows scene cards',d.querySelectorAll('.pv .card').length===6);
 d.querySelector('#ap').click();await sleep(400);T('approve works -> kid link shown',/#\/play\//.test(d.querySelector('#lk').textContent));
 w.location.hash='#/play/'+id;await sleep(600);T('player opens only after approval',!!d.querySelector('.poster'));
 d.querySelector('#bg').click();await sleep(800);
 for(let s=0;s<4;s++){d.querySelector('#sk')&&d.querySelector('#sk').click();await sleep(400);const c=d.querySelectorAll('.ch');if(!c.length)break;c[1].click();await sleep(900)}
 await sleep(600);T('ending + story map rendered',!!d.querySelector('.end .map'));
 await sleep(500);T('finish reported to server ("We told Dadi" or saved)',/told|Saved/.test(d.querySelector('#nt')?.textContent||''));
 w.location.hash='#/s/'+id;await sleep(1500);T('activity feed shows the play',/chose/.test(d.querySelector('#fd')?.textContent||''));
 console.log(errs.length?'JS ERRORS: '+errs.join(' | '):'no JS runtime errors');srv.kill();process.exit(process.exitCode||0)})();
