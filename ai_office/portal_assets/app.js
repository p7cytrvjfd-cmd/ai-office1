"use strict";
const $ = id => document.getElementById(id);
const token = location.hash.slice(1) || sessionStorage.getItem("office.session") || "";
if (location.hash) {
  sessionStorage.setItem("office.session", token);
  history.replaceState(null, "", location.pathname);
}
const types = {job:"Исполнение",fact:"Условие задачи",interface:"Точка входа",system:"Компонент",store:"Хранилище",owner:"Владелец",office:"Отдел",ceo:"Руководитель",specialist:"Специалист",auditor:"Аудитор",task:"Задача",event:"Событие",artifact:"Артефакт",audit:"Оценка",council:"Совещание",position:"Ход CEO"};
const states = {submitted:"Передано на аудит",stale:"Устарело",abandoned:"Остановлено",queued:"В очереди",running:"В работе",revision:"На доработке",review:"На аудите",awaiting_owner:"На приёмке",completed:"Завершена",agreed:"Согласовано",escalated:"Требуется решение",in_flight:"Ожидание ответа",ready:"Готово к ходу",failed:"Ошибка",complete:"Завершено"};
const keys = {active_work:"Есть задание в очереди",decision:"Решение",choice:"Выбор",alternative:"Альтернатива",tradeoff:"Компромисс",fact_id:"Опорный факт",experiment:"Предложенный эксперимент",failure_condition:"Условие пересмотра",id:"Идентификатор",task_id:"Задача",goal:"Цель",assignee:"Исполнитель",state:"Статус",evidence:"Материалы",review:"Заключение",actor:"Участник",position:"Позиция",proposal:"Предложение",objection:"Возражение",accepts_pair:"Приняты оба предложения",input_tokens:"Входные токены",output_tokens:"Выходные токены",created_at:"Время (UTC)",seq:"Номер события",kind:"Тип события",payload:"Данные события",submission:"Версия",digest:"SHA-256",bytes:"Размер, байт",recommendation:"Рекомендация",finding:"Заключение",quote:"Цитата",turn:"Индекс хода",model:"Модель",status:"Статус",accepted:"Принято",reason:"Обоснование",require_artifact:"Артефакт обязателен"};
const roles = {engineer:"Инженер",designer:"Дизайнер","dev-ceo":"CEO разработки","design-ceo":"CEO дизайна",owner:"Владелец",auditor:"Аудитор"};
const svgNS = "http://www.w3.org/2000/svg";
let data, office, taskId="", selected="", serial=0, points=new Map(), byId=new Map();
function renderTasks() {
  const project = $("projectFilter").value;
  const tasks = office.tasks.filter(t => !project || t.project_id === project);
  $("taskcount").textContent = tasks.length;
  $("tasks").replaceChildren();
  for (const t of tasks) {
    const b = action(t.goal, () => load(t.id), "taskitem" + (t.id === taskId ? " active" : ""));
    b.append(el("small", states[t.state] || t.state));
    for (const prerequisite of t["Блокирующие задачи"] || []) {
      b.append(el("small", "Ждёт «" + prerequisite.goal + "»"));
    }
    $("tasks").append(b);
  }
  if (!tasks.length) $("tasks").append(el("p", "Пока нет задач"));
}
let scale=1, tx=0, ty=0, drag=null, hit=-1;
const W=164,H=58,COL=220,ROW=100;
function el(tag, text, cls) {
  const e=document.createElement(tag);
  if(text!==undefined) e.textContent=text;
  if(cls) e.className=cls;
  return e;
}
function svg(tag, attrs, parent) {
  const e=document.createElementNS(svgNS,tag);
  for(const [k,v] of Object.entries(attrs)) e.setAttribute(k,v);
  parent.append(e);return e;
}
async function api(path, body, binary=false) {
  const opts={headers:{Authorization:"Bearer "+token}};
  if(body!==undefined){opts.method="POST";opts.headers["Content-Type"]="application/json";opts.body=JSON.stringify(body);}
  const res=await fetch(path,opts);
  if(!res.ok) throw Error((await res.json()).error || "Ошибка запроса");
  return binary?res.blob():res.json();
}
function action(label, fn, cls) {
  const b=el("button",label,cls);
  b.onclick=async()=>{b.disabled=true;try{await fn();}catch(e){$("message").textContent=e.message;}finally{b.disabled=false;}};
  return b;
}
async function load(id="", focus="", systems=false) {
  const n=++serial;
  try{
    const all=await api("/api/office");
    const result=id?await api("/api/task/"+id):systems?all.architecture:all;
    if(n!==serial)return;
    office=all;data=result;taskId=id;
    byId=new Map(data.nodes.map(node=>[node.id,node]));
    selected=byId.has(focus)?focus:id?"task/"+id:systems?"core":"owner";
    $("message").textContent="";
    $("overview").classList.toggle("active",!id&&!systems); $("systems").classList.toggle("active",systems);
    const filter = $("projectFilter"), chosen = filter.value;
    filter.replaceChildren(new Option("Все проекты", ""));
    const taskProject = $("taskform").elements.project;
    taskProject.replaceChildren(new Option("Без проекта", ""));
    for (const project of all.projects) {
      filter.add(new Option(project.name, project.id));
      taskProject.add(new Option(project.name, project.id));
    }
    filter.value = all.projects.some(p => p.id === chosen) ? chosen : "";
    renderTasks();
    $("gtitle").textContent=id?"Граф задачи":systems?"Архитектура":"Организация";
    $("counts").textContent=data.nodes.length+" узлов · "+data.edges.length+" связей";
    $("kind").replaceChildren(new Option("Все типы",""));
    for(const k of new Set(data.nodes.map(x=>x.kind)))$("kind").add(new Option(types[k],k));
    $("search").value="";hit=-1;
    layout();draw();inspect();fit();
  }catch(e){if(n===serial)$("message").textContent=e.message;}
}
function layout(){
  const columns=new Map();points=new Map();
  for(const n of data.nodes){if(!columns.has(n.column))columns.set(n.column,[]);columns.get(n.column).push(n);}
  const rows=Math.max(...Array.from(columns.values(),c=>c.length));
  for(const [c,nodes] of columns)nodes.forEach((n,i)=>points.set(n.id,{x:c*COL,y:(i+(rows-nodes.length)/2)*ROW}));
}
function matches(n){
  const query=$("search").value.trim().toLocaleLowerCase();
  return (!$("kind").value || $("kind").value===n.kind) && (!query || (n.title+" "+JSON.stringify(n.data)).toLocaleLowerCase().includes(query));
}
function draw(){
  const scene=$("scene");scene.replaceChildren();
  for(const edge of data.edges){
    const a=points.get(edge.source),b=points.get(edge.target);
    if(!a||!b)continue;
    const hot=edge.source===selected||edge.target===selected;
    const same=a.x===b.x,dir=b.x>=a.x?1:-1;
    const x=a.x+(dir===1?W:0),y=a.y+H/2;
    const end=b.x+(dir===1?0:W),ey=b.y+H/2;
    const bend=Math.max(24,Math.abs(end-x)*.4);
    const path=same?"M "+(a.x+W)+" "+y+" C "+(a.x+W+54)+" "+y+" "+(b.x+W+54)+" "+ey+" "+(b.x+W)+" "+ey:
      "M "+x+" "+y+" C "+(x+dir*bend)+" "+y+" "+(end-dir*bend)+" "+ey+" "+end+" "+ey;
    const line=svg("path",{d:path,class:"edge"+(hot?" hot":"")},scene);
    svg("title",{},line).textContent=edge.label;
    if(hot)svg("text",{x:same?a.x+W+40:(x+end)/2,y:(y+ey)/2-5,class:"edgeLabel","text-anchor":"middle"},scene).textContent=edge.label;
  }
  for(const n of data.nodes){
    const p=points.get(n.id);
    const cat=["ceo","specialist","auditor"].includes(n.kind)?"role":["task","artifact","position","event","audit","job"].includes(n.kind)?"work":"";
    const group=svg("g",{transform:"translate("+p.x+" "+p.y+")",class:"node "+cat+(n.id===selected?" selected":"")+(!matches(n)?" faded":""),tabindex:0,role:"button","aria-label":types[n.kind]+": "+n.title},scene);
    svg("title",{},group).textContent=n.title;
    svg("rect",{width:W,height:H,rx:8},group);
    svg("line",{x1:1,y1:14,x2:1,y2:44},group);
    svg("text",{x:12,y:19,class:"type"},group).textContent=types[n.kind].toUpperCase();
    const label=svg("text",{x:12,y:40,class:"title"},group);
    label.textContent=n.title.length>19?n.title.slice(0,18)+"…":n.title;
    group.onclick=()=>select(n.id);
    group.onkeydown=e=>{if(["Enter"," "].includes(e.key)){e.preventDefault();select(n.id);$("details").focus();}};
  }
  transform();
}
function transform(){
  $("scene").setAttribute("transform","translate("+tx+" "+ty+") scale("+scale+")");
  $("zoom").textContent=Math.round(scale*100)+"%";
}
function fit(){
  if(!points.size)return;
  const xs=Array.from(points.values(),p=>p.x),ys=Array.from(points.values(),p=>p.y);
  const w=Math.max(...xs)+W+45,h=Math.max(...ys)+H+20;
  const box=$("graph").getBoundingClientRect();
  scale=Math.min(1.35,(box.width-24)/w,(box.height-62)/h);
  tx=(box.width-w*scale)/2+8;ty=(box.height-h*scale)/2;transform();
}
function zoom(f,x,y){const next=Math.max(.04,Math.min(3.5,scale*f));tx=x-(x-tx)*next/scale;ty=y-(y-ty)*next/scale;scale=next;transform();}
function select(id,center=false){
  selected=id;
  if(center){const p=points.get(id),box=$("graph").getBoundingClientRect();scale=Math.max(.95,scale);tx=box.width/2-(p.x+W/2)*scale;ty=box.height/2-(p.y+H/2)*scale;}
  draw();inspect();
}
function fields(obj){
  const dl=el("dl");
  for(const [key,v] of Object.entries(obj)){
    dl.append(el("dt",keys[key]||key));
    const dd=el("dd");
    if(v!==null && typeof v==="object")dd.append(fields(v));
    else dd.textContent=v===null||v===""?"—":typeof v==="boolean"?(v?"Да":"Нет"):
      (["state","status","Статус"].includes(key)?states[v]:["assignee","actor"].includes(key)?roles[v]:null)||String(v);
    dl.append(dd);
  }
  return dl;
}
function inspect(){
  const box=$("details"),n=byId.get(selected);box.replaceChildren();
  if(!n)return;
  box.tabIndex=-1;
  box.append(el("h2",n.title),el("span",types[n.kind],"tag"));
  if(n.kind==="task"&&!taskId)box.append(action("Открыть граф задачи →",()=>load(n.data.id),"related"));
  if(n.kind==="task"&&taskId&&!n.data.active_work&&["queued","revision"].includes(n.data.state)){
    box.append(action("Поставить текстовый результат в очередь",async()=>{
      await api("/api/task/"+taskId+"/enqueue",{});await load(taskId);
    },"related"));
  }
  if(n.kind==="job"&&["queued","running"].includes(n.data.status)){
    box.append(action("Остановить задание",async()=>{
      if(!window.confirm(n.data.status==="running"?"Запрос модели мог уже уйти. Прекратить приём его результата?":"Убрать задание из очереди?"))return;
      await api("/api/job/"+n.data.id+"/abandon",{});await load(taskId,n.id);
    },"related"));
  }
  if(n.kind==="task"&&taskId&&n.data.state==="awaiting_owner"){
    box.append(action("Принять результат",async()=>{
      if(!confirm("Принять проверенный аудитором результат и завершить задачу?"))return;
      await api("/api/task/"+taskId+"/approve",{});await load(taskId);
    },"primary"));
  }
  if(n.kind==="artifact")box.append(action("Скачать проверенную версию",async()=>{
    const blob=await api("/api/artifact/"+taskId+"/"+n.data.id,undefined,true);
    const url=URL.createObjectURL(blob), a=el("a");a.href=url;a.download="artifact-"+n.data.id+".bin";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  },"related"));
  box.append(fields(n.data),el("h3","Связи узла"));
  for(const edge of data.edges.filter(e=>e.source===n.id||e.target===n.id)){
    const forward=edge.source===n.id,other=byId.get(forward?edge.target:edge.source);
    if(!other)continue;
    const b=action(other.title,()=>select(other.id,true),"related");
    b.append(el("small",(forward?"→ ":"← ")+edge.label));box.append(b);
  }
  box.parentElement.scrollTop=0;
}
$("overview").onclick=()=>load();$("systems").onclick=()=>load("","",true);$("refresh").onclick=()=>load(taskId,selected,$("systems").classList.contains("active"));
$("plus").onclick=()=>zoom(1.25,$("graph").clientWidth/2,$("graph").clientHeight/2);
$("minus").onclick=()=>zoom(.8,$("graph").clientWidth/2,$("graph").clientHeight/2);$("fit").onclick=fit;
$("graph").onwheel=e=>{e.preventDefault();const r=$("graph").getBoundingClientRect();zoom(e.deltaY<0?1.14:1/1.14,e.clientX-r.left,e.clientY-r.top);};
$("graph").onpointerdown=e=>{if(e.target.closest(".node"))return;drag=[e.clientX-tx,e.clientY-ty];$("graph").setPointerCapture(e.pointerId);};
$("graph").onpointermove=e=>{if(drag){tx=e.clientX-drag[0];ty=e.clientY-drag[1];transform();}};
$("graph").onpointerup=$("graph").onpointercancel=()=>{drag=null;};
function filter(){if(!data)return;hit=-1;draw();const count=data.nodes.filter(matches).length;$("message").textContent=$("search").value||$("kind").value?"Найдено узлов: "+count:"";}
$("search").oninput=filter;$("kind").onchange=filter;
$("next").onclick=()=>{const found=data?.nodes.filter(matches)||[];if(found.length){hit=(hit+1)%found.length;select(found[hit].id,true);}};
$("search").onkeydown=e=>{if(e.key==="Enter")$("next").click();};
$("create").onclick=()=>{$("formerror").textContent="";$("taskform").elements.project.value=$("projectFilter").value;$("newtask").showModal();$("taskform").elements.goal.focus();};
$("cancel").onclick=()=>$("newtask").close();
$("taskform").onsubmit=async e=>{
  e.preventDefault();const form=e.currentTarget,button=form.querySelector("[type=submit]");button.disabled=true;
  try{const t=await api("/api/tasks",Object.fromEntries(new FormData(form)));form.reset();$("newtask").close();await load(t.id);}
  catch(err){$("formerror").textContent=err.message;}finally{button.disabled=false;}
};
$("projectFilter").onchange = () => { if (office) renderTasks(); };
$("createProject").onclick = () => { $("projecterror").textContent = ""; $("projectDialog").showModal(); };
$("projectCancel").onclick = () => $("projectDialog").close();
$("projectform").onsubmit = async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const submit = form.querySelector("[type=submit]");
  submit.disabled = true;
  try {
    const project = await api("/api/projects", Object.fromEntries(new FormData(form)));
    form.reset();
    $("projectDialog").close();
    await load();
    $("projectFilter").value = project.id;
    renderTasks();
  } catch (error) {
    $("projecterror").textContent = error.message;
  } finally {
    submit.disabled = false;
  }
};
new ResizeObserver(()=>fit()).observe($("graph"));
let registry;
function renderLibrary() {
  const group = $("libraryGroup").value;
  const query = $("libraryQuery").value.trim().toLocaleLowerCase();
  const sources = registry.sources.filter(s =>
    (group === "all" || (group === "top" ? s.rank : s.groups.includes(Number(group)))) &&
    (s.name + " " + s.pilot + " " + s.url).toLocaleLowerCase().includes(query)
  ).sort((a,b) => (a.rank || 100) - (b.rank || 100) || a.name.localeCompare(b.name));
  $("libraryCount").textContent = "Источников: " + sources.length + " из " + registry.sources.length;
  $("libraryList").replaceChildren();
  for (const source of sources) {
    const entry = el("article");
    const link = el("a", source.name);
    link.href = source.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    const labels = source.groups.map(i => registry.groups[i]);
    if (source.rank) labels.push("Приоритет №" + source.rank + " · " + source.priority + "/100");
    entry.append(link);
    if (source.integration) entry.append(el("p", source.integration));
    entry.append(el("p", source.pilot), el("small", labels.join(" · ")));
    $("libraryList").append(entry);
  }
}
$("libraryOpen").onclick = async () => {
  try {
    if (!registry) {
      registry = await api("/api/library");
      $("libraryGroup").replaceChildren(new Option("Все направления", "all"), new Option("Топ-15", "top"));
      registry.groups.forEach((name, i) => $("libraryGroup").add(new Option(name, String(i))));
    }
    renderLibrary();
    $("library").showModal();
  } catch (error) { $("message").textContent = error.message; }
};
$("libraryQuery").oninput = renderLibrary;
$("libraryGroup").onchange = renderLibrary;
$("libraryClose").onclick = () => $("library").close();
load();
