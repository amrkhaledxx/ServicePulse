'use strict';
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';');
const money=(n,d=0)=>n==null?'—':Number(n).toLocaleString('en-US',{maximumFractionDigits:d});
let ar=localStorage.getItem('pulse-language')==='ar', tab=0, hours=24, pick='', paused=false;
let snapshot=null, deadline=0, loading=false, stale=false, lastUpdate;
const tr=(en,arabic)=>ar?arabic:en;
const color=s=>s.slug==='techstore'?'#405df1':'#00a08d';
const stamp=v=>new Date(/Z$|[+-]\d\d:\d\d$/.test(v)?v:v+'Z');
const clock=(v,date=false)=>stamp(v).toLocaleString('en-GB',{...(date?{day:'2-digit',month:'short'}:{}),hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false});
const icons=['M4 3h16v7H4z M4 14h16v7H4z M8 6.5h1 M8 17.5h1','M2 12h5l3-8 4 16 3-8h5','M4 18v-6m5 6V4m6 14V8m5 10v-5','M12 3L2 20h20L12 3z M12 9v4m0 3v.1'];
const palette=[['#395ce6','#edf1ff'],['#008264','#ddf7ef'],['#7652cb','#f0ebff'],['#c06a18','#fff1dc']];
const pulseLabels={UP:'يعمل',DOWN:'متوقف',TIMEOUT:'انتهت المهلة',UNHEALTHY:'خلل',UNKNOWN:'غير معروف',DISABLED:'متوقف مؤقتًا',CONFIG_ERROR:'خطأ إعداد',OPEN:'مفتوح',RESOLVED:'تم الإصلاح',RECOVERED:'عاد للعمل',SLOW:'بطيء'};
function pill(s){
 const cls=['UP','RECOVERED','RESOLVED'].includes(s)?'':['DISABLED','UNKNOWN'].includes(s)?'dim':s==='SLOW'?'slow':'bad';
 return '<span class="status '+cls+'"><i class="dot"></i>'+esc(ar?pulseLabels[s]||s:s)+'</span>';
}
function metric(i,label,value,note){
 const [tone,pale]=palette[i];
 return '<div class="card metric"><div class="row">'+label+'<span class="icon" style="--tone:'+tone+';--pale:'+pale+'"><svg viewBox="0 0 24 24"><path d="'+icons[i]+'"/></svg></span></div><div class="value"><bdi dir="ltr">'+value+'</bdi></div><div class="small">'+note+'</div></div>';
}
function serviceCard(s){
 const h=s.history, bars=Array(20-h.length).fill('<i></i>');
 for(const r of h.slice().reverse()){
   const label=clock(r.checked_at)+' · '+r.status;
   bars.push('<i class="'+(r.status==='UP'?'ok':'bad')+'" title="'+esc(label)+'"></i>');
 }
 const ms=s.status==='UP'?s.last_check?.response_time_ms:null;
 const detail=s.slug==='nexus'?tr('UI heartbeat','نبض الواجهة'):money(ms,2)+(ms==null?'':' ms');
 return '<div class="service"><div class="row"><b>'+esc(s.service)+'</b>'+pill(s.status)+'</div><div class="bars">'+bars.join('')+'</div><div class="row small"><span>'+tr('Last check','آخر فحص')+' · '+(s.last_check?clock(s.last_check.checked_at):'—')+'</span><bdi dir="ltr">'+detail+'</bdi></div></div>';
}
function table(alerts,rows,compact){
 const headings=alerts?[tr('Service','الخدمة'),tr('Event','الحدث'),tr('Details','التفاصيل'),tr('Time','الوقت')]:
 [tr('Service','الخدمة'),tr('Status','الحالة'),tr('Reason','السبب'),tr('Started','بداية العطل'),tr('Duration','المدة')];
 const label=alerts?tr('Alerts','التنبيهات'):tr('Incidents','الأعطال');
 const body=(compact?rows.slice(0,4):rows).map(r=>{
   const desc=ar?({DOWN:'الخدمة لا تستجيب بشكل طبيعي',RECOVERED:'عادت الخدمة للعمل',SLOW:'تجاوز زمن الاستجابة الحد المحدد'}[r.type]||r.message):r.message;
   const cells=alerts?[esc(r.service),pill(r.type),esc(desc),clock(r.created_at,true)]:
   [esc(r.service),pill(r.status),esc(ar?pulseLabels[r.reason]||r.reason:r.reason),clock(r.started_at,true),money(r.duration_seconds,2)+tr(' s',' ثانية')];
   return '<tr>'+cells.map(t=>'<td>'+t+'</td>').join('')+'</tr>';
 }).join('');
 const empty=alerts?tr('No alerts recorded yet. Preview notifications are not saved.','لا توجد تنبيهات مسجلة حتى الآن. إشعار التجربة لا يُحفظ هنا.'):tr('No incidents recorded.','لا توجد أعطال مسجلة.');
 return '<section class="card tablecard"><div class="row"><h2>'+(compact?tr('Recent '+label.toLowerCase(),'أحدث '+label):label)+'</h2>'+(compact?'<button class="text" data-page="'+(alerts?2:1)+'">'+tr('View all →','عرض الكل ←')+'</button>':'<span class="small">'+tr('Latest records','أحدث السجلات')+'</span>')+'</div>'+(body?'<div class="scroll"><table><thead><tr>'+headings.map(h=>'<th>'+h+'</th>').join('')+'</tr></thead><tbody>'+body+'</tbody></table></div>':'<div class="blank">'+empty+'</div>')+'</section>';
}
function chart(services){
 const box=$('chart'); if(!box)return;
 services=services.filter(s=>s.slug!=='nexus');
 const w=box.clientWidth,h=box.clientHeight,left=39,right=w-12,bottom=h-30;
 const times=services.flatMap(s=>s.history.map(r=>+stamp(r.checked_at)));
 const ms=services.flatMap(s=>s.history.map(r=>r.response_time_ms)).filter(v=>v!=null);
 if(!ms.length){box.innerHTML='<div class="blank">'+tr('Waiting for response times…','في انتظار قياس زمن الاستجابة…')+'</div>';return;}
 const min=Math.min(...times),max=Math.max(...times),limit=Math.max(4,Math.ceil(Math.max(...ms)/4)*4);
 const x=t=>min===max?(left+right)/2:left+(t-min)/(max-min)*(right-left);
 const y=v=>bottom-(bottom-13)*v/limit;
 let marks='',lines='',defs='';
 for(let j=0;j<=4;j++){
  const py=y(j*limit/4);
  marks+='<path stroke="#e7ebf2" stroke-dasharray="4 4" d="M'+left+' '+py+'H'+right+'"/><text text-anchor="end" x="'+(left-9)+'" y="'+(py+4)+'">'+j*limit/4+'</text>';
 }
 const count=w<465?2:4;
 for(let j=0;j<=count;j++){
   if(max===min&&j)break;
   const t=min+(max-min)*j/count;
   const fmt=max-min>86400000?{month:'short',day:'numeric'}:{hour:'2-digit',minute:'2-digit',second:'2-digit'};
   marks+='<text text-anchor="'+(max===min?'middle':!j?'start':j===count?'end':'middle')+'" x="'+x(t)+'" y="'+(h-6)+'">'+new Date(t).toLocaleTimeString('en-GB',fmt)+'</text>';
 }
 services.forEach((s,i)=>{
   const c=color(s);
   defs+='<linearGradient id="fade'+i+'" x1="0" y1="0" x2="0" y2="1"><stop stop-color="'+c+'" stop-opacity=".17"/><stop offset="1" stop-color="'+c+'" stop-opacity="0"/></linearGradient>';
   let run=[],prev=null;
   function finish(){
     if(!run.length)return;
     const path='M'+run.map(p=>p.x+','+p.y).join(' L');
     lines+='<path fill="url(#fade'+i+')" d="'+path+' V'+bottom+' H'+run[0].x+' Z"/><path stroke="'+c+'" stroke-width="2.5" stroke-linejoin="round" fill="none" d="'+path+'"/>';
     for(const p of run)lines+='<circle cx="'+p.x+'" cy="'+p.y+'" r="3.1" fill="'+c+'" stroke="white" stroke-width="1.2"/><circle cx="'+p.x+'" cy="'+p.y+'" r="8" fill="transparent" data-tip="'+esc(p.tip)+'"/>';
     run=[];
   }
   for(const r of s.history.slice().reverse()){
     const t=+stamp(r.checked_at);
     if(r.response_time_ms==null||t-prev>s.interval_seconds*2000)finish();
     if(r.response_time_ms!=null)run.push({x:x(t),y:y(r.response_time_ms),tip:s.service+' · '+clock(r.checked_at)+' · '+money(r.response_time_ms,2)+' ms'});
     prev=t;
   }
   finish();
 });
 box.innerHTML='<svg aria-label="'+tr('Response times in milliseconds','زمن الاستجابة بالمللي ثانية')+'" role="img" font-size="11" fill="#63708a"><defs>'+defs+'</defs>'+marks+lines+'</svg><div id="tip" hidden></div>';
 box.onpointermove=e=>{
   const text=e.target.dataset.tip,tip=$('tip'); if(!tip)return;
   tip.hidden=!text;if(!text)return;
   tip.textContent=text;
   const b=box.getBoundingClientRect();
   tip.style.left=Math.max(0,Math.min(w-tip.offsetWidth,e.clientX-b.left-60))+'px';
   tip.style.top=Math.max(0,e.clientY-b.top-43)+'px';
 };
 box.onpointerleave=()=>{if($('tip'))$('tip').hidden=true;};
}
function selected(){return snapshot?.services.filter(s=>!pick||pick===s.slug)||[];}
function render(){
 document.documentElement.dir=ar?'rtl':'ltr';document.documentElement.lang=ar?'ar':'en';
 const labels=[tr('Overview','نظرة عامة'),tr('Incidents','الأعطال'),tr('Alerts','التنبيهات')];
 $('language').textContent=ar?'EN':'عربي';
 $('nav').innerHTML=labels.map((t,i)=>'<button data-page="'+i+'" class="'+(i===tab?'active':'')+'">'+t+'</button>').join('');
 $('title').textContent=tab?labels[tab]:tr('Service overview','حالة الخدمات');
 showLink();
 $('live').title=paused?tr('Resume dashboard updates','استئناف تحديث اللوحة'):tr('Pause dashboard updates','إيقاف تحديث اللوحة مؤقتًا');
 $('refresh').title=tr('Refresh now','تحديث الآن');
 $('service').setAttribute('aria-label',tr('Select service','اختر خدمة'));
 $('range').hidden=tab!==0;
 $('range').innerHTML=[1,6,24,168].map(n=>'<button data-hours="'+n+'" class="'+(hours===n?'active':'')+'">'+(n===168?tr('7D','٧ أيام'):n+tr('H','س'))+'</button>').join('');
 $('warning').hidden=!stale;
 $('warning').textContent=tr('Could not refresh. Check the local API. Any data below is from the last successful update.','تعذّر التحديث. تأكد من تشغيل السيرفر. البيانات المعروضة من آخر تحديث ناجح.');
 const options='<option value="">'+tr('All services','كل الخدمات')+'</option>'+(snapshot?.services||[]).map(s=>'<option value="'+esc(s.slug)+'">'+esc(s.service)+'</option>').join('');
 if($('service').innerHTML!==options)$('service').innerHTML=options;
 $('service').value=pick;
 if(!snapshot){$('view').innerHTML='';return;}
 const data=selected();
 const incidents=data.flatMap(s=>s.incidents.map(i=>({...i,service:s.service}))).sort((a,b)=>stamp(b.started_at)-stamp(a.started_at));
 const alerts=snapshot.alerts.filter(a=>data.some(s=>s.service===a.service));
 if(tab){$('view').innerHTML=table(tab===2,tab===2?alerts:incidents,false);return;}
 if(!data.length){$('view').innerHTML='<div class="card blank">'+tr('No services registered.','لا توجد خدمات مسجلة.')+'</div>';return;}
 const sum=k=>data.reduce((v,s)=>v+(s.stats[k]||0),0);
 const observed=sum('monitored_seconds'),down=sum('observed_downtime_seconds');
 const rate=observed?money(100*Math.max(0,1-down/observed),2)+'%':'—';
 const coverage=money(100*observed/(3600*snapshot.hours*data.length),2)+'%';
 const up=data.filter(s=>s.status==='UP').length;
 const stats=metric(0,tr('Services online','الخدمات المتاحة'),up+' / '+data.length,up===data.length?tr('All services operational','كل الخدمات تعمل'):tr('Check service health','راجع حالة الخدمات'))+
 metric(1,tr('Observed uptime','نسبة التشغيل'),rate,tr('Coverage · ','التغطية · ')+coverage)+
 metric(2,tr('Total checks','إجمالي الفحوصات'),money(sum('total_checks')),money(sum('failed_checks'))+tr(' failed checks',' فحص غير ناجح'))+
 metric(3,tr('Incidents','الأعطال'),money(sum('incidents_count')),money(sum('open_incidents'))+tr(' currently open',' عطل مفتوح'));
 const keys=data.filter(s=>s.slug!=='nexus').map(s=>'<span class="key"><i class="dot" style="color:'+color(s)+'"></i>'+esc(s.service)+'</span>').join('');
 $('view').innerHTML='<section class="stats">'+stats+'</section><div class="panels"><section class="panel card"><div class="row"><div><h2>'+tr('Response time','زمن الاستجابة')+'</h2><p class="small">'+tr('Last 20 checks per service · ms','آخر 20 فحص لكل خدمة · مللي ثانية')+'</p></div><div class="legend">'+keys+'</div></div><div id="chart"></div></section><section class="panel card"><h2>'+tr('Service health','حالة كل خدمة')+'</h2><p class="small">'+tr('Last 20 checks · newest on the right','آخر 20 فحص · الأحدث على اليمين')+'</p>'+data.map(serviceCard).join('')+'</section></div>'+table(false,incidents,true)+table(true,alerts,true);
 if(data.length===1&&data[0].slug==='nexus'){
    const panel=$('chart').closest('.panel');
    panel.parentElement.style.gridTemplateColumns='minmax(0,1fr)';
    panel.remove();
 }else{
    if(data.length>2&&window.innerWidth>950)$('chart').style.height='305px';
    chart(data);
 }
}
let requestId=0;
async function get(path,signal){
 const res=await fetch('/monitor/'+path,{cache:'no-store',signal});
 if(!res.ok)throw Error('HTTP '+res.status);
 return res.json();
}
async function refresh(force=false){
 if(!force&&(paused||loading||document.hidden))return;
 const id=++requestId,period=hours;
 loading=true;$('refresh').classList.add('busy');
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),9000);
 try{
   const [services,events]=await Promise.all([get('services',controller.signal),get('alerts?limit=100',controller.signal)]);
   await Promise.all(services.map(async s=>{
      const p=encodeURIComponent(s.slug)+'/';
      [s.stats,s.history,s.incidents]=await Promise.all([get(p+'analytics?hours='+period,controller.signal),get(p+'history',controller.signal),get(p+'incidents',controller.signal)]);
   }));
   if(id!==requestId)return;
   snapshot={hours:period,services,alerts:events.alerts};lastUpdate=new Date().toISOString();stale=false;
   if(pick&&!services.some(s=>s.slug===pick))pick='';
 }catch(err){
   if(id===requestId){stale=true;if(snapshot)hours=snapshot.hours;}
 }finally{
   clearTimeout(timer);
   if(id===requestId){loading=false;$('refresh').classList.remove('busy');$('view').setAttribute('aria-busy','false');render();}
 }
}
document.addEventListener('click',e=>{
 const btn=e.target.closest('button'); if(!btn)return;
 if(btn.dataset.page!==undefined){tab=Number(btn.dataset.page);render();window.scrollTo(0,0);}
 if(btn.dataset.hours){hours=Number(btn.dataset.hours);refresh(true);}
});
$('language').onclick=()=>{ar=!ar;localStorage.setItem('pulse-language',ar?'ar':'en');render();};
$('service').onchange=e=>{pick=e.target.value;render();};
$('live').onclick=()=>{paused=!paused;render();if(!paused)refresh(true);};
$('refresh').onclick=()=>refresh(true);
window.addEventListener('resize',()=>chart(selected()));
document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh();});
// The socket announces a committed update. Read-only API calls still supply
// complete statistics, including other checks from the same polling cycle.
let socket=null, connected=false, stopping=false, lastFrame=0, backoff=1000;
let retryTimer, batchTimer, dirty=false;
function queueSnapshot(){
 if(paused||document.hidden)return;
 dirty=true;
 if(batchTimer)return;
 batchTimer=setTimeout(function consume(){
   batchTimer=null;
   if(paused||document.hidden||!dirty)return;
   if(loading){batchTimer=setTimeout(consume,150);return;}
   dirty=false;
   refresh();
 },150);
}
function showLink(){
 $('live').innerHTML='<i class="dot"></i>'+ (paused?tr('Paused','متوقف'):stale?tr('Offline','غير متصل'):connected?'WebSocket':tr('Polling','تحديث دوري'));
 $('live').classList.toggle('off',paused||stale||!connected);
 const link=paused?tr('Paused','متوقف'):connected?tr('Live after each check','مباشر بعد كل فحص'):tr('Refresh every 10s','تحديث كل 10 ثوانٍ');
 $('updated').textContent=(lastUpdate?tr('Last updated ','آخر تحديث ')+clock(lastUpdate)+'  ·  ':'')+link;
}
function retry(){
 if(stopping)return;
 clearTimeout(retryTimer);
 retryTimer=setTimeout(connect,backoff);
 backoff=Math.min(backoff*2,30000);
}
function connect(){
 if(stopping||socket)return;
 const scheme=location.protocol==='https:'?'wss:':'ws:';
 let ws;
 try{ws=new WebSocket(scheme+'//'+location.host+'/ws/live');}
 catch{retry();return;}
 socket=ws;
 const timer=setTimeout(()=>{if(socket===ws&&!connected)ws.close();},8000);
 ws.onmessage=event=>{
   if(socket!==ws)return;
   let msg;
   try{msg=JSON.parse(event.data);}catch{return;}
   if(msg.type==='ready'){
     clearTimeout(timer);connected=true;backoff=1000;
     lastFrame=Date.now();showLink();queueSnapshot();
   }else if(connected&&(msg.type==='check'||msg.type==='heartbeat')){
     lastFrame=Date.now();
     if(msg.type==='check')queueSnapshot();
   }
 };
 ws.onerror=()=>ws.close();
 ws.onclose=()=>{
   clearTimeout(timer);
   if(socket!==ws)return;
   socket=null;connected=false;showLink();retry();
 };
}
window.addEventListener('pagehide',()=>{
 stopping=true;clearTimeout(retryTimer);clearTimeout(batchTimer);batchTimer=null;
 const old=socket;socket=null;connected=false;if(old)old.close();
});
window.addEventListener('pageshow',e=>{
 if(e.persisted){stopping=false;connect();queueSnapshot();}
});
setInterval(()=>{
 if(stopping||document.hidden||paused)return;
 const now=Date.now();
 if(connected&&now-lastFrame>35000){
   const old=socket;socket=null;connected=false;if(old)old.close();showLink();retry();
 }
 // Idle services can be paused, or a scheduler can stop without closing the socket.
 if(!connected||stale||!lastUpdate||now-Date.parse(lastUpdate)>20000)refresh();
},10000);
render();refresh(true);connect();
