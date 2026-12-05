"use strict";
const {t}=window.AetherloomI18n;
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
 const data=await response.json();
 if(!response.ok){
  const detail=data.detail;
  const text=detail?.code==="account_banned"
   ?[t(detail.message),detail.reason?t("封禁原因：{reason}").replace("{reason}",()=>detail.reason):"",banExpiry(detail.expires_at)].filter(Boolean).join("\n")
   :typeof detail==="string"?t(detail):t("请求失败，请稍后重试");
  throw Object.assign(new Error(text),{status:response.status});
 }
 return data;
}
function rows(id,data,keys){
 const target=el(id);
 const cache=rowCache.get(id)||new Map();rowCache.set(id,cache);
 const ids=new Set(data.map(item=>item.id||item.name));
 for(const [key,entry] of cache)if(!ids.has(key)){entry.node.remove();cache.delete(key);}
 target.querySelectorAll('.empty-cell').forEach(cell=>cell.parentElement.remove());
 if(!data.length){const tr=document.createElement("tr"),td=document.createElement("td");td.colSpan=keys.length;td.className="empty-cell";
 const title=document.createElement("strong"),hint=document.createElement("span");title.textContent=id==="streams"?t("暂无匹配的连接流"):id==="rooms"?t("还没有实例记录"):t("暂无账号");
 hint.textContent=id==="streams"?"":id==="rooms"?t("从客户端创建实例后，可以在这里查看。"):t("创建第一个软件账号后，它会出现在这里。");td.append(title,hint);tr.append(td);target.append(tr);return;}
 for(const item of data){
 const identity=item.id||item.name, signature=JSON.stringify(item),old=cache.get(identity);
 if(old&&old.signature===signature)continue;
 const tr=document.createElement("tr");for(const key of keys){const td=document.createElement("td");let value=item[key];
 if(id==="users"&&key==="name"){
  const identity=element("div","account-identity"),face=element("span","avatar account-directory-avatar");
  showAvatar(face,item.avatar,item.nickname||item.name);
  const names=element("div","account-identity-names");
  names.append(element("strong","",item.nickname||item.name));
  if(item.nickname&&item.nickname!==item.name)names.append(element("small","",item.name));
  identity.append(face,names);td.append(identity);
 }else if(id==="users"&&key==="disabled"){
  const status=element("div","account-state");
  status.append(element("span","account-state-badge "+(item.disabled?"banned":"enabled"),
                        t(item.disabled?"已封禁":"正常")));
  if(item.disabled){
   status.append(element("small","",banExpiry(item.ban_expires_at)));
   if(item.ban_reason){const reason=element("small","account-ban-reason",item.ban_reason);reason.title=item.ban_reason;status.append(reason);}
  }
  td.append(status);
 }else if(key==="role"){const badge=document.createElement("span");badge.className="role-badge"+(value==="player"?" player":"");badge.textContent=value;td.append(badge);}
 else{if(key==="disabled")value=value?t("已停用"):t("正常");if(key==="state")value=({idle:t("空闲"),preparing:t("准备中"),recovery_required:t("Host 已断开 · 待恢复"),ready:t("已就绪"),uploading:t("同步中")})[value]||value;if(key==="host"&&!value)value=t("暂无 Host");td.textContent=String(value??"—");if(key==="id")td.className="cell-id";}
 tr.append(td);}
 const actions=document.createElement('td');actions.className='row-actions';
 const button=(label,fn,variant="")=>{const b=document.createElement('button');b.type='button';b.className="secondary compact "+variant;b.textContent=label;b.addEventListener('click',fn);actions.append(b);};
 if(id==='users'&&item.role!=='root'&&(role==='root'||item.role==='player')){
 button(t('管理'),()=>accountDialog(item));
 if(item.disabled)button(t("解封"),()=>confirmAction(t("解除封禁 · ")+item.name,()=>api('users/'+encodeURIComponent(item.name),{disabled:false},'PATCH')));
 button(item.disabled?t("调整封禁"):t("封禁"),()=>banDialog(item),"account-warn");
 button(t('删除'),()=>confirmAction(t('删除账号 ')+item.name+t('？已有登录将立即失效。拥有房间或正在托管的账号不能删除。'),()=>api('users/'+encodeURIComponent(item.name),undefined,'DELETE')),"account-delete");
 }else if(id==='users'){actions.textContent=t('受保护');}
 if(id==="streams" && item.can_manage && item.channel==="data" && !item.closed){
 button(t("断开此流"),()=>confirmAction(t("断开 ")+item.player+t(" 的这条连接？"),()=>api("rooms/"+item.room+"/streams/"+item.epoch+"/"+item.id,undefined,"DELETE")));
 }
 if(id==='rooms'&&item.can_manage){
 button(t('管理'),()=>roomDialog(item));button(t('成员'),()=>membersDialog(item));
 button(t('恢复'),()=>recoveryDialog(item));button(t('连接状态'),()=>connectionsDialog(item));
 button(t('删除'),()=>confirmAction(t('删除共享房间 ')+item.name+t('？客户端将无法再使用该房间。存档历史保留在服务端用于恢复。'),()=>api('rooms/'+encodeURIComponent(item.id),undefined,'DELETE')));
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
 const actions=document.createElement('div');actions.className='dialog-actions';const cancel=document.createElement('button');cancel.type='button';cancel.className='secondary';cancel.textContent=t('取消');cancel.onclick=()=>d.close();
 const save=document.createElement('button');save.type='submit';save.className='primary';save.textContent=t('确认');actions.append(cancel,save);form.append(actions);
 form.onsubmit=async e=>{e.preventDefault();save.disabled=true;try{await submit(Object.fromEntries(Object.entries(inputs).map(([k,v])=>[k,v.value])));d.close();await refresh();message(t('操作已完成'));}catch(e){error.textContent=e.message;}finally{save.disabled=false;}};
 d.addEventListener('close',()=>d.remove());d.append(form);document.body.append(d);d.showModal();
}
function confirmAction(text,action){dialog(text,[],action);}
function banExpiry(timestamp){
 if(timestamp==null)return t("账号已被永久封禁");
 return t("将于 {time} 解封").replace("{time}",new Date(timestamp*1000).toLocaleString(document.documentElement.lang));
}
function banDialog(item){
 const modal=element("dialog","ban-dialog"),form=element("form");
 const heading=element("header","ban-heading"),identity=element("div","account-identity");
 const avatar=element("span","avatar account-directory-avatar");
 showAvatar(avatar,item.avatar,item.nickname||item.name);
 identity.append(avatar,element("span","",item.nickname&&item.nickname!==item.name?item.nickname+" · "+item.name:item.name));
 heading.append(element("h2","",t(item.disabled?"调整封禁":"封禁账号")),identity);
 form.append(heading,element("p","muted",t("封禁后，该账号的现有会话会立即失效。")));
 const group=element("fieldset","ban-duration"),legend=element("legend","",t("封禁时长"));
 const fields=element("div","ban-duration-grid"),limits=[36500,23,59],labels=["天","小时","分钟"];
 const values=limits.map((limit,index)=>{
  const label=element("label","",t(labels[index])),input=element("input");
  input.type="number";input.min="0";input.max=limit;input.step="1";input.placeholder="0";
  label.append(input);fields.append(label);return input;
 });
 group.append(legend,fields);
 const preview=element("p","ban-preview");
 const total=()=>Number(values[0].value)*1440+Number(values[1].value)*60+Number(values[2].value);
 function update(){
  preview.textContent=total()>0?banExpiry(Math.floor(Date.now()/1000)+total()*60):t("时长留空时永久封禁，需手动解封。");
 }
 values.forEach(input=>input.oninput=update);update();
 if(item.ban_expires_at!=null){
  const remaining=Math.max(1,Math.ceil((item.ban_expires_at-Date.now()/1000)/60));
  [Math.floor(remaining/1440),Math.floor(remaining%1440/60),remaining%60].forEach((value,i)=>values[i].value=value||"");
  update();
 }
 const description=element("label","ban-reason",t("封禁原因（可选）")),reason=element("textarea");
 reason.rows=3;reason.maxLength=240;reason.value=item.ban_reason||"";description.append(reason);
 const error=element("p","dialog-error");error.setAttribute("role","alert");
 const actions=element("div","dialog-actions"),cancel=element("button","secondary",t("取消")),save=element("button","ban-submit",t("确认封禁"));
 cancel.type="button";cancel.onclick=()=>modal.close();save.type="submit";actions.append(cancel,save);
 form.append(group,preview,description,error,actions);
 form.onsubmit=async event=>{
  event.preventDefault();
  const minutes=total();
  if(!minutes&&values.some(input=>input.value!=="")){error.textContent=t("请填写大于零的时长，或全部留空。");return;}
  error.textContent="";save.disabled=true;
  try{
   await api("users/"+encodeURIComponent(item.name),{disabled:true,ban_minutes:minutes||null,ban_reason:reason.value},"PATCH");
   modal.close();await refresh();message(t("账号封禁已保存"));
  }catch(e){error.textContent=e.message;}
  finally{save.disabled=false;}
 };
 modal.addEventListener("close",()=>modal.remove());modal.append(form);document.body.append(modal);modal.showModal();
}
function accountDialog(item){
 const fields=[{key:'username',label:t('账号名称'),value:item.name,required:true},{key:'password',label:t('新密码（留空不修改，至少6位）'),password:true}];
 if(role==='root')fields.push({key:'role',label:t('权限等级组'),value:item.role,options:['player','admin']});
 dialog(t('管理账号 · ')+item.name,fields,body=>{if(!body.password)delete body.password;return api('users/'+encodeURIComponent(item.name),body,'PATCH');});
}
async function roomDialog(item){try{
 const canTransfer=['root','admin'].includes(role)||item.owner===personalInfo.name;
 const options=canTransfer?await api('rooms/'+item.id+'/account-options'):[];
 const fields=[
 {key:'name',label:t('房间名称'),value:item.name,required:true},
 {key:'environment',label:t('游戏环境（版本和加载器）'),value:item.environment||'',required:true},
 {key:'mode',label:t('连接策略'),value:item.mode||'AUTO',options:['AUTO','RELAY','DIRECT']}];
 if(canTransfer)fields.push({key:'owner',label:t('所有者账号'),value:item.owner,options:options.map(account=>account.name),required:true});
 dialog(t('管理共享房间'),fields,body=>api('rooms/'+item.id,body,'PATCH'));}catch(e){message(e.message,true);}}
function personRow(name, current, choices, update, profile){
 const row=element("div","person-row"),avatar=element("span","avatar",Array.from(name)[0].toUpperCase());
 showAvatar(avatar,profile?.avatar,profile?.nickname||name);
 row.append(avatar,element("strong","",profile?.nickname||name));
 if(!choices){row.append(element("span","chip",({owner:t("房主"),admin:t("实例管理员"),member:t("成员")})[current]||current));return row;}
 const select=element("select");select.setAttribute("aria-label",name+t(" 权限"));for(const [value,label] of choices)select.add(new Option(label,value));
 select.value=current;row.append(select);
 const apply=element("button","secondary compact",t("保存"));apply.type="button";apply.onclick=async()=>{apply.disabled=true;try{await update(select.value);message(t("已保存"));}catch(error){message(error.message,true);}finally{apply.disabled=false;}};row.append(apply);return row;
}
async function membersDialog(item){
 try{
 const base="rooms/"+encodeURIComponent(item.id);
 const canEdit=["root","admin"].includes(role)||item.owner===personalInfo.name;
 const [members,options]=await Promise.all([api(base+"/members"),canEdit?api(base+"/account-options"):Promise.resolve([])]);
 const roles=new Map(members.map(m=>[m.actor,m.role]));roles.set(item.owner,"owner");
 const d=element("dialog"),title=element("h2","",item.name+t(" · 成员")),hint=element("p","muted",canEdit?t("在玩家所在行选择成员、管理员或移除，然后保存。"):t("当前房间的成员和权限。"));
 d.classList.add("member-dialog");
 d.append(title,hint);for(const name of new Set([...roles.keys(),...options.map(x=>x.name)])){
 const current=roles.get(name)||"remove";
 d.append(personRow(name,name===item.owner?t("所有者"):current,canEdit&&name!==item.owner?[["member",t("成员")],["admin",t("实例管理员")],["remove",t("非成员")]]:null,
  value=>api(base+"/members",{username:name,role:value}),members.find(m=>m.actor===name)));
 }const close=element("button","secondary",t("关闭"));close.onclick=()=>d.close();d.append(close);d.onclose=()=>d.remove();document.body.append(d);d.showModal();
 }catch(error){message(error.message,true);}
}
async function recoveryDialog(item){
 try{const [candidates,head]=await Promise.all([api('rooms/'+item.id+'/recoveries'),api('rooms/'+item.id+'/head')]);
 if(!candidates.length){message(t('此房间暂无待审批恢复候选'));return;}
 dialog(t('审批恢复 · 先确认所有Host已正常保存退出。恢复会新增权威版本，保留当前版本。'),[
 {key:'candidate',label:t('候选ID（提交人、原始基准）'),options:candidates.map(c=>c.id)},
 {key:'confirm',label:t('输入“确认恢复”以批准，当前版本 ')+(head.version||t('无')),required:true}
 ],body=>{if(body.confirm.trim()!==(document.documentElement.lang==='zh-CN'?'确认恢复':'RESTORE'))throw new Error(t('请输入确认恢复'));return api('rooms/'+item.id+'/recoveries/'+body.candidate+'/approve',{expected_head:head.version});});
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
 const metricCards=[metric(t("可用磁盘"),gib(status.disk_free),"GiB",t("容量 ")+gib(status.disk_total)+" GiB","▱"),
 metric(t("可用内存"),gib(status.memory_available),"GiB",t("物理内存 ")+gib(status.memory_total)+" GiB","▤"),
 metric(t("共享房间"),status.rooms,t("个"),t("持久世界与当前 Host"),"▦"),metric(t("软件账号"),status.accounts,t("个"),t("独立的软件登录身份"),"◎")];
 const metrics=el('metrics');
 metricCards.forEach((card,index)=>{const old=metrics.children[index];
 if(!old)metrics.append(card);else for(let i=0;i<card.children.length;i++){
 if(old.children[i].innerHTML!==card.children[i].innerHTML)old.children[i].replaceChildren(...card.children[i].childNodes);
 }});
 const diskUsed=status.disk_total?100*(1-status.disk_free/status.disk_total):0;
 el("disk-progress").value=diskUsed;el("disk-label").textContent=diskUsed.toFixed(1)+"% · "+gib(status.disk_total-status.disk_free)+" / "+gib(status.disk_total)+" GiB";
 const memUsed=status.memory_total?100*(1-status.memory_available/status.memory_total):0;el("memory-progress").value=memUsed;
 el("memory-label").textContent=status.memory_total?memUsed.toFixed(1)+"% · "+gib(status.memory_total-status.memory_available)+" / "+gib(status.memory_total)+" GiB":t("暂无数据");
 el("cpu-count").textContent=status.cpu_count??"—";el("load-average").textContent=status.load_average?status.load_average[0].toFixed(2):"—";
 el("service-version").textContent=status.version||"—";el("updated").textContent=new Date().toLocaleTimeString();
 el("room-count").textContent=rooms.length+t(" 个实例");el("account-count").textContent=users.length+t(" 个账号");
 rows("rooms",rooms,["name","environment","owner","host","state","epoch"]);rows("users",users,["name","role","disabled"]);
 if(!el("view-streams").hidden){
 const sessions=await Promise.all(rooms.filter(r=>r.host).map(async r=>{
 let detail;
 try{detail=await api("rooms/"+r.id+"/diagnostics");}catch(error){if(error.status===403||error.status===404)return [];throw error;}
 return detail.streams.map(s=>({...s,room:r.id,name:r.name,host:r.host,epoch:detail.epoch,can_manage:detail.can_manage,
 route:Object.values(s.reports||{}).map(v=>[v.active_path,v.switch_phase].filter(Boolean).join(" · ")).join(" / ")||t("等待端点上报")}));
 }));
 const query=el("stream-filter").value.trim().toLowerCase();
 rows("streams",sessions.flat().filter(s=>[s.name,s.host,s.player,s.route].join(" ").toLowerCase().includes(query)),["name","host","player","epoch","channel","route"]);
 }
 refreshFailures=0;
 }finally{refreshing=false;}
}
function showView(name){
 if(name==="preferences")el("appearance-slot").append(el("appearance"));
 document.querySelectorAll(".view").forEach(v=>{v.hidden=v.id!=="view-"+name;});
 document.querySelectorAll("[data-view]").forEach(b=>{const active=b.dataset.view===name;b.classList.toggle("active",active);if(active)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");});
 if(name==="settings")loadSettings().catch(e=>message(e.message,true));
 el("breadcrumb").textContent=({overview:t("服务器概况"),instances:t("共享房间"),streams:t("会话流"),preferences:t("设置"),settings:t("面板设置"),accounts:t("账号管理"),profile:t("用户中心")})[name];
}
document.querySelectorAll("[data-view]").forEach(b=>b.addEventListener("click",()=>showView(b.dataset.view)));
el("toggle-password").addEventListener("click",()=>{const visible=el("password").type==="password";el("password").type=visible?"text":"password";el("toggle-password").textContent=visible?t("隐藏"):t("显示");el("toggle-password").setAttribute("aria-label",visible?t("隐藏密码"):t("显示密码"));});
const avatars={initial:"首字母",grass:"草方块",bee:"蜜蜂",fox:"狐狸",slime:"史莱姆",ore:"钻石",pumpkin:"南瓜",root:"最高权限 · Root"};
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
 for(const [key,label] of Object.entries(avatars)){
  if((key==="root"&&info.role!=="root")||(key==="initial"&&info.role==="root"))continue;
  const b=element("button","preset");showAvatar(b,key,info.nickname||info.name);b.type="button";b.title=t(label);
  b.setAttribute("aria-label",b.title);b.dataset.value=key;b.setAttribute("aria-pressed",String(key===info.avatar));b.onclick=()=>{for(const other of choices.children)other.setAttribute("aria-pressed",String(other===b));};choices.append(b);
 }
}
function accountMenu(open){document.querySelector(".account-pop").hidden=!open;el("account-toggle").setAttribute("aria-expanded",String(open));}
const menu=document.querySelector(".account-menu");
let accountClose;
menu.onpointerenter = event => {
 if (event.pointerType !== "mouse") return;
 clearTimeout(accountClose);
 accountMenu(true);
};
menu.onpointerleave = () => {
 clearTimeout(accountClose);
 accountClose = setTimeout(() => { if (!menu.matches(":hover, :focus-within")) accountMenu(false); }, 250);
};
el("account-toggle").onclick=()=>accountMenu(true);
document.addEventListener("pointerdown",e=>{if(!menu.contains(e.target))accountMenu(false);});
document.addEventListener("keydown",e=>{if(e.key==="Escape")accountMenu(false);});
el("open-center").onclick=()=>{accountMenu(false);showView("profile");};
el("personal-form").onsubmit=async e=>{e.preventDefault();try{renderProfile(await api("me/profile",{nickname:el("profile-name").value,email:el("profile-email").value,avatar:el("avatar-options").querySelector('[aria-pressed=true]').dataset.value},"PUT"));message(t("个人资料已保存"));}catch(e){message(e.message,true);}};
el("password-form").onsubmit=async e=>{e.preventDefault();try{await api("me/password",{current_password:el("password-current").value,password:el("password-next").value});forgetSession();location.reload();}catch(e){message(e.message,true);}};
const sessionKey="aetherloom-panel-session:"+location.pathname;
function forgetSession(){localStorage.removeItem(sessionKey);}
async function enter(result,view){
 if(result.expires_at && result.expires_at<=Date.now())throw new Error(t("登录已过期"));
 token=result.token;role=result.role;panelAccess=(await api("panel/access")).access;
 document.querySelectorAll("[data-view]").forEach(b=>{b.hidden=(b.dataset.view==="settings"&&!panelAccess)||(b.dataset.view==="accounts"&&role==="player");});
 el("admin-option").disabled=role!=="root";
 renderProfile(await api("me"));el("actor-role").textContent=({root:t("服务器所有者"),admin:t("服务器管理员"),player:t("玩家")})[role];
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
 try{await api("users",{username:el("new-name").value,password:el("new-password").value,role:el("new-role").value});el("new-password").value="";el("new-name").value="";await refresh();message(t("账号已创建，请通过安全渠道告知使用者。"));}
 catch(error){message(error.message,true);}finally{button.disabled=false;}
});

async function connectionsDialog(item){
 const d=document.createElement('dialog'),title=document.createElement('h2'),body=document.createElement('div'),close=document.createElement('button');
 title.textContent=t('连接状态 · ')+item.name;close.textContent=t('关闭');close.onclick=()=>d.close();
 body.style.whiteSpace='pre-wrap';d.append(title,body,close);document.body.append(d);d.showModal();
 let busy=false;
 async function update(){if(busy||!d.open)return;busy=true;
 try{const state=await api('rooms/'+item.id+'/diagnostics');
 const badges=[element("span","chip",state.state),element("span","chip","Host "+(state.host||t("无"))),element("span","chip",t("代次 ")+state.epoch)];
 const detail=state.streams.map(s=>{const row=element("div","person-row");row.append(element("strong","",s.player),element("span","chip",s.mode),element("span","chip",s.channel));for(const [side,v] of Object.entries(s.reports||{}))row.append(element("span","chip "+(v.active_path==="direct"?"direct":"relay"),side+" · "+(v.active_path||t("等待上报"))));return row;});
 body.replaceChildren(...badges,...(detail.length?detail:[element("p","muted",t("当前没有连接流"))]));
 }catch(e){body.textContent=e.message;}finally{busy=false;}}
 const timer=setInterval(update,5000);d.addEventListener('close',()=>{clearInterval(timer);d.remove();});await update();
}
async function autoRefresh(){
 if(token&&!document.hidden){try{await refresh();}catch(e){refreshFailures=Math.min(refreshFailures+1,4);el('updated').textContent=t('连接中断，自动重试');}}
 setTimeout(autoRefresh,(document.hidden?30000:5000)*2**refreshFailures);
}
setTimeout(autoRefresh,5000);

;(() => {
  const control = document.getElementById("appearance");
  const system = matchMedia("(prefers-color-scheme: dark)");
  const modes = ["system","light","dark"];
  const labels = {system:t("跟随系统"),light:t("亮色"),dark:t("暗色")};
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
  el("grant-rows").replaceChildren(...users.map(u=>personRow(u.name,u.role==="root"?t("所有者"):grants.get(u.name)||"none",
   u.role==="root"?null:[["none",t("不可见")],["view",t("仅查看")],["edit",t("可修改")]],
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
 filter.type="search";filter.placeholder=t("筛选选项");filter.autocomplete="off";
 filter.setAttribute("aria-label",t("筛选")+(select.labels[0]?.textContent||t("选项")));
 filter.addEventListener("input",()=>{
  const query=filter.value.trim().toLowerCase();
  for(const option of select.options)option.hidden=!option.text.toLowerCase().includes(query);
 });
 select.before(filter);
});

document.querySelectorAll(".language-switch").forEach(select=>{
 select.onchange=()=>{window.AetherloomI18n.remember(select.value);location.reload();};
});
