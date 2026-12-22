"use strict";
const el=id=>document.getElementById(id);
const {t,banNotice}=window.AetherloomI18n;
let state={},page="home",category="mods",localFiles=[],timer,refreshing=false,last=new Map(),worldScanKey="";
const bodyOf=form=>Object.fromEntries(new FormData(form));
function node(tag,text,cls){const item=document.createElement(tag);if(text!=null)item.textContent=text;if(cls)item.className=cls;return item;}
function button(text,fn){const item=node("button",text);item.type="button";item.onclick=fn;return item;}
function toast(text){clearTimeout(timer);el("toast").textContent=t(text);el("toast").hidden=false;timer=setTimeout(()=>el("toast").hidden=true,4500);}
async function call(action,payload={}){
 const result=await window.pywebview.api.invoke(action,payload);
 if(result.error){if(String(result.error).includes("VERSION_MISMATCH"))Loom.checkGate(true).catch(()=>toast(result.error));else toast(result.error);return;}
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
 if(page==="settings")el("scan-java").click();
}
function refreshRooms(){
 if(refreshing||!state.user)return;
 refreshing=true;
 call("refresh").finally(()=>refreshing=false);
}
const icons = {vanilla:"原版",grass:"草方块",ore:"矿石",pumpkin:"南瓜",bee:"蜜蜂",fox:"狐狸",slime:"史莱姆",
 forge:"Forge 铁砧",neoforge:"NeoForge 狐狸",fabric:"Fabric",quilt:"Quilt"};
