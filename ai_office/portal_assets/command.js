"use strict";
const $=id=>document.getElementById(id);
const token=location.hash.slice(1)||sessionStorage.getItem("office.session")||"";
if(location.hash){sessionStorage.setItem("office.session",token);history.replaceState(null,"",location.pathname);}
const titles={overview:"Command Center",knowledge:"Knowledge Graph",competency:"Competency",learning:"Evolution Lab",research:"Research Intelligence",models:"Model Routing",communication:"Employee Communication",social:"Media Intelligence",video:"Video Understanding",audio:"Audio & Speech",patterns:"Viral Pattern Engine",creative:"Creative Intelligence",performance:"Performance Intelligence"};
let view="overview",snapshot=null,serial=0,focus="",query="";
function el(tag,text,cls){const x=document.createElement(tag);if(text!==undefined)x.textContent=String(text);if(cls)x.className=cls;return x;}
async function api(path,body){const opts={headers:{Authorization:"Bearer "+token},cache:"no-store"};if(body!==undefined){opts.method="POST";opts.headers["Content-Type"]="application/json";opts.body=JSON.stringify(body);}const res=await fetch(path,opts);if(!res.ok)throw Error("Операция отклонена: HTTP "+res.status+" — обновите данные.");return res.json();}
let changing=false;
async function control(project,action,resource,args,button,message){
  if(changing||!resource?.revision||$("project").value!==project)return;
  if(!confirm(message))return;
  changing=true;button.disabled=true;$("project").disabled=true;$("refresh").disabled=true;
  try{await api("/api/command/"+encodeURIComponent(project)+"/control",{action,revision:resource.revision,args});await refresh();$("status").textContent+=" · Изменение сохранено";}
  catch(e){$("status").textContent=e.message;}
  finally{changing=false;button.disabled=false;$("project").disabled=false;$("refresh").disabled=false;}
}
function controlButton(box,label,fn){const b=el("button",label,"control-button");b.onclick=()=>fn(b);box.append(b);return b;}
function field(form,label,type,val,min,max){const l=el("label",label),i=el("input");i.type=type;i.value=val??"";if(min!==undefined)i.min=String(min);if(max!==undefined)i.max=String(max);l.append(i);form.append(l);return i;}
function usdMicros(raw){if(!/^(0|[1-9]\d{0,6})(\.\d{1,6})?$/.test(raw))throw Error("Введите сумму в USD, до 6 знаков после точки");const [whole,fraction=""]=raw.split(".");return Number(whole)*1000000+Number(fraction.padEnd(6,"0"));}
function budgetControls(box,s){
  const resource=s.controls?.budget;if(!resource)return;
  const form=el("div",undefined,"control-form"),v=resource.value;
  const limit=field(form,"Лимит проекта, USD","text",v?(v.limit_micros/1e6).toFixed(6):"");
  const reserve=field(form,"Резерв на один запрос, USD","text",v?(v.reserve_micros/1e6).toFixed(6):"");
  limit.inputMode=reserve.inputMode="decimal";box.append(form);
  box.append(el("p","Изменение лимита не отправляет запросы. Резерв — оценка, не жёсткий лимит провайдера.","muted"));
  controlButton(box,"Сохранить бюджет",b=>{try{const a={limit_micros:usdMicros(limit.value.trim()),reserve_micros:usdMicros(reserve.value.trim())};control(s.project.id,"budget",resource,a,b,"Изменить лимит проекта "+s.project.name+" на "+money(a.limit_micros)+" и резерв на "+money(a.reserve_micros)+"?");}catch(e){$("status").textContent=e.message;}});
}
function researchControls(box,s){
  const resource=s.controls?.research;if(!resource)return;const v=resource.value;
  const form=el("div",undefined,"control-form");
  const interval=field(form,"Интервал, секунды","number",v?.interval_seconds??900,60,86400);
  const quota=field(form,"Циклов в сутки","number",v?.daily_ticks??4,1,24);
  const query=field(form,"Публичный запрос GitHub (необязательно)","text",v?.public_query??"");query.maxLength=200;
  box.append(form);box.append(el("p","Не вводите конфиденциальные сведения. Сохранение политики отключает исследования до отдельного включения.","muted"));
  controlButton(box,"Сохранить политику",b=>control(s.project.id,"research_configure",resource,{interval_seconds:Number(interval.value),daily_ticks:Number(quota.value),public_query:query.value.trim()||null},b,"Сохранить политику и отключить исследования?"));
  if(v)controlButton(box,v.enabled?"Отключить исследования":"Включить исследования",b=>control(s.project.id,"research_enable",resource,{enabled:!v.enabled},b,v.enabled?"Запретить новые исследовательские циклы?":"Разрешить будущие циклы? Сейчас запросы не запускаются."));
}
function cycleControls(box,s,c){
  const resource=s.controls?.cycles?.[c.cycle],v=resource?.value;
  if(!v){box.append(el("p","Управление недоступно: проверьте целостность данных.","muted"));return;}
  controlButton(box,c.paused?"Возобновить":"Пауза",b=>control(s.project.id,"cycle_pause",resource,{cycle:c.cycle,paused:!c.paused},b,c.paused?"Разрешить новые этапы этого цикла?":"Приостановить новые этапы? Уже запущенный запрос не прерывается."));
  const d=v.decision;if(!d)return;
  const preview=el("div",undefined,"decision-preview");preview.append(el("h3",d.action==="convert"?"Предложенная методика":"Проверенное сравнение"));
  if(d.action==="convert")preview.append(fields(d.proposal),fields({"SHA-256":d.proposal_sha256}));
  else preview.append(fields({"Текущая методика":d.baseline,"Новая методика":d.candidate,"SHA-256 отчёта":d.report_sha256}),fields(d.outcome),fields(d.report));
  box.append(preview);
  controlButton(box,d.action==="convert"?"Принять как кандидата":"Внедрить новую методику",b=>control(s.project.id,"cycle_decide",resource,{cycle:c.cycle,decision:d.action},b,d.action==="convert"?"Создать неактивного кандидата для последующего испытания?":"Активировать проверенную версию навыка?"));
}
function value(v){return v===null||v===undefined?"—":typeof v==="boolean"?(v?"Да":"Нет"):String(v);}
function money(v){return v===null||v===undefined?"—":"$"+(v/1e6).toFixed(6);}
function percent(v){return v===null||v===undefined?"Нет данных":(v/100).toFixed(1)+"%";}
function panel(title){const box=el("section",undefined,"panel");box.append(el("h2",title));$("content").append(box);return box;}
function metric(box,label,v){const cell=el("div",undefined,"metric");cell.append(el("span",label),el("strong",v));box.append(cell);}
function fields(obj){const list=el("dl");for(const [k,v] of Object.entries(obj)){list.append(el("dt",k),el("dd",v!==null&&typeof v==="object"?JSON.stringify(v):value(v)));}return list;}
function table(box,headers,rows){if(!rows.length){box.append(el("p","Нет записей","empty"));return;}const wrap=el("div",undefined,"tablewrap"),t=el("table"),head=el("thead"),tr=el("tr");headers.forEach(x=>tr.append(el("th",x)));head.append(tr);t.append(head);const body=el("tbody");for(const row of rows){const r=el("tr");for(const x of row)r.append(el("td",value(x)));body.append(r);}t.append(body);wrap.append(t);box.append(wrap);}
function short(v){return v?String(v).slice(0,10):"—";}
function overview(s){const grid=el("div",undefined,"metrics");$("content").append(grid);
const t=s.tasks;metric(grid,"Всего задач",Object.values(t).reduce((a,b)=>a+b,0));metric(grid,"В работе",t.running||0);metric(grid,"На проверке",(t.review||0)+(t.awaiting_owner||0));metric(grid,"Завершено",t.completed||0);
const b=panel("Расходы проекта");if(s.budget){b.append(fields({"Лимит":money(s.budget.limit_micros),"Списано":money(s.budget.spent),"Зарезервировано":money(s.budget.held),"Доступно":money(s.budget.available),"Невыясненных списаний":s.budget.unresolved}));b.append(el("p","Только операции, зарегистрированные в бюджетном реестре ORDO. Не баланс провайдера.","muted"));}else b.append(el("p","Бюджет не настроен","empty"));budgetControls(b,s);
const d=panel("Следующее действие диспетчера"),p=s.dispatch.plan;d.append(fields({"Статус":p.state,"Действие":p.action,"Причина":p.reason,"ID":p.identity,"Требуется разрешение":p.permission}));
table(d,["Блокировка","ID","Причина"],p.blockers.map(x=>[x.kind,short(x.id),x.reason]));
table(panel("Ожидают решения"),["Тип","ID","Статус"],p.reviews.map(x=>[x.kind,short(x.id),x.state]));
table(panel("Последние задания"),["Задача","Исполнитель","Статус"],s.queue.map(x=>[x.goal,x.actor,x.status]));
table(panel("История диспетчера"),["Время UTC","Действие","Статус","Целостность плана"],s.dispatch.history.map(x=>[x.created_at,x.action,x.state,x.plan_intact]));}
function competency(s){table(panel("Оценки активных навыков"),["Навык","Протокол","Результат","Цель","Случаи","Критические","Статус"],s.competency.map(x=>[x.name,x.protocol,percent(x.pass_rate_bp),percent(x.target_bp),x.cases,x.critical,x.state]));$("content").append(el("p","Это измерения конкретной методики в конкретном протоколе, не общий интеллект сотрудника.","muted"));}
function learning(s){const box=panel("Циклы саморазвития");if(!s.learning.length)box.append(el("p","Нет зарегистрированных циклов","empty"));for(const c of s.learning){const r=el("article",undefined,"record");r.append(el("h3",c.state),fields({"Цикл":c.cycle,"Навык":c.skill,"Пауза":c.paused,"Следующий шаг":c.next_action,"Гипотеза":c.hypothesis,"Эксперимент":c.trial,"Задача отчёта":c.report_task}));if(c.outcome)r.append(fields(c.outcome));cycleControls(r,s,c);box.append(r);}}
function research(s){const box=panel("Политика исследований");box.append(s.research.policy?fields(s.research.policy):el("p","Политика не настроена","empty"));researchControls(box,s);table(panel("Исследовательская очередь"),["Тип","Статус","Источник"],s.research.inbox.map(x=>[x.kind,x.state,x.source_key]));}
function models(s){table(panel("Маршруты моделей"),["Специалист","Вид работы","Модель","Включена","Принято","Средняя стоимость","Наблюдения"],s.routes.map(x=>[x.specialist,x.workload,x.provider+" / "+x.model,!!x.enabled,percent(x.pass_rate_bp),money(x.mean_cost_micros),x.samples]));$("content").append(el("p","Наблюдательная статистика принятых артефактов, не сравнительный бенчмарк.","muted"));}
const ns="http://www.w3.org/2000/svg";
function svg(tag,attrs,parent){const x=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))x.setAttribute(k,String(v));parent.append(x);return x;}
function graph(s){const box=panel("Связи с подтверждённым происхождением"),g=s.knowledge;if(g.error){box.append(el("p","Граф недоступен: "+g.error,"empty"));return;}
const tools=el("div",undefined,"graph-tools"),input=el("input");input.type="search";input.placeholder="Найти узел";input.setAttribute("aria-label","Поиск узла графа");input.value=query;
const count=el("span",undefined,"muted"),reset=el("button","Сбросить");tools.append(input,reset,count);box.append(tools);
const grid=el("div",undefined,"graph-grid"),canvas=el("div",undefined,"graph-scroll"),inspect=el("div",undefined,"inspector");grid.append(canvas,inspect);box.append(grid);
const map=new Map(g.nodes.map(n=>[n.id,n]));
function paint(){canvas.replaceChildren();inspect.replaceChildren();const q=query.toLocaleLowerCase().trim();
const matched=g.nodes.filter(n=>!q||(n.title+" "+n.kind+" "+n.id).toLocaleLowerCase().includes(q));
const shown=matched.slice(0,100);if(focus&&map.has(focus)&&!shown.some(n=>n.id===focus)){if(shown.length===100)shown.pop();shown.push(map.get(focus));}
count.textContent=shown.length+" / "+g.node_count+" узлов · "+g.edge_count+" связей всего";
if(!shown.length){canvas.append(el("p","Нет совпадений","empty"));return;}
if(!shown.some(n=>n.id===focus))focus=shown[0].id;
const groups=new Map();for(const n of shown){if(!groups.has(n.kind))groups.set(n.kind,[]);groups.get(n.kind).push(n);}
const coords=new Map();let col=0,maxRows=0;for(const nodes of groups.values()){nodes.forEach((n,i)=>coords.set(n.id,{x:16+col*166,y:16+i*62}));maxRows=Math.max(maxRows,nodes.length);col++;}
const w=Math.max(320,col*166+16),h=Math.max(340,maxRows*62+16),root=svg("svg",{width:w,height:h,role:"group","aria-label":"Граф знаний, до 100 узлов"},canvas);
for(const edge of g.edges){const a=coords.get(edge.source),b=coords.get(edge.target);if(a&&b){const path=svg("path",{d:"M "+(a.x+72)+" "+(a.y+23)+" L "+(b.x+72)+" "+(b.y+23),class:"edge"},root);svg("title",{},path).textContent=edge.relation;}}
for(const n of shown){const p=coords.get(n.id),group=svg("g",{transform:"translate("+p.x+" "+p.y+")",class:"node"+(n.id===focus?" selected":""),role:"button",tabindex:0,"aria-label":n.kind+": "+n.title},root);svg("rect",{width:144,height:46,rx:5},group);svg("text",{x:9,y:15,class:"kind"},group).textContent=n.kind.toUpperCase();svg("text",{x:9,y:33},group).textContent=n.title.length>20?n.title.slice(0,19)+"…":n.title;svg("title",{},group).textContent=n.title;const choose=()=>{focus=n.id;paint();inspect.focus();};group.onclick=choose;group.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();choose();}};}
const n=map.get(focus);inspect.tabIndex=-1;inspect.append(el("h3",n.title),el("p",n.kind,"muted"),fields(n.data||{}),el("h3","Связи"));
const links=g.edges.filter(e=>e.source===focus||e.target===focus);for(const e of links.slice(0,100)){const other=map.get(e.source===focus?e.target:e.source);if(!other)continue;const btn=el("button",e.relation+" → "+other.title);btn.onclick=()=>{focus=other.id;paint();inspect.focus();};inspect.append(btn,el("p",e.provenance.table+" / "+e.provenance.record,"mono"));}if(links.length>100)inspect.append(el("p","Показаны первые 100 связей","muted"));}
input.oninput=()=>{query=input.value;focus="";paint();};reset.onclick=()=>{query="";focus="";input.value="";paint();};paint();}
function communication(s){
const data=s.communication,box=panel("Консультация сотрудника");
box.append(el("p","Сообщение сохраняется в очереди. Ответ запускается отдельно через бюджетный CLI. Это консультация, не поручение и не аудиторский вердикт.","muted"));
if(!data.tasks.length){box.append(el("p","Сначала создайте задачу проекта.","empty"));}else{
const task=el("select"),employee=el("select"),message=el("textarea");
task.setAttribute("aria-label","Задача");employee.setAttribute("aria-label","Сотрудник");message.setAttribute("aria-label","Сообщение сотруднику");message.rows=4;message.maxLength=2000;message.placeholder="Обсудите решение по выбранной задаче…";
for(const t of data.tasks)task.add(new Option(t.goal,t.id));
function roles(){employee.replaceChildren();const t=data.tasks.find(t=>t.id===task.value);for(const [name,scope] of Object.entries(data.roles))if(!scope||scope===t.assignee)employee.add(new Option(name,name));}
task.onchange=roles;roles();box.append(el("label","Задача"),task,el("label","Сотрудник"),employee,el("label","Сообщение"),message);
controlButton(box,"Отправить в очередь",async b=>{
if(changing||!message.value.trim()||$("project").value!==s.project.id)return;
changing=true;b.disabled=true;$("project").disabled=true;$("refresh").disabled=true;
try{await api("/api/command/"+s.project.id+"/message",{task:task.value,employee:employee.value,message:message.value});await refresh();}
catch(e){$("status").textContent=e.message;}
finally{changing=false;b.disabled=false;$("project").disabled=false;$("refresh").disabled=false;}
});}
const history=panel("Последние 20 сообщений проекта");if(!data.turns.length)history.append(el("p","Пока нет консультаций","empty"));
for(const t of data.turns){const row=el("article",undefined,"record");row.append(el("h3",t.employee+" · "+t.state),fields({"ID":t.id,"Задача":t.task_id,"Модель":t.model,"Время UTC":t.created_at}),el("p",t.message,"chat-text"));if(t.answer)row.append(el("p",t.answer,"chat-answer chat-text"));if(t.error)row.append(el("p",t.error,"muted"));history.append(row);}
}
function social(s){
const data=s.social,summary=panel("Social Intelligence / Authorized imports");
summary.append(el("p","Импортированные метрики. Не прямой мониторинг платформ. Рейтинг только внутри источника и ниши, не прогноз вирусности.","muted"));
summary.append(fields({"Источников":data.sources.length,"Снимок":new Date(data.as_of*1000).toLocaleString()}));
if(!data.sources.length)summary.append(el("p","Источники не зарегистрированы. Импорт доступен через CLI social_intelligence.","empty"));
const labels={measured:"Измерено",stale:"Устарело",views_unknown:"Просмотры неизвестны",counter_decreased:"Снижение счётчика",interval_out_of_range:"Интервал вне диапазона",insufficient_observations:"Недостаточно замеров",invalid_evidence:"Нарушена целостность"};
for(const source of data.sources){
const box=panel(source.platform.toUpperCase()+" / "+source.name);
box.append(fields({"Ниша":source.niche,"Статус":source.state,"Основание доступа":source.rights,"Определение просмотров":source.view_definition,"Срок хранения":new Date(source.expires*1000).toLocaleString(),"Публикаций":source.items,"С измеренным ростом":source.measured}));
if(source.state!=="active"){box.append(el("p","Данные недоступны: источник отключён или срок хранения истёк.","empty"));continue;}
box.append(el("h3","Динамика просмотров · первые 20"));
table(box,["Публикация","Просмотры","Прирост","Просмотров / час","Интервал, ч"],source.ranking.map(r=>[r.item_key,r.metrics.views,r.delta_views,r.growth_per_hour,(r.interval_seconds/3600).toFixed(2)]));
box.append(el("h3","Без рейтинга · первые 20"));
table(box,["Публикация","Просмотры","Причина"],source.unranked.map(r=>[r.item_key,r.metrics?.views,labels[r.state]||r.state]));
const details=el("details");details.append(el("summary","Происхождение измерений"));
for(const r of source.ranking){details.append(el("h3",r.item_key),fields({"Последний замер UTC":new Date(r.observed*1000).toISOString(),"SHA-256 наблюдений":r.evidence}));}box.append(details);
}}
function video(s){
const summary=panel("Video Understanding / Local measurements");
summary.append(el("p","Сигнальный анализ разрешённых локальных роликов. Переходы — кандидаты, не подтверждённые сцены. Смысловые предположения по кадрам доступны после отдельного запуска. Речь и музыкальные биты не распознаны.","muted"));
if(!s.video.measurements.length)summary.append(el("p","Нет измерений. Добавьте публикацию в реестр и запустите video_understanding через CLI.","empty"));
for(const item of s.video.measurements){
const box=panel(item.source_name+" / "+item.item_key),r=item.report;
if(!r){box.append(el("p","Нарушена целостность отчёта","empty"));continue;}
const m=r.metadata;box.append(fields({"Длительность, с":m.duration_ms/1000,"Размер":m.width+" × "+m.height,"Кодек":m.codec,"Аудио":m.audio_present,"Кандидаты переходов":r.transition_candidates_ms.length,"Переходов / мин":r.transitions_per_minute,"Переходы в первые 3 секунды":r.opening.transition_candidates}));
const wrap=el("div",undefined,"graph-scroll"),root=svg("svg",{viewBox:"0 0 640 184",width:"100%",height:184,role:"img","aria-label":"Временная карта: яркость, визуальные переходы и громкость"},wrap);
const x=ms=>24+592*Math.min(1,ms/m.duration_ms);
for(const [label,y] of [["LUMA",18],["TRANSITIONS",76],["AUDIO RMS",118]])svg("text",{x:24,y,fill:"#a1a5ab","font-size":10},root).textContent=label;
for(const [y,cls] of [[58,"luma"],[98,"cuts"],[160,"audio"]])svg("line",{x1:24,y1:y,x2:616,y2:y,stroke:"#34373b"},root);
if(r.visual_samples.length)svg("polyline",{points:r.visual_samples.map(p=>x(p.ms)+","+(58-32*p.mean_luma)).join(" "),fill:"none",stroke:"#c9cdd2","stroke-width":1.5},root);
for(const ms of r.transition_candidates_ms)svg("line",{x1:x(ms),y1:80,x2:x(ms),y2:98,stroke:"#d8b36a","stroke-width":2},root);
if(r.audio_windows.length)svg("polyline",{points:r.audio_windows.map(p=>x(p.ms)+","+(160-32*Math.max(0,Math.min(1,((p.rms_dbfs??-60)+60)/60)))).join(" "),fill:"none",stroke:"#7fd6a3","stroke-width":1.5},root);
svg("text",{x:24,y:178,fill:"#a1a5ab","font-size":10},root).textContent="0s";svg("text",{x:616,y:178,fill:"#a1a5ab","font-size":10,"text-anchor":"end"},root).textContent=(m.duration_ms/1000)+"s";
box.append(wrap);
const details=el("details");details.append(el("summary","Доказательства и временные отметки"),fields({"SHA-256 видео":item.media_sha256,"SHA-256 отчёта":item.report_sha256,"Кандидаты переходов, мс":r.transition_candidates_ms,"Метод":r.protocol}));box.append(details);
const semantic=s.semantic_video.runs.find(x=>x.source_id===item.source_id&&x.item_key===item.item_key);
if(semantic){box.append(el("h3","Semantic Video / "+semantic.state),el("p","Непроверенная интерпретация отдельных кадров, не распознавание всего видео.","muted"));
if(semantic.report){const q=semantic.report;table(box,["Запрошенная отметка","Описание","Видимый текст"],q.observations.map(o=>[(semantic.requested_sample_ms[o.frame]/1000).toFixed(2)+"s",o.description,o.visible_text]));box.append(fields({"Гипотеза о начале":q.opening_hypothesis.explanation,"Кадры начала":q.opening_hypothesis.frames,"Гипотеза о структуре":q.structure_hypothesis.explanation,"Кадры структуры":q.structure_hypothesis.frames,"Ограничения":q.limitations,"Модель":semantic.usage?.model,"SHA-256 отчёта":semantic.report_sha256}));}}
}}
function audio(s){
const summary=panel("Audio & Speech Intelligence");
summary.append(el("p","Измерения энергии звука. Тихие участки не равны отсутствию речи; резкие изменения энергии не являются музыкальными битами. Расшифровки импортируются отдельно и не проверены на точность.","muted"));
const data=s.audio_intelligence;
if(!data.audio.length&&!data.transcripts.length)summary.append(el("p","Нет аудиоотчётов и расшифровок. Импорт и анализ через CLI audio_intelligence.","empty"));
for(const item of data.audio){
const box=panel("Audio / "+item.item_key),r=item.report;
if(!r){box.append(el("p","Нарушена целостность отчёта","empty"));continue;}
box.append(fields({"Длительность аудио, с":r.audio_duration_ms/1000,"Окно, мс":r.window_ms,"Тихих интервалов":r.quiet_intervals_ms.length,"Кандидаты всплесков":r.energy_rise_candidates_ms.length,"SHA-256 отчёта":item.report_sha256}));
const wrap=el("div",undefined,"graph-scroll"),root=svg("svg",{viewBox:"0 0 640 130",width:"100%",height:130,role:"img","aria-label":"Громкость, тихие интервалы и всплески энергии"},wrap);
const x=t=>24+592*t/Math.max(1,r.audio_duration_ms);
for(const [a,b] of r.quiet_intervals_ms)svg("rect",{x:x(a),y:20,width:x(b)-x(a),height:74,fill:"#202328"},root);
svg("line",{x1:24,x2:616,y1:94,y2:94,stroke:"#34373b"},root);
for(const t of r.energy_rise_candidates_ms)svg("line",{x1:x(t),x2:x(t),y1:20,y2:94,stroke:"#d8b36a","stroke-width":1},root);
if(r.windows.length)svg("polyline",{points:r.windows.map(w=>x(w.start_ms)+","+(94-70*Math.max(0,Math.min(1,((w.rms_dbfs??-60)+60)/60)))).join(" "),fill:"none",stroke:"#c9cdd2","stroke-width":1.4},root);
svg("text",{x:24,y:112,fill:"#a1a5ab","font-size":10},root).textContent="0s";svg("text",{x:616,y:112,fill:"#a1a5ab","font-size":10,"text-anchor":"end"},root).textContent=r.audio_duration_ms/1000+"s";box.append(wrap);
table(box,["Начало тихого интервала, с","Конец, с"],r.quiet_intervals_ms.slice(0,60).map(([a,b])=>[a/1000,b/1000]));
}
for(const item of data.transcripts){
const box=panel("Transcript / "+item.item_key),r=item.report;
if(!r){box.append(el("p","Нарушена целостность отчёта","empty"));continue;}
const t=r.transcript;box.append(fields({"Язык":t.language,"Происхождение":t.origin,"Проверка":r.verification,"SHA-256 отчёта":item.report_sha256}));
table(box,["Начало, с","Конец, с","Речь (импорт)"],t.segments.map(v=>[v.start_ms/1000,v.end_ms/1000,v.text]));
}}
function patterns(s){
const d=s.viral_patterns,summary=panel("Observational research / Viral Pattern Engine");
summary.append(el("p","Сравнение медиан скорости роста просмотров. Не доказательство причин успеха и не прогноз вирусности. Отдельные источники, возрастные группы и интервалы измерений.","muted"),fields({"Минимум в каждой группе":d.minimum_per_group,"Минимум известных значений":d.minimum_known_per_cohort,"Протокол":d.protocol}));
if(!d.sources.length)summary.append(el("p","Нет активных источников.","empty"));
for(const source of d.sources){
const box=panel(source.platform.toUpperCase()+" / "+source.name);
box.append(fields({"Ниша":source.niche,"Определение просмотров":source.view_definition,"Публикаций":source.items,"Замеры роста":source.growth_measured,"В выборке":source.included,"Исключения":source.exclusions}));
for(const g of source.cohorts){
const row=el("article",undefined,"record");row.append(el("h3","Возраст: "+g.age_band_seconds+" с / интервал: "+g.interval_band_seconds+" с"),fields({"Роликов":g.count,"SHA-256 выборки":g.evidence_sha256}));
table(row,["Признак","С признаком / без","Неизвестно","Медиана с / без (просм./ч)","Разница"],g.comparisons.map(c=>[c.label,c.yes_count+" / "+c.no_count,c.unknown_count,c.state==="descriptive_comparison"?c.yes_median+" / "+c.no_median:"Недостаточно данных",c.difference]));
for(const c of g.comparisons)if(c.hypothesis)row.append(el("p","Гипотеза к проверке: "+c.hypothesis.test+" Наблюдаемое направление: "+c.hypothesis.direction,"muted"));
const detail=el("details");detail.append(el("summary","Состав выборки и источники доказательств"));
table(detail,["Ролик","Рост / ч","Признаки","SHA-256 наблюдений и измерений"],g.rows.map(r=>[r.item_key,r.growth_per_hour,JSON.stringify(r.features),JSON.stringify(r.evidence)]));row.append(detail);box.append(row);}
if(!source.cohorts.length)box.append(el("p","Недостаточно подходящих измерений.","empty"));
}}
function creative(s){
const d=s.creative_intelligence,summary=panel("Creative Intelligence / Original content pilots");
summary.append(el("p","Черновик фиксирует гипотезу и бренд-бриф. Запуск через CLI требует точный SHA-256 и подтверждение владельца. Один общий концепт, две версии сценария и две раскадровки. Это предпроизводство, не готовые ролики.","muted"));
if(!d.campaigns.length)summary.append(el("p","Нет творческих кампаний. Используйте creative_intelligence draft с выбранным SHA-256 выборки из Viral Patterns.","empty"));
for(const c of d.campaigns){
const box=panel("Campaign / "+c.id);
box.append(fields({"Статус":c.state,"SHA-256 плана":c.plan_sha256}));
if(!c.plan){box.append(el("p","Нарушена целостность плана","empty"));continue;}
const p=c.plan;
box.append(el("h3","Бренд-бриф"),fields(p.brand),el("h3","Гипотеза"),fields({"Признак":p.comparison.label,"Медиана с признаком":p.comparison.yes_median,"Медиана без признака":p.comparison.no_median,"Статус":p.status,"SHA-256 выборки":p.cohort_sha256}),el("h3","Варианты"),fields(p.variants),el("h3","План измерения"),fields(p.measurement));
if(c.stages.length)table(box,["Этап","Исполнитель","Статус","Task ID"],c.stages.map(t=>[t.stage,t.assignee,t.state,t.task_id]));
else box.append(el("p","Ожидает подтверждения владельца. Задачи ещё не созданы.","muted"));
}}
function performance(s){
const d=s.performance,summary=panel("Performance / Own-content pilot");
summary.append(el("p","Одна пара публикаций, точные замеры в возрасте 1 и 25 часов. Наблюдение, не доказательство эффективности. Утверждённые наблюдения не внедряются как навыки автоматически.","muted"));
if(!d.pilots.length)summary.append(el("p","Нет зарегистрированных пилотов. Создание и привязка через CLI performance.","empty"));
for(const p of d.pilots){const box=panel(p.campaign);
box.append(fields({"Статус":p.state,"SHA-256 плана":p.plan_sha256}));if(!p.plan)continue;
box.append(fields({"Признак":p.plan.feature,"Условия":p.plan.conditions,"Метрика":p.plan.measurement.metric,"Привязки":p.bindings}));
if(p.outcome){const o=p.outcome;table(box,["Вариант","Просмотры 1ч","Просмотры 25ч","Прирост"],Object.entries(o.arms).map(([k,a])=>[k,a.start_views,a.end_views,a.delta]));
box.append(fields({"Разница B − A":o.difference_B_minus_A,"Наблюдаемое направление":o.observed_direction,"Отклонения":o.deviations,"SHA-256 результата":p.outcome_sha256,"Внедрение навыка":o.promotion_eligible}));
if(p.review)box.append(fields(p.review));}
}}
const views={overview,knowledge:graph,competency,learning,research,models,communication,social,video,audio,patterns,creative,performance};
function render(){ $("heading").textContent=titles[view];$("sectionCode").textContent="ORDO / "+view.toUpperCase();$("content").replaceChildren();if(snapshot)views[view](snapshot);else $("content").append(el("p","Выберите проект для просмотра реальных данных.","empty"));}
async function refresh(){const id=$("project").value,n=++serial;snapshot=null;focus="";query="";render();if(!id){$("status").textContent="Проект не выбран";return;}$("status").textContent="Загрузка снимка базы…";try{const s=await api("/api/command/"+encodeURIComponent(id));if(n!==serial)return;snapshot=s;$("status").textContent=s.project.name+" · Снимок получен "+new Date().toLocaleTimeString();render();}catch(e){if(n===serial){$("status").textContent=e.message;render();}}}
$("tabs").addEventListener("click",e=>{const b=e.target.closest("button[data-view]");if(!b)return;view=b.dataset.view;for(const t of $("tabs").querySelectorAll("button"))t.removeAttribute("aria-current");b.setAttribute("aria-current","page");render();});
$("project").onchange=refresh;$("refresh").onclick=refresh;
(async()=>{try{const office=await api("/api/office");for(const p of office.projects)$("project").add(new Option(p.name,p.id));if(office.projects.length===1)$("project").value=office.projects[0].id;await refresh();}catch(e){$("status").textContent=e.message;}})();
