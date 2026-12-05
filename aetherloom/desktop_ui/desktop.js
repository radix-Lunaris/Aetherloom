"use strict";
const el=id=>document.getElementById(id);
let state={},page="home",category="mods",localFiles=[],timer,refreshing=false,last=new Map();
const bodyOf=form=>Object.fromEntries(new FormData(form));
function node(tag,text,cls){const item=document.createElement(tag);if(text!=null)item.textContent=text;if(cls)item.className=cls;return item;}
function button(text,fn){const item=node("button",text);item.type="button";item.onclick=fn;return item;}
function toast(text){clearTimeout(timer);el("toast").textContent=text;el("toast").hidden=false;timer=setTimeout(()=>el("toast").hidden=true,4500);}
async function call(action,payload={}){
 const result=await window.pywebview.api.invoke(action,payload);
 if(result.error){toast(result.error);return;}
 return result.value;
}
function patch(key,value,render){
 const signature=JSON.stringify(value);
 if(last.get(key)!==signature){last.set(key,signature);render();}
}
function formValues(form,values){for(const [key,value]of Object.entries(values)){const field=form.elements[key];if(field)field.value=value??"";}}
function options(select,records,selected,blank){
 select.replaceChildren();
 if(blank)select.add(new Option(blank,""));
 records.forEach(([value,label])=>select.add(new Option(label,value)));
 select.value=selected;
}
function theme(value){document.documentElement.dataset.theme=value==="system"||!value?(matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"):value;}
matchMedia("(prefers-color-scheme: dark)").addEventListener("change",()=>theme(state.settings?.theme));
function show(pageId){
 page=pageId;document.querySelectorAll(".page").forEach(p=>p.hidden=p.id!==page);
 document.querySelectorAll("nav [data-page]").forEach(b=>{if(b.dataset.page===page)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");});
 if(page==="instance")files();
 if(page==="accounts")for(const [id,role] of Object.entries(state.roles||{}))if(role.skin&&!state.faces[role.skin])call("face",{id});
 if(page==="rooms")refreshRooms();
}
function refreshRooms(){
 if(refreshing||!state.user)return;
 refreshing=true;
 call("refresh").finally(()=>refreshing=false);
}
function drawRoles(){
 const container=el("roles");container.replaceChildren();
 for(const [id,role] of Object.entries(state.roles)){
  const row=node("div",null,"row"),face=node("span",role.name.slice(0,1).toUpperCase(),"account-face");
  const image=node("img");image.alt="";image.src=state.faces[role.skin]||"avatar-grass.png";face.replaceChildren(image);
  row.append(face,node("strong",role.name+(id===state.role?" · 当前角色":"")+(role.skin?" · LittleSkin":"")),
   button("选择",()=>call("role",{mode:"select",id})),button("编辑",()=>formValues(el("roles-form"),{id,name:role.name,uuid:id})),
   button("复制 UUID",()=>navigator.clipboard.writeText(id).then(()=>toast("UUID 已复制")).catch(()=>toast(id))),
   button("删除",()=>{if(confirm("删除此离线角色？"))call("role",{mode:"delete",id});}));container.append(row);
 }
}
function drawRooms(){
 const target=el("room-list");target.replaceChildren();
 if(!state.user){target.append(button("登录软件账号",openLogin));return;}
 for(const room of state.rooms){
  const card=node("article",null,"room-card"),row=node("div",null,"room-actions");
  const binding=state.bindings[room.id], bound=Boolean(binding), selected=room.id===state.room;
  card.classList.toggle("selected",selected);
  const head=node("div",null,"room-header"), badges=node("div",null,"room-badges");
  const status=room.state==="ready"&&room.playing?"playing":room.state;
  const labels={idle:"空闲",preparing:"准备中",ready:"可加入",playing:"游戏中",uploading:"上传中",recovery_required:"等待恢复"};
  const indicator=node("span",labels[status]||"状态未知","room-badge "+(labels[status]?status:"idle"));
  const host=node("span","当前 Host："+(status==="idle"||status==="recovery_required"?"—":room.host||"—"),"room-host");
  badges.append(indicator,host);
  head.append(node("h2",room.name||room.id),badges);
  card.append(head);
  let environment=room.environment;
  try {
   const info=JSON.parse(environment);
   if(info?.minecraft){
    const loader={neoforge:"NeoForge",forge:"Forge",fabric:"Fabric",quilt:"Quilt",vanilla:"原版"};
    environment=["Minecraft "+info.minecraft,loader[info.loader]||info.loader,info.loader_version].filter(Boolean).join(" · ");
   }
  } catch { /* Older room environments already contain display text. */ }
  card.append(node("p",(environment||"未设置游戏环境")+" · 所有者 "+(room.owner||"—"),"room-meta"));
  if(binding){
   card.append(node("p","本机 "+[binding.version,binding.name].filter(Boolean).join(" · "),"room-meta"));
   if(binding.world)card.append(node("p","存档 "+binding.world,"room-meta room-directory"));
  }
  if(status==="recovery_required")card.append(node("p","上一任 Host 已断开，可按云端副本恢复","room-meta"));
  row.append(button(selected?"已选中":"设为当前房间",()=>call("select_room",{room:room.id})),
             button(bound?"重新绑定目录":"绑定当前实例",()=>call("bind",{room:room.id})));
  if(bound){
   row.prepend(button("在线启动",()=>online(room.id)),button("下载首份副本",()=>call("download",{room:room.id})),
    button("离线恢复检查",()=>{if(confirm("创建独立副本进行离线检查并提交恢复候选？"))call("recovery",{room:room.id,inspection:true});}));
  }
  row.append(button("成员",async()=>{
   const people=await call("room_admin",{room:room.id,action:"members"});
   if(people)alert(people.map(member=>member.actor+" · "+member.role).join("\n")||"暂无成员");
  }));
  if(room.can_manage){
   row.append(button("改名",async()=>{const name=prompt("房间名称",room.name);if(name){await call("room_admin",{room:room.id,action:"rename",name});refreshRooms();}}),
    button("恢复审批",async()=>{const candidates=await call("room_admin",{room:room.id,action:"recoveries"});if(!candidates?.length){toast("暂无恢复候选");return;}
    const candidate=prompt("选择候选 ID\n"+candidates.map(item=>item.id).join("\n"));if(candidates.some(item=>item.id===candidate)&&confirm("用候选生成新的权威存档版本？"))await call("room_admin",{room:room.id,action:"approve",candidate});}),
    button("删除",async()=>{if(confirm("删除共享房间 "+room.name+"？")){await call("room_admin",{room:room.id,action:"delete"});refreshRooms();}}));
  }
  card.append(row);target.append(card);
 }
 if(!state.rooms.length)target.append(node("p","暂无共享房间。可从下方发布本地世界。","room-meta"));
}
async function online(id){
 const room=state.rooms.find(item=>item.id===id);
 const recover=room?.state==="recovery_required";
 if(recover&&!confirm("上一位 Host 未完成上传。使用最近权威版本接管？"))return;
 const restart=recover&&confirm("归档本机未提交副本后同步云端版本？");
 const previous=state.bound_identity[id]?.replaceAll("-","");
 const identity_confirmed=Boolean(previous&&previous!==state.role&&confirm("房间上次使用不同的游戏 UUID。继续会使用当前角色，背包也按当前角色读取。继续？"));
 if(previous&&previous!==state.role&&!identity_confirmed)return;
 await call("online",{room:id,recover,restart,identity_confirmed});
}
function bytes(n=0){const units=["B","KiB","MiB","GiB"];let i=0;while(n>=1024&&i<3){n/=1024;i++;}return n.toFixed(i?1:0)+" "+units[i];}
function drawNetwork(){
 const net=state.network, target=el("network-content");
 const {phase,metrics,nat,peers}=net, counts=metrics.path_bytes||{};
 const labels={created:"准备启动",preflight:"核验环境",claiming:"申请托管",syncing:"同步世界",connecting:"建立连接",loading:"加载世界",ready:"等待玩家",active:"游戏中",saving:"正在保存",uploading:"上传存档",inspection:"离线检查",failed:"失败",complete:"完成",ended:"已结束"};
 const active=new Set(peers.flatMap(peer=>peer.paths));
 const summary=node("section",null,"network-card"), grid=node("dl",null,"network-grid");
 const field=(label,value,css)=>{
  const cell=node("dd");
  if(Array.isArray(value))cell.append(...value);
  else cell.append(node("span",value??"—",css));
  grid.append(node("dt",label),cell);
 };
 const pathBadges=[["relay","中继"],["direct","P2P 直连"]]
  .filter(([path])=>active.has(path)).map(([path,label])=>node("span",label,"chip "+path));
 const latency=(key)=>{
  const values=peers.map(peer=>peer[key]).filter(Number.isFinite);
  return values.length?values.map(ms=>Math.round(ms)+" ms").join(" / "):"—";
 };
 const room=state.rooms.find(item=>item.id===(phase.room||state.room));
 const trade=(direction)=>bytes(metrics["bytes_"+direction])+"（中继 "+bytes(counts.relay?.[direction])+" / 直连 "+bytes(counts.direct?.[direction])+"）";
 field("状态",labels[phase.phase]||"未启动");
 field("身份",({Host:"主机 Host",Player:"玩家 Player"})[phase.role]||phase.role);
 field("通路",pathBadges.length?pathBadges:peers.length?"正在建立通路":"未连接");
 field("网络类型",nat.nat||"未测量",nat.subtype==="cone"?"chip good":nat.subtype?.startsWith("sym")?"chip relay":null);
 field("入站可达",nat.inbound||"未测量",["eif","adf","adf_or_eif"].includes(nat.filtering)?"chip good":nat.filtering==="apdf"?"chip relay":null);
 field("打洞进度",phase.mode==="RELAY"?"仅中继":net.targets?"已打通 "+net.direct+"/"+net.targets+" 个对端":"无打洞目标");
 field("房间",room?.name||phase.room);
 field("房间内在线",net.presence==null?"—":net.presence+" 人");
 field("已加入世界",phase.world_players??"—");
 field("本地连接",metrics.local_links??"—");
 field("中转延迟",latency("relay_rtt_ms"));
 field("对端延迟",latency("direct_rtt_ms"));
 field("实时速度","↑ "+bytes(metrics.speed_up)+"/s　↓ "+bytes(metrics.speed_down)+"/s");
 field("累计流量","↑ "+trade("up")+"　↓ "+trade("down"));
 field("公网映射",nat.public);
 summary.append(node("h2","运行状态"),grid);
 const connections=node("section",null,"network-card network-peer-list");
 connections.append(node("h2","对端连接"));
 if(!peers.length)connections.append(node("p","暂无活动连接","room-meta"));
 for(const peer of peers){
  const row=node("div",null,"row");row.append(node("strong",peer.name));
  for(const path of peer.paths){
   const rtt=peer[path+"_rtt_ms"];
   row.append(node("span",(path==="relay"?"中继":"P2P 直连")+(rtt==null?"":" · "+Math.round(rtt)+" ms"),"chip "+path));
  }
  if(peer.direct_endpoint||peer.stage)row.append(node("span",[peer.direct_endpoint,peer.stage].filter(Boolean).join(" · "),"room-meta"));
  connections.append(row);
 }
 target.replaceChildren(summary,connections);
}
function openLogin(){
 const form=el("login-form");form.elements.url.value=state.settings.url;el("login").showModal();form.elements.username.focus();
}
function draw(){
 patch("account",state.user,()=>{
  const user=state.user, account=el("account");
  if(user){const face=node("span",(user.nickname||user.name||"?")[0].toUpperCase(),"account-face");if(["grass","bee","fox","slime","ore","pumpkin"].includes(user.avatar)){const image=node("img");image.alt="";image.src="avatar-"+user.avatar+".png";face.replaceChildren(image);}
  account.replaceChildren(face,document.createTextNode(user.nickname||user.name));}
  else account.textContent="登录 Aetherloom";
  el("account-actions").replaceChildren(...(user?[button("用户中心 ↗",()=>call("center")),button("退出登录",()=>call("logout")),button("切换账号",async()=>{await call("logout");const next=await window.pywebview.api.snapshot();if(!next.user)openLogin();})]:[button("登录",openLogin)]));
 });
 patch("roles",[state.roles,state.role,state.faces],drawRoles);
 patch("versions",[state.versions,state.version,state.root,state.roots,state.instance_icons],()=>{
  options(el("quick-version"),state.versions.map(v=>[v.id,v.id]),state.version,"选择游戏实例");
  options(el("game-root"),state.roots.map(v=>[v,v]),state.root,"选择根目录");
  el("version-list").replaceChildren(...state.versions.map(v=>{const row=node("div",null,"row"),icon=node("img");icon.alt="";icon.width=32;icon.height=32;const preset=state.instance_icons[v.id];icon.src="avatar-"+(["grass","ore","pumpkin"].includes(preset)?preset:"grass")+".png";row.append(icon,node("strong",v.id),node("span",[v.minecraft,v.loader,v.loader_version].filter(Boolean).join(" · ")),button(v.id===state.version?"已选择":"选择",()=>call("version",{version:v.id})));return row;}));
  el("instance-name").textContent=state.version||"尚未选择实例";
 });
 patch("rooms",[state.rooms,state.bindings,state.room,state.user],drawRooms);
 const room=state.user&&state.bound.includes(state.room)&&state.rooms.find(r=>r.id===state.room);
 el("quick-room").textContent=(room?(room.name||room.id):"未绑定")+" ▸";el("quick-room").classList.toggle("unbound",!room);
 el("status").textContent=state.network.phase.message&&state.busy?state.network.phase.message:state.message;
 el("progress").hidden=state.progress.percent==null;el("progress").value=state.progress.percent||0;
 document.querySelector('[data-action=offline]').disabled=state.busy;
 document.querySelector('[data-action=online]').disabled=state.busy||!room;
 patch("settings",[state.settings,state.version,state.root],()=>{
  const form=el("settings-form"),mem=form.elements.memory;
  mem.max=Math.max(512,Math.min(65536,state.physical_memory));
  formValues(form,{...state.settings,theme:state.settings.theme||"system",java_mode:state.settings.java_mode||"auto",isolation:state.settings.isolation||"auto",icon:state.settings.icon||"grass",log_level:state.settings.log_level||"INFO",fullscreen:state.settings.fullscreen||"0"});
  el("memory-value").textContent=mem.value+" MiB";el("java-path").textContent=state.settings.java||"";
  const preset=state.settings.host_presets||{},host=el("host-form");
  formValues(host,{...preset,gamemode:({生存:"survival",创造:"creative",冒险:"adventure",旁观:"spectator"})[preset.mode]||"survival"});host.elements.pvp.checked=preset.pvp!=="禁止";host.elements.commands.checked=Boolean(preset.cheats);
  theme(state.settings.theme);
 });
 el("identity").textContent=(state.roles[state.role]?.name||"未选离线玩家")+" · "+(state.role||"—");
 patch("network",state.network,drawNetwork);
 patch("logs",state.logs,()=>el("log-lines").textContent=state.logs.join("\n"));
}
async function files(){
 localFiles=await call("files",{category})||[];renderFiles();
}
function renderFiles(){
 const filter=el("file-search").value.toLowerCase();
 el("files").replaceChildren(...localFiles.filter(x=>x.name.toLowerCase().includes(filter)).map(file=>{
  const row=node("div",null,"row");row.append(node("strong",file.title||file.name),node("span",[file.id,file.version,bytes(file.bytes)].filter(Boolean).join(" · ")));
  if(category==="mods")row.append(button(file.disabled?"启用":"停用",async()=>{await call("file_action",{category,mode:"toggle",name:file.name});files();}));
  if(category==="mods"&&/\.jar(?:\.disabled)?$/.test(file.name))row.append(button("检查更新",async()=>{
   const status=await call("mod_update",{name:file.name});
   if(!status)return;
   if(status.status==="update"&&confirm("下载匹配当前实例的版本 "+status.version+"？"))await call("mod_update",{name:file.name,install:true});
   if(status.status==="current")toast("已是匹配当前实例的最新版");
   if(status.status==="unlisted")toast("Modrinth 没有该文件的匹配版本");
  }));
  return row;
 }));
}
async function worldList(){
 const worlds=await call("worlds")||[];
 el("world-list").replaceChildren(...worlds.map(world=>{
  const row=node("div",null,"row");row.append(node("strong",world.world_name),node("span",world.game_version||world.error||""));
  if(world.icon){const cover=node("img");cover.alt="";cover.width=42;cover.height=42;cover.src=world.icon;row.prepend(cover);}
  if(state.user)row.append(button("发布",()=>{const name=prompt("共享房间名称",world.world_name);if(name)call("publish",{name,world:world.folder,confirmed:confirm("确认存档和当前离线角色匹配？")});}));
  row.append(button("区块清理",()=>{const threshold=prompt("区块 InhabitedTime 阈值","0");if(threshold!==null)call("prune",{world:world.folder,threshold,copy:confirm("生成清理副本？选择取消可仅预览。")});}));return row;
 }));
}
document.querySelectorAll("[data-page]").forEach(b=>b.onclick=()=>show(b.dataset.page));
document.querySelectorAll("[data-action]").forEach(b=>b.onclick=()=>b.dataset.action==="online"?online(state.room):call(b.dataset.action));
document.querySelectorAll("[data-category]").forEach(b=>b.onclick=()=>{category=b.dataset.category;files();});
el("file-search").oninput=renderFiles;
el("file-add").onclick=async()=>{await call("file_action",{category,mode:"add"});files();};
el("file-open").onclick=()=>call("file_action",{category,mode:"open"});
el("find-worlds").onclick=worldList;
el("quick-version").onchange=e=>e.target.value&&call("version",{version:e.target.value});
el("game-root").onchange=e=>e.target.value&&call("select_root",{root:e.target.value});
el("account-menu").onmouseenter=()=>el("account-menu").open=true;
el("account-menu").onmouseleave=()=>{if(!el("account-menu").matches(":focus-within"))el("account-menu").open=false;};
el("login-cancel").onclick=()=>el("login").close();
el("login-form").onsubmit=e=>{e.preventDefault();const body=bodyOf(e.target);e.target.elements.password.value="";el("login").close();call("login",body);};
el("roles-form").onsubmit=e=>{e.preventDefault();call("role",bodyOf(e.target));e.target.reset();};
el("skin-form").onsubmit=async e=>{
 e.preventDefault();
 const body=bodyOf(e.target);e.target.elements.password.value="";
 const result=await call("skin",body);
 if(result?.requires_role){
  const role=prompt("此账号包含多个角色，请输入要绑定的角色名：\n"+result.roles.map(row=>row.name+" · "+row.id).join("\n"),result.roles[0]?.name||"");
  if(role)await call("skin",{role});
 }
};
el("unlink").onclick=()=>call("skin",{unlink:true});
el("settings-form").onsubmit=e=>{e.preventDefault();call("settings",bodyOf(e.target));};
el("settings-form").elements.memory.oninput=e=>el("memory-value").textContent=e.target.value+" MiB";
el("host-form").onsubmit=e=>{e.preventDefault();const f=e.target.elements;call("settings",{host_presets:{...bodyOf(e.target),mode:({survival:"生存",creative:"创造",adventure:"冒险",spectator:"旁观"})[f.gamemode.value],pvp:f.pvp.checked?"允许":"禁止",cheats:f.commands.checked,official_auth:false}});};
window.addEventListener("pywebviewready",async()=>{
 async function tick(){try{state=await window.pywebview.api.snapshot();draw();document.documentElement.dataset.ready="true";}catch(e){toast(e.message);}setTimeout(tick,500);}
 tick();setInterval(refreshRooms,5000);
});
