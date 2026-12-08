"use strict";
const $=id=>document.getElementById(id);
const token=location.hash.slice(1)||sessionStorage.getItem("office.session")||"";
if(location.hash){sessionStorage.setItem("office.session",token);history.replaceState(null,"",location.pathname);}
const titles={overview:"Command Center",knowledge:"Knowledge Graph",competency:"Competency",learning:"Evolution Lab",research:"Research Intelligence",models:"Model Routing"};
let view="overview",snapshot=null,serial=0,focus="",query="";
function el(tag,text,cls){const x=document.createElement(tag);if(text!==undefined)x.textContent=String(text);if(cls)x.className=cls;return x;}
async function api(path){const res=await fetch(path,{headers:{Authorization:"Bearer "+token},cache:"no-store"});if(!res.ok)throw Error("Ошибка загрузки: HTTP "+res.status);return res.json();}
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
const b=panel("Расходы проекта");if(s.budget){b.append(fields({"Лимит":money(s.budget.limit_micros),"Списано":money(s.budget.spent),"Зарезервировано":money(s.budget.held),"Доступно":money(s.budget.available),"Невыясненных списаний":s.budget.unresolved}));b.append(el("p","Только операции, зарегистрированные в бюджетном реестре ORDO. Не баланс провайдера.","muted"));}else b.append(el("p","Бюджет не настроен","empty"));
const d=panel("Следующее действие диспетчера"),p=s.dispatch.plan;d.append(fields({"Статус":p.state,"Действие":p.action,"Причина":p.reason,"ID":p.identity,"Требуется разрешение":p.permission}));
table(d,["Блокировка","ID","Причина"],p.blockers.map(x=>[x.kind,short(x.id),x.reason]));
table(panel("Ожидают решения"),["Тип","ID","Статус"],p.reviews.map(x=>[x.kind,short(x.id),x.state]));
table(panel("Последние задания"),["Задача","Исполнитель","Статус"],s.queue.map(x=>[x.goal,x.actor,x.status]));
table(panel("История диспетчера"),["Время UTC","Действие","Статус","Целостность плана"],s.dispatch.history.map(x=>[x.created_at,x.action,x.state,x.plan_intact]));}
function competency(s){table(panel("Оценки активных навыков"),["Навык","Протокол","Результат","Цель","Случаи","Критические","Статус"],s.competency.map(x=>[x.name,x.protocol,percent(x.pass_rate_bp),percent(x.target_bp),x.cases,x.critical,x.state]));$("content").append(el("p","Это измерения конкретной методики в конкретном протоколе, не общий интеллект сотрудника.","muted"));}
function learning(s){const box=panel("Циклы саморазвития");if(!s.learning.length)box.append(el("p","Нет зарегистрированных циклов","empty"));for(const c of s.learning){const r=el("article",undefined,"record");r.append(el("h3",c.state),fields({"Цикл":c.cycle,"Навык":c.skill,"Пауза":c.paused,"Следующий шаг":c.next_action,"Гипотеза":c.hypothesis,"Эксперимент":c.trial,"Задача отчёта":c.report_task}));if(c.outcome)r.append(fields(c.outcome));box.append(r);}}
function research(s){const box=panel("Политика исследований");box.append(s.research.policy?fields(s.research.policy):el("p","Политика не настроена","empty"));table(panel("Исследовательская очередь"),["Тип","Статус","Источник"],s.research.inbox.map(x=>[x.kind,x.state,x.source_key]));}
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
const views={overview,knowledge:graph,competency,learning,research,models};
function render(){ $("heading").textContent=titles[view];$("sectionCode").textContent="ORDO / "+view.toUpperCase();$("content").replaceChildren();if(snapshot)views[view](snapshot);else $("content").append(el("p","Выберите проект для просмотра реальных данных.","empty"));}
async function refresh(){const id=$("project").value,n=++serial;snapshot=null;focus="";query="";render();if(!id){$("status").textContent="Проект не выбран";return;}$("status").textContent="Загрузка снимка базы…";try{const s=await api("/api/command/"+encodeURIComponent(id));if(n!==serial)return;snapshot=s;$("status").textContent=s.project.name+" · Снимок получен "+new Date().toLocaleTimeString();render();}catch(e){if(n===serial){$("status").textContent=e.message;render();}}}
$("tabs").addEventListener("click",e=>{const b=e.target.closest("button[data-view]");if(!b)return;view=b.dataset.view;for(const t of $("tabs").querySelectorAll("button"))t.removeAttribute("aria-current");b.setAttribute("aria-current","page");render();});
$("project").onchange=refresh;$("refresh").onclick=refresh;
(async()=>{try{const office=await api("/api/office");for(const p of office.projects)$("project").add(new Option(p.name,p.id));if(office.projects.length===1)$("project").value=office.projects[0].id;await refresh();}catch(e){$("status").textContent=e.message;}})();
