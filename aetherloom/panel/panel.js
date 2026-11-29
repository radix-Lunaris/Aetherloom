"use strict";
let token="", role="", messageTimer, refreshing=false, refreshFailures=0;
let panelAccess=null;
const rowCache=new Map();
const el=id=>document.getElementById(id);
function message(text,error=false){
 const node=el("message");node.textContent=text;node.classList.toggle("error",error);node.hidden=false;
 clearTimeout(messageTimer);messageTimer=setTimeout(()=>{node.hidden=true;},error?12000:4000);
}
async function api(path,body,method){
 const headers={"Content-Type":"application/json"};if(token)headers.Authorization="Bearer "+token;
 const response=await fetch(new URL("api/"+path,location.href),{method:method||(body?"POST":"GET"),headers,body:body?JSON.stringify(body):undefined,cache:"no-store",credentials:"omit"});
 const data=await response.json();if(!response.ok)throw Object.assign(new Error(typeof data.detail==="string"?data.detail:"请求失败，请稍后重试"),{status:response.status});return data;
}
function rows(id,data,keys){
 const target=el(id);
 const cache=rowCache.get(id)||new Map();rowCache.set(id,cache);
 const ids=new Set(data.map(item=>item.id||item.name));
 for(const [key,entry] of cache)if(!ids.has(key)){entry.node.remove();cache.delete(key);}
 target.querySelectorAll('.empty-cell').forEach(cell=>cell.parentElement.remove());
 if(!data.length){const tr=document.createElement("tr"),td=document.createElement("td");td.colSpan=keys.length;td.className="empty-cell";
 const title=document.createElement("strong"),hint=document.createElement("span");title.textContent=id==="streams"?"暂无匹配的连接流":id==="rooms"?"还没有实例记录":"暂无账号";
 hint.textContent=id==="streams"?"":id==="rooms"?"从客户端创建实例后，可以在这里查看。":"创建第一个软件账号后，它会出现在这里。";td.append(title,hint);tr.append(td);target.append(tr);return;}
 for(const item of data){
 const identity=item.id||item.name, signature=JSON.stringify(item),old=cache.get(identity);
 if(old&&old.signature===signature)continue;
 const tr=document.createElement("tr");for(const key of keys){const td=document.createElement("td");let value=item[key];
 if(key==="role"){const badge=document.createElement("span");badge.className="role-badge"+(value==="player"?" player":"");badge.textContent=value;td.append(badge);}
 else{if(key==="disabled")value=value?"已停用":"正常";if(key==="state")value=({idle:"空闲",preparing:"准备中",recovery_required:"Host 已断开 · 待恢复",ready:"已就绪",uploading:"同步中"})[value]||value;if(key==="host"&&!value)value="暂无 Host";td.textContent=String(value??"—");if(key==="id")td.className="cell-id";}
 tr.append(td);}
 const actions=document.createElement('td');actions.className='row-actions';
 const button=(label,fn)=>{const b=document.createElement('button');b.type='button';b.className='secondary compact';b.textContent=label;b.addEventListener('click',fn);actions.append(b);};
 if(id==='users'&&item.role!=='root'&&(role==='root'||item.role==='player')){
 button('管理',()=>accountDialog(item));
 button(item.disabled?'启用':'停用',()=>confirmAction('确认'+(item.disabled?'启用':'停用')+' '+item.name+'？',()=>api('users/'+encodeURIComponent(item.name),{disabled:!item.disabled},'PATCH')));
 button('删除',()=>confirmAction('删除账号 '+item.name+'？已有登录将立即失效。拥有房间或正在托管的账号不能删除。',()=>api('users/'+encodeURIComponent(item.name),undefined,'DELETE')));
 }else if(id==='users'){actions.textContent='受保护';}
 if(id==="streams" && item.can_manage && item.channel==="data" && !item.closed){
 button("断开此流",()=>confirmAction("断开 "+item.player+" 的这条连接？",()=>api("rooms/"+item.room+"/streams/"+item.epoch+"/"+item.id,undefined,"DELETE")));
 }
 if(id==='rooms'&&item.can_manage){
 button('管理',()=>roomDialog(item));button('成员',()=>membersDialog(item));
 button('恢复',()=>recoveryDialog(item));button('连接状态',()=>connectionsDialog(item));
 button('删除',()=>confirmAction('删除共享房间 '+item.name+'？客户端将无法再使用该房间。存档历史保留在服务端用于恢复。',()=>api('rooms/'+encodeURIComponent(item.id),undefined,'DELETE')));
 }
 tr.append(actions);
 if(old)old.node.replaceWith(tr);else target.append(tr);
 cache.set(identity,{signature,node:tr});}
}