function iconImage(key,custom=""){
 const image=node("img");image.alt="";image.width=32;image.height=32;
 const fallback=key==="vanilla"?"avatar-pickaxe.png":
  ["forge","neoforge","fabric","quilt"].includes(key)?"loader-"+key+".png":"instance-"+key+".png";
 image.src=custom||fallback;
 return image;
}
function instanceIcon(version,override){
 const key=Object.hasOwn(icons,override)?override:(version?.auto_icon||version?.loader);
 return Object.hasOwn(icons,key)?key:"grass";
}
function selectable(row,selected,select){
 row.classList.add("selectable-row");row.classList.toggle("selected",selected);
 row.tabIndex=0;row.setAttribute("aria-current",String(selected));
 row.onclick=event=>{if(!event.target.closest("button,a,input,select"))select();};
 row.onkeydown=event=>{if(event.target===row&&(event.key==="Enter"||event.key===" ")){event.preventDefault();select();}};
}
const roleNames={owner:"房主",admin:"实例管理员",member:"成员",server:"服务器管理"};
async function memberDialog(room){
 const people=await call("room_admin",{room:room.id,action:"members"});
 if(!people)return;
 el("member-title").textContent=room.name||room.id;
 el("member-count").textContent=new Intl.NumberFormat(document.documentElement.lang).format(people.length);
 const list=el("member-list");list.replaceChildren();
 const role=room.membership_role;
 const manager=role==="owner"||role==="server";
 for(const person of people){
  const row=node("div",null,"member-card"), controls=node("div",null,"member-controls");
  const avatar=node("span",(person.nickname||person.actor)[0].toUpperCase(),"account-face");
  avatar.replaceChildren(window.accountPortraits.image(person.avatar));
  const identity=node("div",null,"member-identity");
  identity.append(node("strong",person.nickname||person.actor));
  if(person.nickname&&person.nickname!==person.actor)identity.append(node("small",person.actor));
  row.append(avatar,identity,node("span",t(roleNames[person.role])||person.role,"chip"),controls);
  const self=person.actor===state.user.name;
  async function change(next){
   const result=await call("room_admin",{room:room.id,action:"member",username:person.actor,role:next});
   if(result){refreshRooms();if(self&&next==="remove")el("room-members").close();else await memberDialog(room);}
  }
  if(manager&&person.role!=="owner"){
   const select=node("select");options(select,[["member",t("成员")],["admin",t("实例管理员")]],person.role);
   select.setAttribute("aria-label",person.actor+t("权限组"));select.onchange=()=>change(select.value);controls.append(select);
   controls.append(button(t("转让房主"),async()=>{
    if(confirm(t("转让房主给 ")+person.actor+"？")&&await call("room_admin",{room:room.id,action:"transfer",username:person.actor})){
     el("room-members").close();refreshRooms();
    }
   }));
  }
  if(person.role!=="owner"&&(self||manager||(role==="admin"&&person.role==="member"))){
   const remove=button(self?t("退出房间"):t("移出房间"),()=>{if(confirm((self?t("退出房间"):t("移出 ")+person.actor)+"?"))change("remove");});
   remove.classList.add("danger-action");
   controls.append(remove);
  }
  list.append(row);
 }
 if(!el("room-members").open)el("room-members").showModal();
}
function drawRoles(){
 const container=el("roles");container.replaceChildren();
 for(const [id,role] of Object.entries(state.roles)){
  const row=node("div",null,"row"),face=node("span",role.name.slice(0,1).toUpperCase(),"account-face");
  const image=node("img");image.alt="";image.src=state.faces[role.skin]||"instance-grass.png";face.replaceChildren(image);
  selectable(row,id===state.role,()=>call("role",{mode:"select",id}));
  row.append(face,node("strong",role.name+(id===state.role?t(" · 当前角色"):"")+(role.skin?" · LittleSkin":"")),
   button(t("选择"),()=>call("role",{mode:"select",id})),button(t("编辑"),()=>editRole(id,role)),
   button(t("复制 UUID"),()=>navigator.clipboard.writeText(id).then(()=>toast(t("UUID 已复制"))).catch(()=>toast(id))),
   button(t("删除"),()=>{if(confirm(t("删除此离线角色？")))call("role",{mode:"delete",id});}));container.append(row);
 }
}
function drawRooms(){
 const target=el("room-list");target.replaceChildren();
 if(!state.user){target.append(button(t("登录软件账号"),openLogin));return;}
 for(const room of state.rooms){
  if(room.preremove_until)continue;
  const card=node("article",null,"room-card"),row=node("div",null,"room-actions");
  const binding=state.bindings[room.id], bound=Boolean(binding&&binding.root===state.root&&binding.version===state.version), selected=room.id===state.room;
  selectable(card,selected,()=>room.membership_role&&call("select_room",{room:room.id}));
  const head=node("div",null,"room-header"), badges=node("div",null,"room-badges");
  const status=room.state==="ready"&&room.playing?"playing":room.state;
  const labels={idle:t("空闲"),preparing:t("准备中"),ready:t("可加入"),playing:t("游戏中"),uploading:t("上传中"),recovery_required:t("等待恢复")};
  const indicator=node("span",labels[status]||t("状态未知"),"room-badge "+(labels[status]?status:"idle"));
  const host=node("span",t("当前 Host：")+(status==="idle"||status==="recovery_required"?"—":room.host||"—"),"room-host");
  badges.append(indicator,host);
  head.append(node("h2",room.name||room.id),badges);
  card.append(head);
  let environment=room.environment;
  try {
   const info=JSON.parse(environment);
   if(info?.minecraft){
    const loader={neoforge:"NeoForge",forge:"Forge",fabric:"Fabric",quilt:"Quilt",vanilla:t("原版")};
    environment=["Minecraft "+info.minecraft,loader[info.loader]||info.loader,info.loader_version].filter(Boolean).join(" · ");
   }
  } catch { /* Older room environments already contain display text. */ }
  card.append(node("p",(environment||t("未设置游戏环境"))+t(" · 所有者 ")+(room.owner||"—"),"room-meta"));
  const storedSource=String(room.instance_name||binding?.instance_name||"").trim();
  const placeholderSource=/^(new|\.minecraft|minecraft|versions)$/i.test(storedSource);
  const sourceName=(!placeholderSource&&storedSource)||binding?.version||t("未记录");
  card.append(node("p",t("源：")+sourceName,"room-meta room-source"));
  if(bound)card.append(node("p",t("本机 ")+[binding.version,binding.name].filter(Boolean).join(" · "),"room-meta"));
  Loom.roomCard(room,card,head,row,bound,selected);
  target.append(card);
 }
 if(!state.rooms.length)target.append(node("p",t("暂无共享房间。可从下方发布本地世界。"),"room-meta"));
}
let confirmingOnline=false;
function confirmOnlineStart(room, reservation){
 const dialog=el("online-confirm"), start=el("online-confirm-start"), cancel=el("online-confirm-cancel");
 const progress=el("online-countdown"), duration=progress.max, note=el("online-confirm-note");
 el("online-confirm-title").textContent=Loom.tr("确认在线启动当前世界？|Start this world?|このワールドを起動しますか？");
 el("online-confirm-world").textContent=room.name||room.id;
 note.textContent=t("正在确认 Host 名额…");
 start.textContent=t("确认启动");
 start.disabled=true;
 const digit=el("orbit-digit"), arc=el("orbit-remaining"), hand=dialog.querySelector(".orbit-hand");
 const reduced=matchMedia("(prefers-reduced-motion: reduce)").matches;
 const orbit=dialog.querySelector(".launch-orbit");
 let disk;
 function paint(remaining){
  const elapsed=1-Math.min(1,Math.max(0,remaining/duration));
  if(disk){
   try{disk(elapsed);}
   catch{disk=null;orbit.classList.remove("has-disk");}
  }
  arc.setAttribute("stroke-dashoffset",100*elapsed);
  hand.setAttribute("transform","rotate("+(-360*elapsed)+")");
 }
 digit.textContent="";
 progress.removeAttribute("value");
 paint(0);
 return new Promise(resolve=>{
  let timer, frame, finished=false;
  function finish(accepted){
   if(finished)return;
   finished=true;
   clearTimeout(timer);
   cancelAnimationFrame(frame);
   dialog.close();
   resolve(accepted);
  }
  start.onclick=()=>finish(true);
  cancel.onclick=()=>finish(false);
  dialog.oncancel=event=>{event.preventDefault();finish(false);};
  dialog.showModal();
  try{
   disk=createLaunchDisk(orbit.querySelector("canvas"));
   if(disk)disk(0);
  }catch{disk=null;}
  orbit.classList.toggle("has-disk",Boolean(disk));
  reservation.then(ticket=>{
   if(finished)return;
   if(!ticket){finish(false);return;}
   const deadline=performance.now()+duration;
   note.textContent=t("倒计时结束后自动启动，可随时取消。");
   if(ticket.wait){
    el("online-confirm-title").textContent=Loom.tr("就绪后自动加入？|Join when ready?|準備完了後に参加しますか？");
    note.textContent=ticket.host+" · "+Loom.tr("正在开服，倒计时结束后仅等待本次开服。|Preparing. Auto-join applies to this session only.|準備中。今回のみ自動参加します。");
   }
   start.disabled=false;
   function animate(){
    const remaining=deadline-performance.now();
    paint(remaining);
    if(!finished&&dialog.open&&remaining>0)frame=requestAnimationFrame(animate);
   }
   if(!reduced)animate();
   function update(){
    if(!dialog.open){finish(false);return;}
    const remaining=Math.max(0,deadline-performance.now());
    progress.value=remaining;
    if(!remaining){finish(true);return;}
    const seconds=String(Math.ceil(remaining/1000));
    if(digit.textContent!==seconds){
     digit.textContent=seconds;
     if(reduced)paint(Number(seconds)*1000);
     else digit.animate([{opacity:.65,transform:"translateY(3px) scale(.94)"},{opacity:1,transform:"none"}],
                        {duration:200,easing:"ease-out"});
     start.textContent=(ticket.wait?Loom.tr("确认等待（{seconds}s）|Wait ({seconds}s)|待機（{seconds}s）"):t("确认启动（{seconds}s）")).replace("{seconds}",seconds);
    }
    timer=setTimeout(update,Math.min(50,remaining));
   }
   update();
  },()=>finish(false));
 });
}
async function online(id,expected=null){
 if(confirmingOnline)return;
 const room=state.rooms?.find(item=>item.id===id);
 if(!room){toast(t("请先选择共享房间"));return;}
 const user=state.user?.name;
 confirmingOnline=true;
 const reservation=expected?Promise.resolve({join_only:true,expected_epoch:expected.epoch}):call("reserve_online",{room:id});
 let launched=false;
 try{
  const accepted=expected||await confirmOnlineStart(room,reservation);
  const ticket=await reservation;
  if(!accepted||!ticket||user!==state.user?.name)return;
  if(ticket.wait){Loom.wait(room,ticket);return;}
  if(ticket.recover&&!confirm(t("上一位 Host 未完成上传。使用最近权威版本接管？")))return;
  const needsRestart=!ticket.join_only&&state.pending_rooms?.includes(id);
  const restart=needsRestart&&confirm(t("本机有未提交的托管进度。继续将用云端版本覆盖它，无法撤销。确定继续？取消后可先做离线恢复检查。"));
  if(needsRestart&&!restart)return;
  const binding=state.bindings[id];
  const previous=binding?.root===state.root&&binding?.version===state.version?state.bound_identity[id]?.replaceAll("-",""):null;
  const identity_confirmed=Boolean(previous&&previous!==state.role&&confirm(t("房间上次使用不同的游戏 UUID。继续会使用当前角色，背包也按当前角色读取。继续？")));
  if(previous&&previous!==state.role&&!identity_confirmed)return;
  launched=Boolean((await call("online",{room:id,...ticket,restart,identity_confirmed}))?.started);
 }catch(error){
  toast(error.message||String(error));
 }finally{
  try{
   const ticket=await reservation.catch(()=>null);
   if(!launched&&ticket?.reservation)await call("release_online",{room:id,reservation:ticket.reservation});
  }finally{
   confirmingOnline=false;
  }
 }
}
function bytes(n=0){const units=["B","KiB","MiB","GiB"];let i=0;while(n>=1024&&i<3){n/=1024;i++;}return n.toFixed(i?1:0)+" "+units[i];}
function drawNetwork(){
 const net=state.network||{}, target=el("network-content");
 const phase=net.phase&&typeof net.phase==="object"?net.phase:{},
       metrics=net.metrics&&typeof net.metrics==="object"?net.metrics:{},
       nat=net.nat&&typeof net.nat==="object"?net.nat:{},
       peers=Array.isArray(net.peers)?net.peers.filter(peer=>peer&&typeof peer==="object")
        .map(peer=>({...peer,paths:Array.isArray(peer.paths)?peer.paths.filter(path=>path==="relay"||path==="direct"):[]})):[],
       counts=metrics.path_bytes&&typeof metrics.path_bytes==="object"?metrics.path_bytes:{};
 const labels={created:t("准备启动"),preflight:t("核验环境"),claiming:t("申请托管"),syncing:t("同步世界"),connecting:t("建立连接"),loading:t("加载世界"),ready:t("等待玩家"),active:t("游戏中"),saving:t("正在保存"),uploading:t("上传存档"),inspection:t("离线检查"),failed:t("失败"),complete:t("完成"),ended:t("已结束")};
 const active=new Set(peers.flatMap(peer=>peer.paths));
 const summary=node("section",null,"network-card"), grid=node("dl",null,"network-grid");
 const field=(label,value,css)=>{
  const cell=node("dd");
  if(Array.isArray(value))cell.append(...value);
  else cell.append(node("span",value??"—",css));
  grid.append(node("dt",label),cell);
 };
 const pathBadges=[["relay",t("中继")],["direct",t("P2P 直连")]]
  .filter(([path])=>active.has(path)).map(([path,label])=>node("span",label,"chip "+path));
 const latency=(key)=>{
  const values=peers.map(peer=>peer[key]).filter(Number.isFinite);
  return values.length?values.map(Loom.latencyText).join(" / "):"—";
 };
 const room=state.rooms.find(item=>item.id===(phase.room||state.room));
 const trade=(direction)=>bytes(metrics["bytes_"+direction])+t("（中继 ")+bytes(counts.relay?.[direction])+t(" / 直连 ")+bytes(counts.direct?.[direction])+"）";
 field(t("状态"),labels[phase.phase]||t("未启动"));
 field(t("身份"),({Host:t("主机 Host"),Player:t("玩家 Player")})[phase.role]||phase.role);
 field(t("通路"),pathBadges.length?pathBadges:peers.length?t("正在建立通路"):t("未连接"));
 const badge=tone=>tone?"chip net-"+tone:null;
 field(t("网络类型"),t(nat.nat)||t("未测量"),badge(nat.nat_tone));
 field(t("入站可达"),t(nat.inbound)||t("未测量"),badge(nat.inbound_tone));
 field(t("打洞进度"),phase.mode==="RELAY"?t("仅中继"):net.targets?t("已打通 ")+net.direct+"/"+net.targets+t(" 个对端"):t("无打洞目标"));
 field(t("房间"),room?.name||phase.room);
 field(t("房间内在线"),net.presence==null?"—":net.presence+t(" 人"));
 field(t("已加入世界"),phase.world_players??"—");
 field(t("本地连接"),metrics.local_links??"—");
 field(t("中转延迟"),latency("relay_rtt_ms"));
 field(t("对端延迟"),latency("direct_rtt_ms"));
 field(t("实时速度"),"↑ "+bytes(metrics.speed_up)+"/s　↓ "+bytes(metrics.speed_down)+"/s");
 field(t("累计流量"),"↑ "+trade("up")+"　↓ "+trade("down"));
 field(t("公网映射"),nat.public);
 const measured=nat.measured_at?new Date(nat.measured_at*1000).toLocaleTimeString(document.documentElement.lang):"";
 field(t("NAT 测量"),nat.measuring?t("测量中…"):nat.failed?t("最近一次测量失败")+(measured?" · "+measured:""):measured||t("未测量"));
 summary.append(node("h2",t("运行状态")),grid);
 const connections=node("section",null,"network-card network-peer-list");
 connections.append(node("h2",t("对端连接")));
 if(!peers.length)connections.append(node("p",t("暂无活动连接"),"room-meta"));
 for(const peer of peers){
  const row=node("div",null,"row");row.append(node("strong",peer.name));
  if(Number.isFinite(peer.health?.score)){
   const badge=node("span",peer.health.score+" / 100","cx-peer-score");
   badge.dataset.grade=Loom.linkGrade(peer.health.score);
   badge.title=Loom.tr("连接健康分|Connection health|接続スコア");
   row.append(badge);
  }
  for(const path of peer.paths){
   const rtt=peer[path+"_rtt_ms"];
   row.append(node("span",(path==="relay"?t("中继"):t("P2P 直连"))+(Number.isFinite(rtt)?" · "+Loom.latencyText(rtt):""),"chip "+path));
  }
  if(peer.direct_endpoint||peer.stage)row.append(node("span",[peer.direct_endpoint,peer.stage].filter(Boolean).join(" · "),"room-meta"));
  connections.append(row);
 }
 target.replaceChildren(Loom.quality({...net,peers,nat}),summary,connections);
}
function openLogin(){
 const form=el("login-form");form.elements.url.value=state.settings.url;el("login-error").hidden=true;el("login").showModal();form.elements.username.focus();
}
function drawTask(task){
 const progress=task.progress, percent=progress.percent;
 const quantity=new Intl.NumberFormat(document.documentElement.lang,{minimumFractionDigits:2,maximumFractionDigits:2});
 const details=[];
 let title=t(task.message);
 if(progress.stage==="transfer"){
  if(progress.operation==="download")title=t("增量下载");
  else if(progress.operation==="upload"||progress.operation==="recovery")title=t("增量上传");
  else if(progress.operation==="java")title=t("下载 Java");
 }
 if(progress.unit==="bytes"&&(progress.total>0||progress.stage==="transfer")){
  details.push(quantity.format(progress.done/1e6)+" MB / "+quantity.format(progress.total/1e6)+" MB");
 }
 if(progress.workers)details.push(t("{count} 线程").replace("{count}",progress.workers));
 if(progress.total>0&&["files","blocks"].includes(progress.unit)){
  details.push(progress.done+" / "+progress.total+" "+t(progress.unit==="files"?"个文件":"个数据块"));
 }
 if(task.pid!=null)details.push(t("游戏进程 {pid} 已启动").replace("{pid}",task.pid));
 if(!task.active&&!task.failure?.error&&!Loom.isWaiting()){
  Loom.updateTask(task);
  return;
 }
 el("task-status").textContent=title;
 el("task-detail").textContent=details.join(" · ");
 el("task-detail").hidden=!details.length;
 el("task-percent").textContent=percent==null?"":Number(percent).toFixed(1)+"%";
 if(percent==null)el("progress").removeAttribute("value");else el("progress").value=percent;
 Loom.updateTask(task);
}
function drawLoginError(error){
 const target=el("login-error"),reason=el("login-error-reason"),expiry=el("login-error-expiry");
 target.classList.remove("signup-success");
 target.hidden=!error;
 if(!error)return;
 const ban=banNotice(error);
 el("login-error-title").textContent=ban?.title||t(error.message);
 reason.textContent=ban?.reason||"";
 reason.hidden=!ban?.reason;
 expiry.textContent=ban?.expiry||"";
 expiry.hidden=!ban;
}
function draw(){
 patch("login-error",state.login_error,()=>drawLoginError(state.login_error));
 patch("session-notice",state.session_notice,()=>{if(state.session_notice)toast(t(state.session_notice));});
 patch("ban-notice",state.ban_notice,()=>{
  const ban=banNotice(state.ban_notice);
  if(!ban)return;
  for(const id of ["online-confirm","login","room-members"]){
   if(el(id).open)el(id).close();
  }
  el("ban-title").textContent=ban.title;
  el("ban-expiry").textContent=ban.expiry;
  el("ban-reason").textContent=ban.reason;
  el("ban-reason").hidden=!ban.reason;
  if(!el("ban-dialog").open)el("ban-dialog").showModal();
 });
 el("login-form").querySelector('button.primary').disabled=state.busy;
 if(state.user&&el("login").open)el("login").close();
 if(!state.user&&el("room-members").open)el("room-members").close();
 patch("account",state.user,()=>{
  const user=state.user, account=el("account");
  if(user){const face=node("span",(user.nickname||user.name||"?")[0].toUpperCase(),"account-face");face.replaceChildren(window.accountPortraits.image(user.avatar));
  account.replaceChildren(face,document.createTextNode(user.nickname||user.name),node("small",({root:"ROOT",admin:t("管理员"),player:t("玩家")})[user.role]||user.role,"chip"));}
  else account.textContent=t("登录 Aetherloom");
  el("account-actions").replaceChildren(...(user?[button(t("用户中心 ↗"),()=>call("center")),button(t("退出登录"),()=>call("logout")),button(t("切换账号"),async()=>{await call("logout");const next=await window.pywebview.api.snapshot();if(!next.user)openLogin();})]:[button(t("登录"),openLogin)]));
 });
 patch("roles",[state.roles,state.role,state.faces],drawRoles);
 patch("versions",[state.versions,state.version,state.root,state.roots,state.instance_icons],()=>{
  options(el("quick-version"),state.versions.map(v=>[v.id,v.id]),state.version,t("选择游戏实例"));
  options(el("game-root"),state.roots.map(v=>[v,v]),state.root,t("选择根目录"));
  el("version-list").replaceChildren(...state.versions.map(version=>{
   const row=node("div",null,"row");
   selectable(row,version.id===state.version,()=>selectGame("version",{version:version.id}));
   row.append(iconImage(instanceIcon(version,state.instance_icons[version.id]),version.icon_image),node("strong",version.id),
    node("span",[version.minecraft,version.loader,version.loader_version].filter(Boolean).join(" · ")));
   return row;
  }));
  el("instance-name").textContent=state.version||t("尚未选择实例");
 });
 patch("rooms",[state.rooms.map(({expires,...room})=>room),state.bindings,state.room,state.user?.uid,state.user?.lab,state.root,state.version],drawRooms);
 const roomBinding=state.bindings[state.room];
 const room=state.user&&roomBinding?.root===state.root&&roomBinding?.version===state.version&&state.rooms.find(r=>r.id===state.room&&r.membership_role&&!r.preremove_until);
 const pending=state.login_pending||state.room_restore_pending;
 el("quick-room").textContent=(pending?Loom.tr("正在恢复房间…|Restoring room…|ルームを復元中…"):room?(room.name||room.id):t("未绑定"))+" ▸";
 el("quick-room").classList.toggle("unbound",!room&&!pending);
 el("status").textContent=t(state.network.phase.message&&state.busy?state.network.phase.message:state.message);
 patch("task",state.task,()=>drawTask(state.task));
 const natButton=document.querySelector('[data-action=nat]');
 natButton.disabled=Boolean(state.network.nat.measuring);
 natButton.textContent=t(natButton.disabled?"测量中…":"测量 NAT");
 document.querySelector('[data-action=offline]').disabled=state.busy;
 Loom.desktopTick(room);
 if(pending)document.querySelector('[data-action=online]').disabled=true;
 patch("settings",[state.settings,state.version,state.root],()=>{
  const form=el("settings-form"),mem=form.elements.memory;
  mem.max=Math.max(512,Math.min(65536,state.physical_memory));
  el("memory-slider").max=mem.max;
  drawMemoryRuler(Number(mem.max));
  document.querySelectorAll("[data-memory]").forEach(b=>b.disabled=Number(b.dataset.memory)>Number(mem.max));
  formValues(form,{...state.settings,theme:state.settings.theme||"system",java_mode:state.settings.java_mode||"auto",isolation:state.settings.isolation||"auto",icon:state.settings.icon||"",accent:state.settings.accent||"#6252bd",background_opacity:state.settings.background_opacity??"",log_level:state.settings.log_level||"INFO",fullscreen:state.settings.fullscreen||"0"});
  theme(state.settings.theme);
  settings.background_opacity.value=state.settings.background_opacity===""||state.settings.background_opacity==null?(document.documentElement.dataset.theme==="dark"?46:38):state.settings.background_opacity;
  displayMemory(mem.value);displayIcon();
  el("java-path").textContent=state.settings.java||"";
  previewAppearance();
  const preset=state.settings.host_presets||{},host=el("host-form");
  formValues(host,{...preset,gamemode:({生存:"survival",创造:"creative",冒险:"adventure",旁观:"spectator"})[preset.mode]||"survival"});host.elements.pvp.checked=preset.pvp!=="禁止";host.elements.commands.checked=Boolean(preset.cheats);host.elements.official_auth.checked=Boolean(preset.official_auth);
 });
 el("identity").textContent=(state.roles[state.role]?.name||t("未选离线玩家"))+" · "+(state.role||"—");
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
  if(category==="mods")row.append(button(file.disabled?t("启用"):t("停用"),async()=>{await call("file_action",{category,mode:"toggle",name:file.name});files();}));
  if(category==="mods"&&/\.jar(?:\.disabled)?$/.test(file.name))row.append(button(t("检查更新"),async()=>{
   const status=await call("mod_update",{name:file.name});
   if(!status)return;
   if(status.status==="update"&&confirm(t("下载匹配当前实例的版本 ")+status.version+"？"))await call("mod_update",{name:file.name,install:true});
   if(status.status==="current")toast(t("已是匹配当前实例的最新版"));
   if(status.status==="unlisted")toast(t("Modrinth 没有该文件的匹配版本"));
  }));
  return row;
 }));
}
function worldDirectoryKey(){
 return JSON.stringify([state.root,state.version,state.settings.run,state.settings.isolation,state.user?.name]);
}
let scanSequence=0;
async function worldList(force=false){
 if(!state.root||!state.version)return;
 const key=worldDirectoryKey();
 if(!force&&worldScanKey===key)return;
 const request=++scanSequence;
 if(key!==worldScanKey)el("world-list").replaceChildren();
 worldScanKey=key;
 const worlds=await call("worlds");
 if(!Array.isArray(worlds))return;
 if(request!==scanSequence||key!==worldDirectoryKey())return;
 el("world-list").replaceChildren(...worlds.map(world=>{
  const row=node("div",null,"row");row.append(node("strong",world.world_name),node("span",world.game_version||world.error||""));
  if(world.icon){const cover=node("img");cover.alt="";cover.width=42;cover.height=42;cover.src=world.icon;row.prepend(cover);}
  if(state.user)row.append(button(t("发布"),()=>{const name=prompt(t("共享房间名称"),world.world_name);if(name)call("publish",{name,world:world.folder,confirmed:confirm(t("确认存档和当前离线角色匹配？"))});}));
  row.append(button(t("区块清理"),()=>{const threshold=prompt(t("区块 InhabitedTime 阈值"),"0");if(threshold!==null)call("prune",{world:world.folder,threshold,copy:confirm(t("生成清理副本？选择取消可仅预览。"))});}));return row;
 }));
}
document.querySelectorAll("[data-page]").forEach(b=>b.onclick=()=>show(b.dataset.page));
document.querySelectorAll("[data-action]").forEach(b=>b.onclick=()=>b.dataset.action==="online"?Loom.primary(state.rooms.find(r=>r.id===state.room&&!r.preremove_until)).catch(e=>toast(e.message)):call(b.dataset.action));
document.querySelectorAll("[data-category]").forEach(b=>b.onclick=()=>{category=b.dataset.category;files();});
el("file-search").oninput=renderFiles;
el("file-add").onclick=async()=>{await call("file_action",{category,mode:"add"});files();};
el("file-open").onclick=()=>call("file_action",{category,mode:"open"});
el("find-worlds").onclick=()=>worldList(true);
async function selectGame(action,payload){
 const result=await call(action,payload);
 if(result===undefined)return;
 try{state=await window.pywebview.api.snapshot();last.clear();draw();await worldList();}catch(error){toast(error.message||String(error));}
}
el("quick-version").onchange=e=>e.target.value&&selectGame("version",{version:e.target.value});
el("game-root").onchange=e=>e.target.value&&selectGame("select_root",{root:e.target.value});
const accountMenu = el("account-menu");
let accountClose;
accountMenu.onpointerenter = event => {
 if (event.pointerType !== "mouse") return;
 clearTimeout(accountClose);
 accountMenu.open = true;
};
accountMenu.onpointerleave = () => {
 clearTimeout(accountClose);
 accountClose = setTimeout(() => { if (!accountMenu.matches(":hover, :focus-within")) accountMenu.open = false; }, 250);
};
document.addEventListener("pointerdown",event=>{if(!accountMenu.contains(event.target))accountMenu.open=false;});
document.addEventListener("keydown",event=>{if(event.key==="Escape")accountMenu.open=false;});
el("signup-open").onclick=()=>{
 const login=el("login-form");
 const url=login.elements.url;
 if(!url.reportValidity())return;
 window.openSignup({
  register:async body=>{
   const result=await window.pywebview.api.invoke("register",{...body,url:url.value});
   if(result.error)throw new Error(result.error);
   return result.value;
  },
  complete:username=>{
   login.elements.username.value=username;
   login.elements.password.value="";
   el("login-error").hidden=true;
   login.elements.password.focus();
   drawLoginError({message:t("注册成功，请登录")});
   el("login-error").classList.add("signup-success");
  }
 });
};
el("login-cancel").onclick=()=>el("login").close();
el("login-form").onsubmit=async e=>{
 e.preventDefault();
 const form=e.target,submit=form.querySelector('button.primary'),body=bodyOf(form);
 if(submit.disabled)return;
 submit.disabled=true;
 el("login-error").hidden=true;
 form.elements.password.value="";
 try{
  const result=await window.pywebview.api.invoke("login",body);
  if(result.error){drawLoginError({message:result.error});submit.disabled=false;}
 }catch(error){drawLoginError({message:error.message||String(error)});submit.disabled=false;}
};
function editRole(id, role){
 const form=el("roles-form");
 form.reset();
 form.elements.id.value=id||"";
 if(role)formValues(form,{name:role.name,uuid:id});
 el("role-form-title").textContent=t(id?t("编辑离线角色"):t("创建离线角色"));
 el("role-create").textContent=t(id?"保存离线角色":"创建离线角色");
 el("role-cancel").hidden=!id;
 form.elements.name.focus();
}
el("role-cancel").onclick=()=>editRole();
el("roles-form").onsubmit=async event=>{
 event.preventDefault();
 const form=event.target;
 const body=bodyOf(form);
 body.mode=body.id?"edit":"create";
 el("role-create").disabled=true;
 try{
  const saved=await call("role",body);
  if(saved)editRole();
 }finally{el("role-create").disabled=false;}
};
el("skin-form").onsubmit=async e=>{
 e.preventDefault();
 const body=bodyOf(e.target);e.target.elements.password.value="";
 const result=await call("skin",body);
 if(result?.requires_role){
  const role=prompt(t("此账号包含多个角色，请输入要绑定的角色名：\n")+result.roles.map(row=>row.name+" · "+row.id).join("\n"),result.roles[0]?.name||"");
  if(role)await call("skin",{role});
 }
};
el("unlink").onclick=()=>call("skin",{unlink:true});
el("settings-form").onsubmit=e=>{e.preventDefault();call("settings",bodyOf(e.target));};
const settings=el("settings-form").elements;
function drawMemoryRuler(max){
 const ruler=document.querySelector(".memory-ruler");
 ruler.replaceChildren();
 const step=2**Math.ceil(Math.log2(Math.max(1,max/5120)))*1024;
 const marks=[512];
 for(let mb=step;mb<max;mb+=step){
  if(mb-512>(max-512)*.12&&max-mb>(max-512)*.14)marks.push(mb);
 }
 if(max>512)marks.push(max);
 for(const mb of marks){
  const tick=node("span",Number((mb/1024).toFixed(2))+" GiB");
  tick.style.left=(mb-512)/Math.max(1,max-512)*100+"%";
  ruler.append(tick);
 }
}
function displayMemory(value){
 const slider=el("memory-slider"),max=Number(slider.max),min=Number(slider.min);
 const mb=Number(value);
 if(!Number.isInteger(mb)||mb<min||mb>max)return;
 slider.value=mb;
 const ratio=(mb-min)/Math.max(1,max-min);
 slider.parentElement.style.setProperty("--filled",ratio*100+"%");
 const dial=el("memory-value").parentElement;
 dial.style.setProperty("--heap-pct",mb/max*100);
 el("heap-limit-label").textContent=Loom.tr("可分配上限|Limit|割り当て上限");
 el("heap-limit").textContent=Number((max/1024).toFixed(2))+" GiB";
 el("heap-share-label").textContent=Loom.tr("已选占比|Selected|選択した割合");
 el("heap-share").textContent=Number((mb/max*100).toFixed(1))+"%";
 const gib=Number((mb/1024).toFixed(2))+" GiB";
 el("memory-value").querySelector("strong").textContent=gib;
 el("memory-value").querySelector("small").textContent=mb+" MiB";
 slider.setAttribute("aria-valuetext",mb+" MiB ("+gib+")");
 document.querySelectorAll("[data-memory]").forEach(b=>b.setAttribute("aria-pressed",String(Number(b.dataset.memory)===mb)));
}
el("memory-slider").oninput=event=>{settings.memory.value=event.target.value;displayMemory(event.target.value);};
settings.memory.oninput=event=>displayMemory(event.target.value);
document.querySelectorAll("[data-memory]").forEach(b=>b.onclick=()=>{settings.memory.value=b.dataset.memory;displayMemory(b.dataset.memory);});
function previewAppearance(){
 const root=document.documentElement;
 const color=settings.accent.value;
 root.style.setProperty("--accent",color);
 root.style.setProperty("--accent-strong","color-mix(in srgb,"+color+" 82%, #26243a)");
 root.style.setProperty("--accent-soft","color-mix(in srgb,"+color+" 16%,transparent)");
 const channels=color.slice(1).match(/../g).map(hex=>parseInt(hex,16)/255).map(c=>c<=.04045?c/12.92:((c+.055)/1.055)**2.4);
 const light=.2126*channels[0]+.7152*channels[1]+.0722*channels[2];
 root.style.setProperty("--on-accent",light>.179?"#080b12":"#ffffff");
 root.style.setProperty("--world-image",Number(settings.background_opacity.value)/100);
 el("background-value").textContent=settings.background_opacity.value+"%";
}
settings.accent.oninput=previewAppearance;
settings.background_opacity.oninput=previewAppearance;
function currentVersion(){return state.versions?.find(v=>v.id===state.version);}
function displayIcon(){
 const version=currentVersion(),key=instanceIcon(version,settings.icon.value);
 const label=version?.icon_image?"实例自带图标":settings.icon.value?icons[key]:"按加载器自动";
 el("choose-icon").replaceChildren(iconImage(key,version?.icon_image),document.createTextNode(t(label)));
}
el("choose-icon").onclick=()=>{
 const artwork=currentVersion()?.icon_image;
 el("icon-grid").replaceChildren(...Object.entries({"":artwork?"实例自带图标":"按加载器自动",...icons}).map(([key,label])=>{
  const option=button(t(label),()=>{settings.icon.value=key;displayIcon();el("instance-icons").close();});
  option.prepend(iconImage(instanceIcon(currentVersion(),key),key?"":artwork));
  option.setAttribute("aria-pressed",String(key===settings.icon.value));
  return option;
 }));
 el("instance-icons").showModal();
};
el("scan-java").onclick=async()=>{
 const found=await call("java_scan");
 if(!found)return;
 options(el("java-options"),found.runtimes.map(runtime=>[runtime.path,
  (runtime.path===found.recommended?t("推荐 · "):"")+(!runtime.supported?t("不支持 · "):"")+"Java "+runtime.version+" · "+runtime.bits+t(" 位 · ")+runtime.path]),
  state.settings.java_mode==="manual"?state.settings.java:"",t("自动使用推荐 Java ")+found.major);
 if(!found.runtimes.length)toast(t("没有发现已安装的 Java，可手动指定或下载推荐版本"));
};
el("java-options").onchange=event=>{
 const java=event.target.value;
 call("settings",{java,java_mode:java?"manual":"auto"});
};
el("host-form").onsubmit=e=>{e.preventDefault();const f=e.target.elements;call("settings",{host_presets:{...bodyOf(e.target),mode:({survival:"生存",creative:"创造",adventure:"冒险",spectator:"旁观"})[f.gamemode.value],pvp:f.pvp.checked?"允许":"禁止",cheats:f.commands.checked,official_auth:f.official_auth.checked}});};
document.querySelector(".language-switch").onchange=async event=>{
 const selected=await call("language",{language:event.target.value});
 if(selected){
  window.AetherloomI18n.set(selected);last.clear();draw();
  const editing=Boolean(el("roles-form").elements.id.value);
  el("role-form-title").textContent=t(editing?"编辑离线角色":"创建离线角色");
  el("role-create").textContent=t(editing?"保存离线角色":"创建离线角色");
  if(el("room-members").open)el("room-members").close();
 }
};
window.addEventListener("pywebviewready",async()=>{
 async function tick(){try{state=await window.pywebview.api.snapshot();if(window.AetherloomI18n.set(state.settings.language||"zh-CN"))last.clear();draw();document.documentElement.dataset.ready="true";if(state.root&&state.version&&worldScanKey!==worldDirectoryKey())worldList(true);}catch(e){toast(e.message);}setTimeout(tick,500);}
 tick();setInterval(refreshRooms,5000);
});

el("task-progress").onclick=e=>{if(!e.target.closest("button"))Loom.showTasks()};
el("task-progress").onkeydown=e=>{if(["Enter"," "].includes(e.key)&&e.target===e.currentTarget){e.preventDefault();Loom.showTasks()}};
