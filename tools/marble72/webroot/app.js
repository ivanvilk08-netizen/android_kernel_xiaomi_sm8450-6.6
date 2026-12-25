'use strict';
const el=id=>document.getElementById(id), names=['Battery','Balanced','Performance','Gaming'];
let busy=false, running=false,serial=0;
function run(arg){
 if(!/^rule (del|[0-3]) [A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+$/.test(arg)&&!['audit','sample','info','on','off','sun','manual','status','start','stop','clear','0','1','2','3'].includes(arg))throw Error('Недопустимое действие');
 return new Promise((resolve,reject)=>{
  const cb='marble71_'+Date.now()+'_'+serial++;
  const t=setTimeout(()=>{delete window[cb];reject(Error('Нет ответа. Откройте WebUI заново.'))},20000);
  window[cb]=(code,out,err)=>{
   clearTimeout(t);delete window[cb];
   if(Number(code)!==0)reject(Error(err||out||'Нет доступа к ядру'));
   else resolve(String(out).trim());
  };
  try{window.ksu.exec('/system/bin/sh /data/adb/modules/marble71_profiles/control '+arg,'{}',cb)}
  catch(e){clearTimeout(t);delete window[cb];reject(Error('Откройте WebUI в менеджере Nova KernelSU.'))}
 });
}
const buttons=names.map((name,i)=>{
 const b=document.createElement('button'),d=document.createElement('span'),label=document.createElement('strong'),sub=document.createElement('small');
 label.textContent=name;sub.textContent=['Экономия · 200 / 33,3 мс','Баланс · 150 / 50 мс','Быстрый отклик · 100 / 66,7 мс','Игры · 125 / 83,3 мс'][i];
 d.append(label,sub);b.append(d,document.createElement('i'));el('modes').append(b);b.onclick=()=>refresh(String(i));return b;
});
async function refresh(arg='status'){
 if(busy||measuring)return;
 busy=true;
 const all=[...document.querySelectorAll('button')];all.forEach(b=>b.disabled=true);
 try{
  if(/^[0-3]$/.test(arg)){await run(arg);arg='status'}
  const [line,...report]=(await run(arg)).split('\n');
  const match=line.match(/^([0-3]) ([0-3]) (none|[0-3]) ([01])$/);
  if(!match)throw Error('Нет данных от драйверов');
  const [,a,b,s,r]=match;running=r==='1';
  buttons.forEach((btn,i)=>btn.setAttribute('aria-pressed',String(a===b && +a===i)));
  el('note').textContent=(a===b?'Активен '+names[a]:'У драйверов разные значения')+'\nПосле перезагрузки — '+(s==='none'?'Balanced':names[s]);
  el('sample').textContent=running?'Завершить':'Начать';
  el('result').textContent=running?'Идёт замер':report.join('\n');
  await info();
  all.forEach(b=>b.disabled=false);
 }catch(e){el('note').textContent=e.message;buttons.forEach(b=>b.removeAttribute('aria-pressed'));el('clear').disabled=false;el('clear').textContent='Обновить'}
 finally{busy=false}
}
el('sample').onclick=()=>refresh(running?'stop':'start');
el('clear').onclick=()=>{const retry=el('clear').textContent==='Обновить';el('clear').textContent='Сбросить';refresh(retry?'status':'clear')};
document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()});
const valid=/^[a-zA-Z][a-zA-Z0-9_]*(?:\.[a-zA-Z0-9_]+)+$/;
let automatic=false,measuring=false;
async function info(){
 const [first,...rules]=(await run('info')).split('\n'),[mode,light]=first.split(' ');
 automatic=mode!=='manual';
 el('auto').textContent=automatic?'Выключить и вернуть Balanced':'Включить автопрофили';
 if(automatic)el('note').textContent=el('note').textContent.split('\n')[0]+'\n'+(mode==='pending'?'Запуск автоматики…':'Автопрофили включены');
 el('light').textContent=light==='1'?'Включена автояркость':light==='0'?'Ручная яркость':'Режим недоступен';
 el('list').replaceChildren();
 for(const row of rules){
  const [pkg,id]=row.split(' ');
  if(!valid.test(pkg)||!Number.isInteger(+id)||!names[id])continue;
  const btn=document.createElement('button');btn.textContent=pkg+' · '+names[id]+' ×';
  btn.onclick=()=>apply('rule del '+pkg);
  el('list').append(btn);
 }
}
async function apply(action){
 if(busy||measuring)return;
 busy=true;
 try{await run(action);el('msg').textContent='';}
 catch(e){el('msg').textContent=el('note').textContent=e.message;return}
 finally{busy=false}
 await refresh();
}
el('auto').onclick=()=>apply(automatic?'off':'on');
el('save').onclick=()=>{
 const pkg=el('pkg').value.trim();
 if(!valid.test(pkg)){el('msg').textContent='Укажите полное имя пакета';return}
 apply('rule '+el('rule').value+' '+pkg);
};
for(const a of ['sun','manual'])el(a).onclick=()=>apply(a);
const series=[[],[]];
async function sample(){
 if(document.hidden||busy||measuring)return;
 measuring=true;
 try{
  const [t,p,i,bl,max]=(await run('sample')).split(' ').map(Number);
  const tc=t/10,ma=Math.abs(i/1000);
  el('values').textContent=[Number.isFinite(tc)?tc.toFixed(1)+' °C':'—',Number.isFinite(p)?p+'%':'—',Number.isFinite(ma)?Math.round(ma)+' мА':'—'].join(' · ');
  if(max>0&&Number.isFinite(bl))el('values').textContent+=' · экран '+bl+'/'+max;
  if(automatic){
   const [x,y]=(await run('status')).split(' ');
   buttons.forEach((btn,j)=>btn.setAttribute('aria-pressed',String(x===y&&+x===j)));
   el('note').textContent=(x===y?'Активен '+names[x]:'У драйверов разные значения')+'\nАвтопрофили включены';
  }
  const ctx=el('chart').getContext('2d');ctx.clearRect(0,0,600,164);
  [tc,ma].forEach((v,k)=>{
   const a=series[k];if(!Number.isFinite(v))return;
   a.push(v);if(a.length>60)a.shift();
   const lo=k?0:Math.min(...a)-1,hi=Math.max(...a)+1;
   ctx.strokeStyle=k?'#ffb060':'#83e3b5';ctx.lineWidth=4;ctx.beginPath();
   a.forEach((y,j)=>{const x=6+588*j/Math.max(1,a.length-1),h=156-146*(y-lo)/(hi-lo);if(j)ctx.lineTo(x,h);else ctx.moveTo(x,h)});
   ctx.stroke();
  });
 }catch(e){el('values').textContent='Показатели недоступны'}finally{measuring=false}
}
setInterval(sample,10000);
refresh().then(sample);
el('audit').onclick=async()=>{
 if(busy||measuring)return;
 busy=true;
 try{el('metrics').textContent=await run('audit')}catch(e){el('metrics').textContent=e.message}finally{busy=false}
};