function dialog(title,fields,submit){
 const d=document.createElement('dialog'),form=document.createElement('form'),h=document.createElement('h2');h.textContent=title;form.append(h);
 const inputs={};for(const field of fields){const label=document.createElement('label');label.textContent=field.label;
 const input=document.createElement(field.options?'select':'input');input.name=field.key;
 if(field.options)for(const value of field.options){const option=document.createElement('option');option.value=value;option.textContent=value;input.append(option);}
 else{input.type=field.password?'password':'text';input.maxLength=field.password?1024:200;if(field.password){input.minLength=6;input.autocomplete='new-password';}}
 input.value=field.value??'';input.required=!!field.required;inputs[field.key]=input;label.append(input);form.append(label);}
 const error=document.createElement('p');error.className='dialog-error';form.append(error);
 const actions=document.createElement('div');actions.className='dialog-actions';const cancel=document.createElement('button');cancel.type='button';cancel.className='secondary';cancel.textContent='取消';cancel.onclick=()=>d.close();
 const save=document.createElement('button');save.type='submit';save.className='primary';save.textContent='确认';actions.append(cancel,save);form.append(actions);
 form.onsubmit=async e=>{e.preventDefault();save.disabled=true;try{await submit(Object.fromEntries(Object.entries(inputs).map(([k,v])=>[k,v.value])));d.close();await refresh();message('操作已完成');}catch(e){error.textContent=e.message;}finally{save.disabled=false;}};
 d.addEventListener('close',()=>d.remove());d.append(form);document.body.append(d);d.showModal();
}
function confirmAction(text,action){dialog(text,[],action);}
function accountDialog(item){
 const fields=[{key:'username',label:'账号名称',value:item.name,required:true},{key:'password',label:'新密码（留空不修改，至少6位）',password:true}];
 if(role==='root')fields.push({key:'role',label:'权限等级组',value:item.role,options:['player','admin']});
 dialog('管理账号 · '+item.name,fields,body=>{if(!body.password)delete body.password;return api('users/'+encodeURIComponent(item.name),body,'PATCH');});
}
async function roomDialog(item){try{
 const canTransfer=role==='root'||item.owner===personalInfo.name;
 const options=canTransfer?await api('rooms/'+item.id+'/account-options'):[];
 const fields=[
 {key:'name',label:'房间名称',value:item.name,required:true},
 {key:'environment',label:'游戏环境（版本和加载器）',value:item.environment||'',required:true},
 {key:'mode',label:'连接策略',value:item.mode||'AUTO',options:['AUTO','RELAY','DIRECT']}];
 if(canTransfer)fields.push({key:'owner',label:'所有者账号',value:item.owner,options:options.map(account=>account.name),required:true});
 dialog('管理共享房间',fields,body=>api('rooms/'+item.id,body,'PATCH'));}catch(e){message(e.message,true);}}
function personRow(name, current, choices, update){
 const row=element("div","person-row"),avatar=element("span","avatar",Array.from(name)[0].toUpperCase());
 row.append(avatar,element("strong","",name));
 if(!choices){row.append(element("span","chip",current));return row;}
 const select=element("select");select.setAttribute("aria-label",name+" 权限");for(const [value,label] of choices)select.add(new Option(label,value));
 select.value=current;row.append(select);
 const apply=element("button","secondary compact","保存");apply.type="button";apply.onclick=async()=>{apply.disabled=true;try{await update(select.value);message("已保存");}catch(error){message(error.message,true);}finally{apply.disabled=false;}};row.append(apply);return row;
}
async function membersDialog(item){
 try{
 const base="rooms/"+encodeURIComponent(item.id);
 const canEdit=role==="root"||item.owner===personalInfo.name;
 const [members,options]=await Promise.all([api(base+"/members"),canEdit?api(base+"/account-options"):Promise.resolve([])]);
 const roles=new Map(members.map(m=>[m.actor,m.role]));roles.set(item.owner,"owner");
 const d=element("dialog"),title=element("h2","",item.name+" · 成员"),hint=element("p","muted",canEdit?"在玩家所在行选择成员、管理员或移除，然后保存。":"当前房间的成员和权限。");
 d.append(title,hint);for(const name of new Set([...roles.keys(),...options.map(x=>x.name)])){
 const current=roles.get(name)||"remove";
 d.append(personRow(name,name===item.owner?"所有者":current,canEdit&&name!==item.owner?[["member","成员"],["admin","实例管理员"],["remove","非成员"]]:null,
  value=>api(base+"/members",{username:name,role:value})));
 }const close=element("button","secondary","关闭");close.onclick=()=>d.close();d.append(close);d.onclose=()=>d.remove();document.body.append(d);d.showModal();
 }catch(error){message(error.message,true);}
}
async function recoveryDialog(item){
 try{const [candidates,head]=await Promise.all([api('rooms/'+item.id+'/recoveries'),api('rooms/'+item.id+'/head')]);
 if(!candidates.length){message('此房间暂无待审批恢复候选');return;}
 dialog('审批恢复 · 先确认所有Host已正常保存退出。恢复会新增权威版本，保留当前版本。',[
 {key:'candidate',label:'候选ID（提交人、原始基准）',options:candidates.map(c=>c.id)},
 {key:'confirm',label:'输入“确认恢复”以批准，当前版本 '+(head.version||'无'),required:true}
 ],body=>{if(body.confirm!=='确认恢复')throw new Error('请输入确认恢复');return api('rooms/'+item.id+'/recoveries/'+body.candidate+'/approve',{expected_head:head.version});});
 }catch(e){message(e.message,true);}
}
function gib(n){return n==null?"—":(n/1024**3).toFixed(2);}
function metric(label,value,unit,note,icon){
 const card=document.createElement("div");card.className="metric";
 const caption=document.createElement("div");caption.className="metric-label";caption.textContent=label;
 const symbol=document.createElement("span");symbol.className="metric-icon";symbol.textContent=icon;caption.append(symbol);
 const number=document.createElement("strong");number.textContent=String(value);const units=document.createElement("span");units.textContent=unit;number.append(units);
 const foot=document.createElement("small");foot.textContent=note;card.append(caption,number,foot);return card;
}
async function refresh(){
 if(refreshing||!token)return;
 refreshing=true;
 try{
 const [status,rooms,users]=await Promise.all([api("status"),api("rooms"),role==="player"?Promise.resolve([]):api("users")]);
 const metricCards=[metric("可用磁盘",gib(status.disk_free),"GiB","容量 "+gib(status.disk_total)+" GiB","▱"),
 metric("可用内存",gib(status.memory_available),"GiB","物理内存 "+gib(status.memory_total)+" GiB","▤"),
 metric("共享房间",status.rooms,"个","持久世界与当前 Host","▦"),metric("软件账号",status.accounts,"个","独立的软件登录身份","◎")];
 const metrics=el('metrics');
 metricCards.forEach((card,index)=>{const old=metrics.children[index];
 if(!old)metrics.append(card);else for(let i=0;i<card.children.length;i++){
 if(old.children[i].innerHTML!==card.children[i].innerHTML)old.children[i].replaceChildren(...card.children[i].childNodes);
 }});
 const diskUsed=status.disk_total?100*(1-status.disk_free/status.disk_total):0;
 el("disk-progress").value=diskUsed;el("disk-label").textContent=diskUsed.toFixed(1)+"% · "+gib(status.disk_total-status.disk_free)+" / "+gib(status.disk_total)+" GiB";
 const memUsed=status.memory_total?100*(1-status.memory_available/status.memory_total):0;el("memory-progress").value=memUsed;
 el("memory-label").textContent=status.memory_total?memUsed.toFixed(1)+"% · "+gib(status.memory_total-status.memory_available)+" / "+gib(status.memory_total)+" GiB":"暂无数据";
 el("cpu-count").textContent=status.cpu_count??"—";el("load-average").textContent=status.load_average?status.load_average[0].toFixed(2):"—";
 el("service-version").textContent=status.version||"—";el("updated").textContent=new Date().toLocaleTimeString();
 el("room-count").textContent=rooms.length+" 个实例";el("account-count").textContent=users.length+" 个账号";
 rows("rooms",rooms,["name","environment","owner","host","state","epoch"]);rows("users",users,["name","role","disabled"]);
 if(!el("view-streams").hidden){
 const sessions=await Promise.all(rooms.filter(r=>r.host).map(async r=>{
 let detail;
 try{detail=await api("rooms/"+r.id+"/diagnostics");}catch(error){if(error.status===403||error.status===404)return [];throw error;}
 return detail.streams.map(s=>({...s,room:r.id,name:r.name,host:r.host,epoch:detail.epoch,can_manage:detail.can_manage,
 route:Object.values(s.reports||{}).map(v=>[v.active_path,v.switch_phase].filter(Boolean).join(" · ")).join(" / ")||"等待端点上报"}));
 }));
 const query=el("stream-filter").value.trim().toLowerCase();
 rows("streams",sessions.flat().filter(s=>[s.name,s.host,s.player,s.route].join(" ").toLowerCase().includes(query)),["name","host","player","epoch","channel","route"]);
 }
 refreshFailures=0;
 }finally{refreshing=false;}
}
function showView(name){
 document.querySelectorAll(".view").forEach(v=>{v.hidden=v.id!=="view-"+name;});
 document.querySelectorAll("[data-view]").forEach(b=>{const active=b.dataset.view===name;b.classList.toggle("active",active);if(active)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");});
 if(name==="settings")loadSettings().catch(e=>message(e.message,true));
 el("breadcrumb").textContent=({overview:"服务器概况",instances:"共享房间",streams:"会话流",settings:"面板设置",accounts:"账号管理",profile:"用户中心"})[name];
}
document.querySelectorAll("[data-view]").forEach(b=>b.addEventListener("click",()=>showView(b.dataset.view)));
el("toggle-password").addEventListener("click",()=>{const visible=el("password").type==="password";el("password").type=visible?"text":"password";el("toggle-password").textContent=visible?"隐藏":"显示";el("toggle-password").setAttribute("aria-label",visible?"隐藏密码":"显示密码");});
const avatars={initial:"First letter",grass:"Grass",bee:"Bee",fox:"Fox",slime:"Slime",ore:"Ore",pumpkin:"Pumpkin"};
function showAvatar(node,key,name){
 if(!avatars[key]||key==="initial"){node.textContent=Array.from(name)[0]?.toUpperCase()||"A";return;}
 const image=element("img");image.alt="";image.src="avatar-"+key+".png";node.replaceChildren(image);
}
let personalInfo={},expireTimer;
function element(tag,cls,text){
 const node=document.createElement(tag);if(cls)node.className=cls;if(text!=null)node.textContent=text;return node;
}
function renderProfile(info){
 personalInfo=info;
 el("actor").textContent=info.nickname||info.name;
 showAvatar(el("actor-initial"),info.avatar,info.nickname||info.name);
 el("profile-name").value=info.nickname||"";el("profile-email").value=info.email||"";
 const choices=el("avatar-options");choices.replaceChildren();
 for(const [key,glyph] of Object.entries(avatars)){
  const b=element("button","preset");showAvatar(b,key,info.nickname||info.name);b.type="button";b.title=({initial:"首字母",grass:"草方块",bee:"蜜蜂",fox:"狐狸",slime:"史莱姆",ore:"钻石",pumpkin:"南瓜"})[key];
  b.setAttribute("aria-label",b.title);b.dataset.value=key;b.setAttribute("aria-pressed",String(key===info.avatar));b.onclick=()=>{for(const other of choices.children)other.setAttribute("aria-pressed",String(other===b));};choices.append(b);
 }
}
function accountMenu(open){document.querySelector(".account-pop").hidden=!open;el("account-toggle").setAttribute("aria-expanded",String(open));}
const menu=document.querySelector(".account-menu");
menu.onpointerenter=e=>{if(e.pointerType==="mouse")accountMenu(true);};menu.onpointerleave=()=>accountMenu(false);
el("account-toggle").onclick=()=>accountMenu(true);
document.addEventListener("pointerdown",e=>{if(!menu.contains(e.target))accountMenu(false);});
document.addEventListener("keydown",e=>{if(e.key==="Escape")accountMenu(false);});
el("open-center").onclick=()=>{accountMenu(false);showView("profile");};
el("personal-form").onsubmit=async e=>{e.preventDefault();try{renderProfile(await api("me/profile",{nickname:el("profile-name").value,email:el("profile-email").value,avatar:el("avatar-options").querySelector('[aria-pressed=true]').dataset.value},"PUT"));message("个人资料已保存");}catch(e){message(e.message,true);}};
el("password-form").onsubmit=async e=>{e.preventDefault();try{await api("me/password",{current_password:el("password-current").value,password:el("password-next").value});forgetSession();location.reload();}catch(e){message(e.message,true);}};
const sessionKey="aetherloom-panel-session:"+location.pathname;
function forgetSession(){localStorage.removeItem(sessionKey);}
async function enter(result,view){
 if(result.expires_at && result.expires_at<=Date.now())throw new Error("登录已过期");
 token=result.token;role=result.role;panelAccess=(await api("panel/access")).access;
 document.querySelectorAll("[data-view]").forEach(b=>{b.hidden=(b.dataset.view==="settings"&&!panelAccess)||(b.dataset.view==="accounts"&&role==="player");});
 el("admin-option").disabled=role!=="root";
 renderProfile(await api("me"));el("actor-role").textContent=({root:"服务器所有者",admin:"服务器管理员",player:"玩家"})[role];
 el("workspace").hidden=false;el("login-section").hidden=true;showView(view);await refresh();
 const expires=result.expires_at||Date.now()+result.expires_in*1000;
 localStorage.setItem(sessionKey,JSON.stringify({token,role,expires_at:expires}));
 clearTimeout(expireTimer);expireTimer=setTimeout(()=>{forgetSession();location.reload();},Math.max(0,expires-Date.now()));
}
el("login").onsubmit=async e=>{e.preventDefault();const button=e.target.querySelector('[type="submit"]');button.disabled=true;
 try{await enter(await api("panel/login",{username:el("username").value,password:el("password").value}),"overview");el("password").value="";}
 catch(error){message(error.message,true);}finally{button.disabled=false;}};
const ticket=new URLSearchParams(location.hash.slice(1)).get("handoff");
if(ticket){forgetSession();history.replaceState(null,"",location.pathname);api("panel/exchange",{ticket}).then(result=>enter(result,"profile")).catch(e=>message(e.message,true));}
else {
 try {
  const saved=JSON.parse(localStorage.getItem(sessionKey)||"null");
  if(saved?.token && saved.expires_at>Date.now()){
   enter(saved,"overview").catch(()=>{token="";forgetSession();el("workspace").hidden=true;el("login-section").hidden=false;});
  }else forgetSession();
 }catch{forgetSession();}
}
api("panel/branding").then(data=>document.querySelectorAll("[data-icp]").forEach(n=>n.textContent=data.icp)).catch(()=>{});
el("logout").addEventListener("click",async()=>{try{await api("logout",{});}catch{}finally{forgetSession();token="";location.reload();}});
el("create-user").addEventListener("submit",async e=>{
 e.preventDefault();const button=e.target.querySelector("button");button.disabled=true;
 try{await api("users",{username:el("new-name").value,password:el("new-password").value,role:el("new-role").value});el("new-password").value="";el("new-name").value="";await refresh();message("账号已创建，请通过安全渠道告知使用者。");}
 catch(error){message(error.message,true);}finally{button.disabled=false;}
});

async function connectionsDialog(item){
 const d=document.createElement('dialog'),title=document.createElement('h2'),body=document.createElement('div'),close=document.createElement('button');
 title.textContent='连接状态 · '+item.name;close.textContent='关闭';close.onclick=()=>d.close();
 body.style.whiteSpace='pre-wrap';d.append(title,body,close);document.body.append(d);d.showModal();
 let busy=false;
 async function update(){if(busy||!d.open)return;busy=true;
 try{const state=await api('rooms/'+item.id+'/diagnostics');
 const badges=[element("span","chip",state.state),element("span","chip","Host "+(state.host||"无")),element("span","chip","代次 "+state.epoch)];
 const detail=state.streams.map(s=>{const row=element("div","person-row");row.append(element("strong","",s.player),element("span","chip",s.mode),element("span","chip",s.channel));for(const [side,v] of Object.entries(s.reports||{}))row.append(element("span","chip "+(v.active_path==="direct"?"direct":"relay"),side+" · "+(v.active_path||"等待上报")));return row;});
 body.replaceChildren(...badges,...(detail.length?detail:[element("p","muted","当前没有连接流")]));
 }catch(e){body.textContent=e.message;}finally{busy=false;}}
 const timer=setInterval(update,5000);d.addEventListener('close',()=>{clearInterval(timer);d.remove();});await update();
}
async function autoRefresh(){
 if(token&&!document.hidden){try{await refresh();}catch(e){refreshFailures=Math.min(refreshFailures+1,4);el('updated').textContent='连接中断，自动重试';}}
 setTimeout(autoRefresh,(document.hidden?30000:5000)*2**refreshFailures);
}
setTimeout(autoRefresh,5000);

;(() => {
  const control = document.getElementById("appearance");
  const system = matchMedia("(prefers-color-scheme: dark)");
  const modes = ["system","light","dark"];
  const labels = {system:"跟随系统",light:"亮色",dark:"暗色"};
  let mode = localStorage.getItem("appearance") || "dark";
  function paint() {
    document.documentElement.dataset.theme = mode === "system" ? (system.matches ? "dark" : "light") : mode;
    control.textContent = labels[mode];
  }
  control.addEventListener("click", () => {
    mode = modes[(modes.indexOf(mode)+1)%3];
    localStorage.setItem("appearance",mode);
    paint();
  });
  system.addEventListener("change",paint);
  paint();
})();

const entryKeys=["address","domain","port","path","icp","session_seconds"];
async function loadSettings(){
 const info=await api("panel/settings");
 for(const key of entryKeys)el("panel-"+key).value=info.current[key]??(key==="session_seconds"?300:"");
 for(const input of el("panel-entry").elements)input.disabled=panelAccess!=="edit";
 el("panel-grants").hidden=role!=="root";
 if(role==="root"){
  const grants=new Map(info.grants.map(g=>[g.actor,g.access_level]));
  const users=await api("users");
  el("grant-rows").replaceChildren(...users.map(u=>personRow(u.name,u.role==="root"?"所有者":grants.get(u.name)||"none",
   u.role==="root"?null:[["none","不可见"],["view","仅查看"],["edit","可修改"]],
   value=>api("panel/grants/"+encodeURIComponent(u.name),{access:value},"PUT"))));
 }
}
el("panel-entry").onsubmit=e=>{
 e.preventDefault();const body=Object.fromEntries(entryKeys.map(k=>[k,el("panel-"+k).value.trim()]));
 body.port=Number(body.port);body.session_seconds=Number(body.session_seconds);
 confirmAction(`应用 ${body.domain}:${body.port}/${body.path}/ 并重启面板入口？网页会话有效期 ${body.session_seconds} 秒。`,async()=>{
  await api("panel/settings",body);
  location.assign("https://"+body.domain+":"+body.port+"/"+body.path+"/");
 });
};
document.addEventListener("focusin",event=>{
 const select=event.target;
 if(!(select instanceof HTMLSelectElement)||select.options.length<6||select.dataset.searchable)return;
 select.dataset.searchable="1";
 const filter=document.createElement("input");
 filter.type="search";filter.placeholder="筛选选项";filter.autocomplete="off";
 filter.setAttribute("aria-label","筛选"+(select.labels[0]?.textContent||"选项"));
 filter.addEventListener("input",()=>{
  const query=filter.value.trim().toLowerCase();
  for(const option of select.options)option.hidden=!option.text.toLowerCase().includes(query);
 });
 select.before(filter);
});

// Each face carries a sparse cloud of illuminated points in model space.
(() => {
  const surfaces = Array.from(document.querySelectorAll(".point-field"), canvas => ({
    canvas, context: canvas.getContext("2d"), visible: false,
  })).filter(surface => surface.context);
  if (!surfaces.length) return;

  const definitions = [
    {origin:[-1,1,1],  u:[2,0,0],  v:[0,0,-2], normal:[0,1,0], material:"grass"},
    {origin:[-1,-1,-1],u:[2,0,0],  v:[0,0,2],  normal:[0,-1,0],material:"soil"},
    {origin:[-1,1,1],  u:[2,0,0],  v:[0,-2,0], normal:[0,0,1], material:"side"},
    {origin:[1,1,-1],  u:[-2,0,0], v:[0,-2,0], normal:[0,0,-1],material:"side"},
    {origin:[1,1,1],   u:[0,0,-2], v:[0,-2,0], normal:[1,0,0], material:"side"},
    {origin:[-1,1,-1], u:[0,0,2],  v:[0,-2,0], normal:[-1,0,0],material:"side"},
  ];
  const resolution=96;
  const daylight={
    grass:["#477c27","#578431","#6e993e","#80a34c","#4d7129"],
    soil:["#85502f","#905c3b","#a06b46","#b67d52","#684a36"],
  };
  const dusk={
    grass:["#83bd50","#a9d66a","#b5e47d","#d9f4ac","#6fa65a"],
    soil:["#b9875b","#cb9c72","#d0ab85","#e5c49e","#aa8068"],
  };
  function noise(x,y,seed){
    let hash=Math.imul(x+19+seed,73856093)^Math.imul(y+37,19349663);
    hash=Math.imul(hash^(hash>>>16),0x45d9f3b);
    return (hash^(hash>>>16))>>>0;
  }
  const faces=definitions.map((face,index)=>{
    const seed=index*997;
    const bins=Array.from({length:10},()=>[]);
    const luminous=[];
    for(let y=0;y<resolution;y++)for(let x=0;x<resolution;x++){
      const value=noise(x,y,seed);
      if(value%12<4)continue;
      const turf=face.material==="grass"||face.material==="side"&&y<18+noise(Math.floor(x/4),0,seed)%9;
      const jitterX=.18+((value>>>9)&31)/50;
      const jitterY=.18+((value>>>15)&31)/50;
      const group=(turf?0:5)+(value>>>22)%5;
      const point=[(x+jitterX)/resolution,(y+jitterY)/resolution,((value>>>4)&7)/7];
      bins[group].push(point);
      if(noise(x,y,seed+311)%101<(turf?5:3))luminous.push(point);
    }
    return {...face,bins,luminous};
  });
  function glowSprite(tint){
    const canvas=document.createElement("canvas");
    canvas.width=canvas.height=24;
    const brush=canvas.getContext("2d");
    const glow=brush.createRadialGradient(12,12,0,12,12,12);
    glow.addColorStop(0,"#fffbe8");
    glow.addColorStop(.19,tint);
    glow.addColorStop(.47,tint+"65");
    glow.addColorStop(1,tint+"00");
    brush.fillStyle=glow;
    brush.fillRect(0,0,24,24);
    return canvas;
  }
  const glows={grass:glowSprite("#b9f488"),soil:glowSprite("#ffd39a")};
  const reduced=matchMedia("(prefers-reduced-motion: reduce)");
  const elevation=.42, vertical=Math.sin(elevation), horizontal=Math.cos(elevation);
  let frame=0;
  let lastDraw=-Infinity;

  function paint({canvas,context},angle){
    const {width,height}=canvas;
    if(!width||!height)return;
    const c=Math.cos(angle), s=Math.sin(angle);
    const scale=Math.min(width,height)*.235;
    const project=([x,y,z])=>[(x*c-z*s)*scale,((x*s+z*c)*vertical-y*horizontal)*scale];
    const depth=([x,y,z])=>(x*s+z*c)*horizontal+y*vertical;
    const light=([x,y,z])=>Math.max(0,-.34*(x*c-z*s)+.76*y+.48*(x*s+z*c));
    context.clearRect(0,0,width,height);
    const lightMode=document.documentElement.dataset.theme==="light";
    const palette=lightMode?daylight:dusk;
    const colors=[...palette.grass,...palette.soil];
    const small=scale<65;
    const radius=Math.min(1.65,Math.max(.38,scale/resolution*(small?.88:.56)));
    for(const face of faces){
      const facing=depth(face.normal);
      if(facing<=.035)continue;
      const [x,y]=project(face.origin), [ux,uy]=project(face.u), [vx,vy]=project(face.v);
      const centerX=width/2+x,centerY=height/2+y;
      const lightness=light(face.normal);
      const alpha=(.48+lightness*.43)*Math.min(1,facing*3.4);
      const glowRadius=Math.max(2.2,Math.min(5.4,scale*.023));
      context.globalAlpha=(lightMode?.44:.83)*Math.min(1,facing*3.4);
      for(let i=0;i<face.luminous.length;i+=small?3:1){
        const [u,v,variation]=face.luminous[i];
        const rx=centerX+u*ux+v*vx, ry=centerY+u*uy+v*vy;
        const r=glowRadius*(.74+variation*.4);
        const sprite=face.material==="grass"||face.material==="side"&&v<.23?glows.grass:glows.soil;
        context.drawImage(sprite,rx-r,ry-r,r*2,r*2);
      }
      for(let i=0;i<face.bins.length;i++){
        context.fillStyle=colors[i];
        context.globalAlpha=alpha;
        context.beginPath();
        const dots=face.bins[i];
        for(let j=0;j<dots.length;j+=small?3:1){
          const [u,v,variation]=dots[j], rx=centerX+u*ux+v*vx, ry=centerY+u*uy+v*vy;
          const r=radius*(.53+variation*.52);
          context.moveTo(rx+r,ry);
          context.arc(rx,ry,r,0,2*Math.PI);
        }
        context.fill();
      }
    }
    context.globalAlpha=1;
  }

  function schedule(){
    if(!frame&&!document.hidden&&surfaces.some(surface=>surface.visible)){
      frame=requestAnimationFrame(now=>{
        frame=0;
        if(reduced.matches||now-lastDraw>=30){
          lastDraw=now;
          for(const surface of surfaces)if(surface.visible)paint(surface,reduced.matches?.66:.66+now*.00017);
        }
        if(!reduced.matches)schedule();
      });
    }
  }
  const resize=new ResizeObserver(entries=>{
    for(const {target,contentRect:{width,height}} of entries){
      const dpr=Math.min(2,devicePixelRatio||1);
      target.width=Math.round(width*dpr);
      target.height=Math.round(height*dpr);
    }
    schedule();
  });
  const visibility=new IntersectionObserver(entries=>{
    for(const entry of entries)surfaces.find(surface=>surface.canvas===entry.target).visible=entry.isIntersecting;
    schedule();
  });
  for(const {canvas} of surfaces){
    resize.observe(canvas);
    visibility.observe(canvas);
  }
  new MutationObserver(schedule).observe(document.documentElement,{attributes:true,attributeFilter:["data-theme"]});
  document.addEventListener("visibilitychange",schedule);
  reduced.addEventListener("change",schedule);
})();
