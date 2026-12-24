"use strict";
const {t,banNotice}=window.AetherloomI18n;
let token="", role="", messageTimer, refreshing=false, refreshFailures=0, signingOut=false;
let panelAccess=null;
const rowCache=new Map();
const el=id=>document.getElementById(id);
function updatePreremoveClocks(){
 const now=Date.now()/1000;
 document.querySelectorAll("[data-preremove-until]").forEach(node=>{
  const seconds=Math.max(0,Math.floor(Number(node.dataset.preremoveUntil)-now));
  const days=Math.floor(seconds/86400),hours=Math.floor(seconds%86400/3600),minutes=Math.floor(seconds%3600/60),secs=seconds%60;
  node.textContent=days?t("{d}天 {h}小时").replace("{d}",days).replace("{h}",hours):t("{h}小时 {m}分 {s}秒").replace("{h}",hours).replace("{m}",String(minutes).padStart(2,"0")).replace("{s}",String(secs).padStart(2,"0"));
  node.classList.toggle("safe",seconds>8*3600);node.classList.toggle("warning",seconds<=8*3600&&seconds>2*3600);node.classList.toggle("urgent",seconds<=2*3600);
 });
}
if(!window.preremoveClockTimer)window.preremoveClockTimer=setInterval(updatePreremoveClocks,1000);
function message(text,error=false){
 if(signingOut)return;
 const node=el("message");node.textContent=text;node.classList.toggle("error",error);node.hidden=false;
 clearTimeout(messageTimer);messageTimer=setTimeout(()=>{node.hidden=true;},error?12000:4000);
}
async function api(path,body,method){
 const requestToken=token;
 const headers={"Content-Type":"application/json"};
 if(requestToken)headers.Authorization="Bearer "+requestToken;
 const verb=method||(body?"POST":"GET");
 const controller=new AbortController();
 const timeout=verb==="GET"?setTimeout(()=>controller.abort(),10000):null;
 let response,data;
 try{
  response=await fetch(new URL("api/"+path,location.href),{method:verb,headers,body:body?JSON.stringify(body):undefined,cache:"no-store",credentials:"omit",signal:controller.signal});
  data=await response.json();
 }finally{clearTimeout(timeout);}
 if(!response.ok){
  if(response.status===401&&requestToken&&token===requestToken){
   signingOut=true;
   token="";
   forgetSession();
   el("workspace").hidden=true;
   location.replace(location.pathname);
  }
  const detail=data.detail,ban=banNotice(detail);
  const text=ban?[ban.title,ban.reason,ban.expiry].filter(Boolean).join("\n")
   :typeof detail==="string"?t(detail):t("请求失败，请稍后重试");
  throw Object.assign(new Error(text),{status:response.status,detail});
 }
 return data;
}
const basicAccountColumns=["name","role","disabled"];
const accountColumns=[...basicAccountColumns,"online","login_count","last_login","last_ip","created_at","created_by"];
const directoryLevels=["hidden","basic","detailed"];
const usernamePattern=/^[A-Za-z0-9!！@#￥%&*]+$/u;
function validNewUsername(input,original=""){
 const valid=input.value===original||usernamePattern.test(input.value);
 input.setCustomValidity(valid?"":t("用户名仅允许英文字母、数字和 !！@#￥%&*"));
 return valid||input.reportValidity();
}
let directoryAccess="hidden";
function accountDate(timestamp){
 if(timestamp==null)return document.createTextNode("—");
 const date=new Date(Number(timestamp)*1000),locale=document.documentElement.lang;
 const value=element("time","account-date");
 value.dateTime=date.toISOString();
 value.append(element("span","",date.toLocaleDateString(locale)),
              element("span","",date.toLocaleTimeString(locale,{hour:"2-digit",minute:"2-digit",second:"2-digit"})));
 return value;
}
function roomEnvironment(cell,raw){
 let env=raw;
 if(typeof raw==="string"){
  try{env=JSON.parse(raw)}catch{cell.textContent=raw||"—";return}
 }
 if(!env||typeof env!=="object"){cell.textContent=String(env??"—");return}
 const clean=x=>["string","number"].includes(typeof x)?String(x).trim():"";
 const game=clean(env.minecraft),loader=clean(env.loader);
 const labels=new Map([["forge","Forge"],["neoforge","NeoForge"],["fabric","Fabric"],["quilt","Quilt"],["vanilla","Vanilla"]]);
 const detail=[labels.get(loader.toLowerCase())||loader,clean(env.loader_version)].filter(Boolean).join(" ");
 cell.append(element("span","room-version",game?"Minecraft "+game:detail||"—"));
 if(game&&detail)cell.append(element("small","room-loader",detail));
}
function rows(id,data,keys){
 const target=el(id);
 const cache=rowCache.get(id)||new Map();rowCache.set(id,cache);
 const ids=new Set(data.map(item=>item.id||item.name));
 for(const [key,entry] of cache)if(!ids.has(key)){entry.node.remove();cache.delete(key);}
 target.querySelectorAll('.empty-cell').forEach(cell=>cell.parentElement.remove());
 if(!data.length){const tr=document.createElement("tr"),td=document.createElement("td");td.colSpan=keys.length+1;td.className="empty-cell";
 const title=document.createElement("strong"),hint=document.createElement("span");title.textContent=id==="streams"?t("暂无匹配的连接流"):id==="rooms"?t("还没有实例记录"):t("暂无账号");
 hint.textContent=id==="streams"?"":id==="rooms"?t("从客户端创建实例后，可以在这里查看。"):t("创建第一个软件账号后，它会出现在这里。");td.append(title,hint);tr.append(td);target.append(tr);return;}
 for(const item of data){
 const stable={...item};delete stable.preremove_remaining;
 const identity=item.id||item.name, signature=JSON.stringify(id==="users"?[item,role,directoryAccess]:stable),old=cache.get(identity);
 if(old&&old.signature===signature)continue;
 const tr=document.createElement("tr");for(const key of keys){const td=document.createElement("td");let value=item[key];
 if(id==="rooms"&&key==="environment"){
  roomEnvironment(td,value);
 }else if(id==="users"&&key==="name"){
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
  if(item.disabled&&Object.hasOwn(item,"ban_expires_at")){
   status.append(element("small","",banExpiry(item.ban_expires_at)));
   if(item.ban_reason){const reason=element("small","account-ban-reason",item.ban_reason);reason.title=item.ban_reason;status.append(reason);}
  }
  td.append(status);
 }else if(id==="users"&&key==="online"){
  td.append(element("span","account-state-badge "+(value?"enabled":"offline"),t(value?"在线":"离线")));
 }else if(id==="users"&&(key==="last_login"||key==="created_at")){
  td.append(accountDate(value));
 }else if(id==="users"&&key==="last_ip"){
  td.className="account-ip";td.textContent=value||"—";
 }else if(id==="users"&&key==="login_count"){
  td.className="account-login-count";td.textContent=new Intl.NumberFormat(document.documentElement.lang).format(value??0);
 }else if(id==="users"&&key==="created_by"){
  td.className="account-creator";
  const invitation=/^由【(.+)】授权$/u.exec(value||"");
  const creator=invitation?t("由【{name}】授权").replace("{name}",()=>invitation[1]):value;
  if(creator)td.append(element("span","account-creator-badge",creator));else td.textContent="—";
 }else if(id==="rooms"&&key==="state"&&item.preremove_until){
  const status=element("span","room-state-badge preremove",t("待删除"));
  const clock=element("small","preremove-clock");clock.dataset.preremoveUntil=item.preremove_until;td.append(status,clock);tr.classList.add("room-preremove");
 }else if(key==="role"){const badge=document.createElement("span");badge.className="role-badge"+(value==="player"?" player":"");badge.textContent=value;td.append(badge);}
 else{if(key==="disabled")value=value?t("已停用"):t("正常");if(key==="state")value=({idle:t("空闲"),preparing:t("准备中"),recovery_required:t("Host 已断开 · 待恢复"),ready:t("已就绪"),uploading:t("同步中")})[value]||value;if(key==="host"&&!value)value=t("暂无 Host");td.textContent=String(value??"—");if(key==="id")td.className="cell-id";}
 tr.append(td);}
 const actions=document.createElement('td');actions.className='row-actions';
 const button=(label,fn,variant="")=>{const b=document.createElement('button');b.type='button';b.className="secondary compact "+variant;b.textContent=label;b.addEventListener('click',fn);actions.append(b);};
 if(id==="users"){
  actions.className="account-actions-cell";
  const self=role==="player"&&item.name===personalInfo.name;
  if(self||(item.role!=="root"&&(role==="root"||(role==="admin"&&item.role==="player")))){
   const group=element("div","account-danger-zone");
   const controls=element("div","account-danger-buttons");
   const manage=element("button","secondary compact",t("管理"));
   const remove=element("button","compact account-delete",t(self?"注销":"删除"));
   manage.type=remove.type="button";
   manage.onclick=()=>self?showView("profile"):accountDialog(item);
   remove.onclick=()=>deleteAccountDialog(item,self);
   controls.append(manage,remove);
   group.append(element("span","account-danger-title","Danger Zone"),controls);
   actions.append(group);
  }else if(role==="player"){
   actions.append(element("span","muted","—"));
  }else{
   const lock=element("span","account-lock-badge");
   lock.append(lockIcon(),element("span","",t("受保护")));
   actions.append(lock);
  }
 }
 if(id==="streams" && item.can_manage && item.channel==="data" && !item.closed){
 button(t("断开此流"),()=>confirmAction(t("断开 ")+item.player+t(" 的这条连接？"),()=>api("rooms/"+item.room+"/streams/"+item.epoch+"/"+item.id,undefined,"DELETE")));
 }
 if(id==='rooms'&&item.preremove_until){
  if(item.can_preremove){
   button(t('撤销删除'),()=>confirmAction(t('恢复共享世界「')+item.name+t('」？它将重新出现在所有客户端。'),()=>api('rooms/'+encodeURIComponent(item.id)+'/restore-preremove',{})));
   button(t('彻底删除'),()=>confirmAction(t('第一步确认：将立即永久删除「')+item.name+t('」及其未被其他世界引用的云存档块。'),()=>confirmAction(t('二次确认：此操作不可撤销，确认彻底删除？'),()=>api('rooms/'+encodeURIComponent(item.id)+'/purge',{}))),"account-delete");
  }else{
   const restore=document.createElement('button'),purge=document.createElement('button');
   for(const [control,label] of [[restore,t('撤销删除')],[purge,t('彻底删除')]]){control.type='button';control.className='secondary compact';control.disabled=true;control.textContent=label;actions.append(control);}
  }
 }else{
  if(id==='rooms'&&item.membership_role)button(Loom.tr('世界动态|Activity|アクティビティ'),()=>Loom.detail(item));
  if(id==='rooms'&&item.can_manage){
   button(t('管理'),()=>roomDialog(item));button(t('成员'),()=>membersDialog(item));
   button(t('恢复'),()=>Loom.detail(item,'history'));button(t('连接状态'),()=>connectionsDialog(item));
  }
  if(id==='rooms'&&item.can_preremove)button(t('删除'),()=>confirmAction(t('将「')+item.name+t('」移入待删除区 12 小时，期间可撤销。'),()=>api('rooms/'+encodeURIComponent(item.id),undefined,'DELETE')),'account-delete');
 }
 if(id==="rooms"){
  const wrapper=element("div","room-actions-grid");
  wrapper.append(...actions.childNodes);
  actions.className="room-operations";
  wrapper.classList.add("row-actions");
  actions.append(wrapper);
  const headers=target.closest("table").tHead.rows[0].cells;
  [...tr.cells].forEach((cell,index)=>{cell.dataset.label=t(headers[index].textContent)});
 }
 tr.append(actions);
 if(id==="users"){
  tr.tabIndex=-1;
  if(identity===accountSearchHighlight)tr.classList.add("account-search-highlight");
 }
 if(old)old.node.replaceWith(tr);else target.append(tr);
 cache.set(identity,{signature,node:tr});}
}

function dialog(title,fields,submit){
 const d=document.createElement('dialog'),form=document.createElement('form'),h=document.createElement('h2');h.textContent=title;form.append(h);
 form.className='edit-fields';
 const inputs={};for(const field of fields){const label=document.createElement('label');label.textContent=field.label;
 const input=document.createElement(field.options?'select':'input');input.name=field.key;
 if(field.options)for(const value of field.options){const option=document.createElement('option');option.value=value;option.textContent=value;input.append(option);}
 else{input.type=field.password?'password':'text';input.maxLength=field.password?1024:200;if(field.password){input.minLength=6;input.autocomplete='new-password';}}
 input.value=field.value??'';input.required=!!field.required;inputs[field.key]=input;label.append(input);form.append(label);}
 const error=document.createElement('p');error.className='dialog-error';form.append(error);
 const actions=document.createElement('div');actions.className='dialog-actions';const cancel=document.createElement('button');cancel.type='button';cancel.className='secondary';cancel.textContent=t('取消');cancel.onclick=()=>d.close();
 const save=document.createElement('button');save.type='submit';save.className='primary';save.textContent=t('确认');actions.append(cancel,save);form.append(actions);
 form.onsubmit=async e=>{e.preventDefault();save.disabled=true;try{await submit(Object.fromEntries(Object.entries(inputs).map(([k,v])=>[k,v.value])));d.close();await refresh();message(t('操作已完成'));}catch(e){error.textContent=e.message;}finally{save.disabled=false;}};
 d.addEventListener('close',()=>d.remove());d.append(form);document.body.append(d);d.showModal();return form;
}
function confirmAction(text,action){dialog(text,[],action);}
function banExpiry(timestamp){
 if(timestamp==null)return t("账号已被永久封禁");
 return t("将于 {time} 解封").replace("{time}",new Date(timestamp*1000).toLocaleString(document.documentElement.lang));
}
function banDialog(item,onSaved){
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
   modal.close();
   onSaved?.({...item,disabled:true,ban_reason:reason.value.trim(),
             ban_expires_at:minutes?Math.floor(Date.now()/1000)+minutes*60:null});
   await refresh();message(t("账号封禁已保存"));
  }catch(e){error.textContent=e.message;}
  finally{save.disabled=false;}
 };
 modal.addEventListener("close",()=>modal.remove());modal.append(form);document.body.append(modal);modal.showModal();
}
function lockIcon(){
 const icon=element("i","account-lock");
 icon.setAttribute("aria-hidden","true");
 return icon;
}
function roleSwitch(current,editable,lockedBoth=false){
 const control=element("label","account-role-switch");
 const input=element("input");
 input.type="checkbox";input.checked=current==="admin";input.disabled=!editable;
 input.setAttribute("role","switch");input.setAttribute("aria-label",t("管理员权限"));
 const track=element("span","account-role-track"),player=element("span","account-role-choice",t("玩家"));
 const admin=element("span","account-role-choice",t("管理员"));
 if(!editable)admin.append(lockIcon());
 if(lockedBoth)player.append(lockIcon());
 track.append(player,admin);track.setAttribute("aria-hidden","true");control.append(input,track);
 return {control,input};
}
let directorySwitchCount=0;
function directorySwitch(selected){
 const field=element("fieldset","account-directory-switch");
 field.append(element("legend","",t("账号面板可见范围")));
 const track=element("div","directory-switch-track"),hint=element("p","muted directory-switch-hint");
 const group="directory-access-"+(++directorySwitchCount);
 const labels=["不可见","基础","详细"];
 const help=["隐藏账号页及目录接口。","查看账号、角色和账号状态。","查看登录 IP、时间、创建者等资料。"];
 const inputs=directoryLevels.map((level,index)=>{
  const label=element("label","directory-switch-option"),input=element("input"),name=element("span","",t(labels[index]));
  input.type="radio";input.name=group;input.value=level;input.checked=level===selected;
  label.append(input,name);track.append(label);
  input.addEventListener("change",()=>{if(input.checked)hint.textContent=t(help[index]);});
  return input;
 });
 hint.textContent=t(help[inputs.findIndex(input=>input.checked)]||help[1]);
 field.append(track,hint);
 return {field,selected:()=>inputs.find(input=>input.checked)?.value||"basic"};
}
function accountModal(title,item,variant){
 const modal=element("dialog","account-modal "+variant),form=element("form");
 const header=element("header","account-modal-header"),heading=element("h2","",t(title));
 const identity=element("div","account-identity"),avatar=element("span","avatar account-directory-avatar");
 showAvatar(avatar,item.avatar,item.nickname||item.name);
 identity.append(avatar,element("strong","",item.nickname&&item.nickname!==item.name?item.nickname+" · "+item.name:item.name));
 header.append(heading,identity);form.append(header);modal.append(form);
 modal.addEventListener("close",()=>modal.remove());
 return {modal,form};
}
function openAccountModal(modal){
 document.body.append(modal);
 modal.showModal();
}
function accountModalActions(modal,label,variant){
 const actions=element("div","dialog-actions");
 const cancel=element("button","secondary",t("取消")),submit=element("button",variant,t(label));
 cancel.type="button";cancel.onclick=()=>modal.close();submit.type="submit";actions.append(cancel,submit);
 return {actions,cancel,submit};
}
function deleteAccountDialog(item,self=false){
 const {modal,form}=accountModal(self?"注销账号":"删除账号",item,"account-delete-modal");
 const text=element("p","muted",t("删除账号会立即撤销所有登录会话。"));
 const step=element("p","account-delete-step",t("第一步：核对账号"));
 const error=element("p","dialog-error");error.setAttribute("role","alert");
 const {actions,cancel,submit}=accountModalActions(modal,self?"继续注销":"继续删除","account-delete-solid");
 form.append(step,text,error,actions);
 let confirming=false,busy=false;
 form.onsubmit=async event=>{
  event.preventDefault();
  if(busy)return;
  if(!confirming){
   confirming=true;step.textContent=t("第二步：确认永久删除");
   text.textContent=t("再次确认后将永久删除此账号。拥有房间或正在托管的账号不能删除。");
   submit.textContent=t(self?"确认注销账号":"确认删除账号");
   cancel.focus();
   return;
  }
  busy=true;submit.disabled=cancel.disabled=true;error.textContent="";
  try{
   await api(self?"me":"users/"+encodeURIComponent(item.name),undefined,"DELETE");
   modal.close();
   if(self){
    token="";forgetSession();clearTimeout(expireTimer);
    location.reload();
    return;
   }
   await refresh();message(t("账号已删除"));
  }catch(e){error.textContent=e.message;}
  finally{busy=false;submit.disabled=cancel.disabled=false;}
 };
 modal.addEventListener("cancel",event=>{if(busy)event.preventDefault();});
 openAccountModal(modal);cancel.focus();
}
function accountDialog(item){
 const {modal,form}=accountModal("管理账号",item,"account-manage-modal");
 const identity=element("section","account-edit-fields");
 const nameField=element("label","field",t("账号名称")),name=element("input");
 name.value=item.name;name.maxLength=32;name.required=true;name.autocomplete="off";
 name.oninput=()=>name.setCustomValidity("");nameField.append(name);
 const passwordField=element("label","field",t("新密码（留空不修改，6至20位）")),password=element("input");
 password.type="password";password.minLength=6;password.maxLength=20;password.autocomplete="new-password";passwordField.append(password);
 identity.append(nameField,passwordField);
 const access=element("section","account-edit-access");
 const roleLabel=element("span","role-field-label",t("权限等级组"));
 const {control,input}=roleSwitch(item.role,role==="root");
 access.append(roleLabel,control);
 const initialScope=item.role==="player"?item.directory_access||"basic":"basic";
 const scope=directorySwitch(initialScope);
 scope.field.hidden=input.checked;
 input.addEventListener("change",()=>{scope.field.hidden=input.checked;});
 access.append(scope.field);
 if(role!=="root")access.append(element("p","muted",t("只有 Root 可以调整管理员权限。")));
 const ban=element("section","account-edit-ban");
 const banActions=element("div","account-edit-ban-actions");
 const banState=element("p","muted");
 ban.append(element("h3","",t("账号封禁")),banState,banActions);
 function updateBan(current){
  banState.textContent=current.disabled?banExpiry(current.ban_expires_at):t("当前账号可登录。");
  banActions.replaceChildren();
  if(current.disabled&&current.ban_reason)banState.textContent+=" · "+current.ban_reason;
  const change=element("button","secondary compact account-warn",t(current.disabled?"调整封禁":"封禁账号"));
  change.type="button";change.onclick=()=>banDialog(current,updateBan);
  banActions.append(change);
  if(current.disabled){
   const lift=element("button","secondary compact",t("解封"));lift.type="button";
   lift.onclick=()=>confirmAction(t("解除封禁 · ")+current.name,async()=>{
    await api("users/"+encodeURIComponent(current.name),{disabled:false},"PATCH");
    updateBan({...current,disabled:false});
   });
   banActions.append(lift);
  }
 }
 updateBan(item);
 const error=element("p","dialog-error");error.setAttribute("role","alert");
 const {actions,submit}=accountModalActions(modal,"保存账号设置","primary");
 form.append(identity,access,ban,error,actions);
 if(role==="root")attachInviteGrant(item,ban);
 form.onsubmit=async event=>{
  event.preventDefault();
  if(submit.disabled||!validNewUsername(name,item.name))return;
  const body={};
  if(name.value!==item.name)body.username=name.value;
  if(password.value)body.password=password.value;
  const nextRole=input.checked?"admin":"player";
  if(role==="root"&&nextRole!==item.role)body.role=nextRole;
  if(nextRole==="player"&&(scope.selected()!==initialScope||item.role!=="player"))body.directory_access=scope.selected();
  if(!Object.keys(body).length){modal.close();return;}
  submit.disabled=true;error.textContent="";
  try{
   await api("users/"+encodeURIComponent(item.name),body,"PATCH");
   modal.close();await refresh();message(t("操作已完成"));
  }catch(e){error.textContent=e.message;}
  finally{submit.disabled=false;}
 };
 openAccountModal(modal);
}
async function roomDialog(item){try{
 const canTransfer=['root','admin'].includes(role)||item.owner===personalInfo.name;
 const options=canTransfer?await api('rooms/'+item.id+'/account-options'):[];
 const fields=[
 {key:'name',label:t('房间名称'),value:item.name,required:true},
 {key:'environment',label:t('游戏环境（版本和加载器）'),value:item.environment||'',required:true},
 {key:'instance_name',label:t('源整合包 / 实例名称'),value:item.instance_name||''},
 {key:'mode',label:t('连接策略'),value:item.mode||'AUTO',options:['AUTO','RELAY','DIRECT']}];
 if(canTransfer)fields.push({key:'owner',label:t('所有者账号'),value:item.owner,options:options.map(account=>account.name),required:true});
 const form=dialog(t('管理共享房间'),fields,body=>api('rooms/'+item.id,body,'PATCH'));
 const rules=element('button','secondary',Loom.tr('房间预设|Host rules|ルーム設定'));
 rules.type='button';rules.onclick=()=>Loom.manage(item);
 form.insertBefore(rules,form.querySelector('.dialog-error'));}catch(e){message(e.message,true);}}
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
 const staff=role==="root"||role==="admin";
 const [status,rooms,profile]=await Promise.all([api("status"),api("rooms"),api("me")]);
 applyDirectoryAccess(profile.directory_access,false,profile.invite_access);
 await refreshInvites();
 let users=[];
 if(staff)users=await api("users");
 else if(directoryAccess!=="hidden"){
  try{users=await api("account-directory");}
  catch(error){if(error.status!==404)throw error;applyDirectoryAccess("hidden");}
 }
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
 el("room-count").textContent=rooms.length+t(" 个实例");
 rows("rooms",rooms,["name","environment","instance_name","owner","host","state","epoch"]);
 if(directoryAccess!=="hidden"){
  el("account-count").textContent=users.length+t(" 个账号");
  rows("users",users,directoryAccess==="detailed"?accountColumns:basicAccountColumns);
  const signature=JSON.stringify(users.map(({name,nickname,avatar})=>[name,nickname,avatar]));
  if(signature!==accountSearchSignature){
   accountSearchSignature=signature;accountSearchRows=users;
   if(document.activeElement===el("account-search")||!el("account-search-results").hidden)showAccountSearch();
  }
 }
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
// Keep the configured panel URL intact. Only a view and a random navigation
// scope belong in browser history, never a login token or a handoff ticket.
let navigationId;
function savedView(state){
 return state?.navigationId===navigationId ? state?.panelView : null;
}
function showView(name,mode="push"){
 if(!token||signingOut||el("workspace").hidden)return;
 if(!el("view-"+name)?.classList.contains("view")||
    (name==="accounts"&&directoryAccess==="hidden"&&inviteAccess==="hidden")||
    (name==="settings"&&!panelAccess))name="overview";

 const state={navigationId,panelView:name};
 if(mode==="push"&&savedView(history.state)!==name)history.pushState(state,"");
 else if(mode==="replace"||savedView(history.state)!==name)history.replaceState(state,"");
 accountMenu(false);
 if(mode==="push")window.scrollTo(0,0);
 document.querySelectorAll(".view").forEach(v=>{v.hidden=v.id!=="view-"+name;});
 document.querySelectorAll("[data-view]").forEach(b=>{const active=b.dataset.view===name;b.classList.toggle("active",active);if(active)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");});
 if(name==="accounts")refreshInvites().catch(e=>message(e.message,true));
 if(name==="settings")loadSettings().catch(e=>message(e.message,true));
 el("breadcrumb").textContent=({overview:t("服务器概况"),instances:t("共享房间"),streams:t("会话流"),preferences:t("设置"),settings:t("面板设置"),accounts:t("账号管理"),profile:t("用户中心")})[name];
}
window.addEventListener("popstate",event=>{
 if(!token||signingOut||el("workspace").hidden)return;
 // A dialog belongs to the view that opened it. Closing it never submits it.
 document.querySelectorAll("dialog[open]").forEach(dialog=>dialog.close());
 showView(savedView(event.state)||"overview","restore");
});
document.querySelector("#workspace .brand").addEventListener("click",event=>{
 if(event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
 event.preventDefault();
 showView("overview");
});
document.querySelectorAll("[data-view]").forEach(b=>b.addEventListener("click",()=>showView(b.dataset.view)));
el("toggle-password").addEventListener("click",()=>{const visible=el("password").type==="password";el("password").type=visible?"text":"password";el("toggle-password").textContent=visible?t("隐藏"):t("显示");el("toggle-password").setAttribute("aria-label",visible?t("隐藏密码"):t("显示密码"));});
function showAvatar(node,key,name){
 if(!key&&name){node.textContent=Array.from(name)[0]?.toUpperCase()||"A";return;}
 node.replaceChildren(window.accountPortraits.image(key));
}
let personalInfo={},expireTimer;
function element(tag,cls,text){
 const node=document.createElement(tag);if(cls)node.className=cls;if(text!=null)node.textContent=text;return node;
}
function renderProfile(info){
 personalInfo=info;
 const budget=el("profile-change-budget"),remaining=info.changes_remaining;
 budget.hidden=!remaining;
 budget.replaceChildren();
 if(remaining){
  budget.append(element("span","muted",t("本月剩余修改次数")));
  for(const [key,label] of [["name","名字"],["password","密码"],["avatar","头像"]]){
   budget.append(element("span","chip",t(label)+" "+remaining[key]+"/5"));
  }
 }
 el("username-form").hidden=info.role==="root";
 el("profile-username").value=info.name;
 el("profile-username").setCustomValidity("");
 el("password-next").maxLength=info.role==="root"?1024:20;
 el("actor").textContent=info.nickname||info.name;
 showAvatar(el("actor-initial"),info.avatar,info.nickname||info.name);
 el("profile-name").value=info.nickname||"";el("profile-email").value=info.email||"";
 const choices=el("avatar-options");
 window.accountPortraits.choices(choices,info.role==="root",(key,label)=>{
  const b=element("button","preset");
  showAvatar(b,key);b.type="button";b.title=label;b.setAttribute("aria-label",label);
  b.dataset.value=key;
  b.setAttribute("aria-pressed",String(key===(info.avatar==="initial"?"island":info.avatar)));
  b.onclick=()=>{for(const other of choices.querySelectorAll(".preset"))other.setAttribute("aria-pressed",String(other===b))};
  return b;
 });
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
el("password-form").onsubmit=async e=>{
 e.preventDefault();
 try{
  const result=await api("me/password",{current_password:el("password-current").value,password:el("password-next").value});
  if(result.changed){forgetSession();location.reload();}
  else{e.target.reset();message(t("密码未发生变化"));}
 }catch(error){message(error.message,true);}
};
el("profile-username").oninput=()=>el("profile-username").setCustomValidity("");
el("username-form").onsubmit=async e=>{
 e.preventDefault();
 const input=el("profile-username"),button=e.target.querySelector("button");
 if(button.disabled||input.value===personalInfo.name||!validNewUsername(input,personalInfo.name))return;
 button.disabled=true;
 try{
  await api("me",{username:input.value},"PATCH");
  renderProfile(await api("me"));await refresh();message(t("用户名已更新"));
 }catch(error){message(error.message,true);}
 finally{button.disabled=false;}
};
const sessionKey="aetherloom-panel-session:"+location.pathname;
function forgetSession(){localStorage.removeItem(sessionKey);}
async function enter(result,view){
 if(result.expires_at && result.expires_at<=Date.now())throw new Error(t("登录已过期"));
 token=result.token;
 const [access,profile]=await Promise.all([api("panel/access"),api("me")]);
 if(signingOut||token!==result.token)return;
 role=profile.role;panelAccess=access.access;Loom.panelGate();
 document.querySelectorAll("[data-view]").forEach(b=>{if(b.dataset.view==="settings")b.hidden=!panelAccess;});
 applyDirectoryAccess(role==="player"?profile.directory_access:"detailed",true,profile.invite_access);
 configureAccountCreation();
 renderProfile(profile);el("actor-role").textContent=({root:t("服务器所有者"),admin:t("服务器管理员"),player:t("玩家")})[role];
 el("workspace").hidden=false;el("login-section").hidden=true;
 navigationId=result.navigationId||crypto.getRandomValues(new Uint32Array(4)).join("-");
 showView(view||savedView(history.state)||"overview","replace");
 const expires=result.expires_at||Date.now()+result.expires_in*1000;
 localStorage.setItem(sessionKey,JSON.stringify({token,role,expires_at:expires,navigationId}));
 clearTimeout(expireTimer);expireTimer=setTimeout(()=>{forgetSession();location.reload();},Math.max(0,expires-Date.now()));
 // A failed dashboard read must not invalidate a verified session.
 refresh().catch(()=>{if(!signingOut)el("updated").textContent=t("连接中断，自动重试");});
}
el("signup-open").onclick=()=>window.openSignup({
 register:body=>api("register",body),
 complete:username=>{
  el("username").value=username;
  el("password").value="";
  el("panel-login-error").hidden=true;
  el("password").focus();
  message(t("注册成功，请登录"));
 }
});
el("login").onsubmit=async e=>{
 e.preventDefault();
 const button=e.target.querySelector('[type="submit"]'),notice=el("panel-login-error");
 button.disabled=true;notice.hidden=true;
 try{await enter(await api("panel/login",{username:el("username").value,password:el("password").value}),"overview");el("password").value="";}
 catch(error){
  if(signingOut)return;
  const ban=banNotice(error.detail);
  notice.replaceChildren(element("strong","",ban?.title||error.message));
  if(ban?.reason)notice.append(element("p","",ban.reason));
  if(ban)notice.append(element("p","",ban.expiry));
  notice.hidden=false;
 }finally{button.disabled=false;}
};
const ticket=new URLSearchParams(location.hash.slice(1)).get("handoff");
if(ticket){forgetSession();history.replaceState(null,"",location.pathname);api("panel/exchange",{ticket}).then(result=>enter(result,"profile")).catch(e=>message(e.message,true));}
else {
 try {
  const saved=JSON.parse(localStorage.getItem(sessionKey)||"null");
  if(saved?.token && saved.expires_at>Date.now()){
   const restore=async()=>{
    if(signingOut||saved.expires_at<=Date.now()||token&&token!==saved.token)return;
    try{await enter(saved);}
    catch(error){
     if(signingOut||token!==saved.token)return;
     token="";
     el("workspace").hidden=true;
     el("login-section").hidden=false;
     if(error.status===401||error.status===403){forgetSession();return;}
     const notice=el("panel-login-error");
     notice.textContent=t("连接中断，自动重试");notice.hidden=false;
     setTimeout(()=>{
      if(!token&&!el("login-section").hidden&&localStorage.getItem(sessionKey)===JSON.stringify(saved))restore();
     },2000);
    }
   };
   restore();
  }else forgetSession();
 }catch{forgetSession();}
}
api("compatibility").then(data=>document.querySelectorAll("[data-build]").forEach(n=>n.textContent=data.version||"—")).catch(()=>{});
api("panel/branding").then(data=>document.querySelectorAll("[data-icp]").forEach(n=>n.textContent=data.icp)).catch(()=>{});
el("logout").addEventListener("click",async()=>{try{await api("logout",{});}catch{}finally{forgetSession();token="";location.reload();}});
let createRole,createScope;
let accountSearchRows=[],accountSearchSignature="",accountSearchHighlight="",accountSearchMatches=[],accountSearchIndex=-1,accountHighlightTimer;
const searchInput=el("account-search"),searchResults=el("account-search-results");

function hideAccountSearch(){
 searchResults.hidden=true;searchResults.replaceChildren();
 searchInput.setAttribute("aria-expanded","false");
 searchInput.removeAttribute("aria-activedescendant");
 accountSearchMatches=[];accountSearchIndex=-1;
}
function searchText(value){return (value||"").normalize("NFKC").toLocaleLowerCase();}
function searchScore(term,value){
 if(value===term)return 0;
 if(value.startsWith(term))return 1;
 if(value.includes(term))return 2;
 let position=0;
 for(const char of term){
  const next=value.indexOf(char,position);
  if(next<0)return Infinity;
  position=next+char.length;
 }
 return 3;
}
function showAccountSearch(){
 const terms=searchText(searchInput.value).trim().split(/\s+/).filter(Boolean);
 if(!terms.length||directoryAccess==="hidden"){hideAccountSearch();return;}
 accountSearchMatches=accountSearchRows.map(item=>{
  const name=searchText(item.name),nickname=searchText(item.nickname);
  return {item,score:terms.reduce((score,term)=>score+Math.min(searchScore(term,name),searchScore(term,nickname)),0)};
 }).filter(match=>Number.isFinite(match.score)).sort((a,b)=>a.score-b.score).map(match=>match.item);
 accountSearchIndex=-1;searchInput.removeAttribute("aria-activedescendant");
 searchResults.replaceChildren();
 for(const [index,item] of accountSearchMatches.entries()){
  const result=element("button","account-search-result");
  result.type="button";result.tabIndex=-1;result.id="account-suggestion-"+index;
  result.setAttribute("role","option");result.setAttribute("aria-selected","false");
  const avatar=element("span","avatar");showAvatar(avatar,item.avatar,item.nickname||item.name);
  const text=element("span","account-identity-names");
  text.append(element("strong","",item.nickname||item.name));
  if(item.nickname&&item.nickname!==item.name)text.append(element("small","",item.name));
  result.append(avatar,text);result.onclick=()=>focusAccount(item.name);
  searchResults.append(result);
 }
 if(!accountSearchMatches.length)searchResults.append(element("p","muted account-search-empty",t("没有匹配的账号")));
 searchResults.hidden=false;searchInput.setAttribute("aria-expanded","true");
}
function focusAccount(name){
 const catalog=rowCache.get("users"),row=catalog?.get(name)?.node;
 hideAccountSearch();
 if(!row)return;
 catalog.get(accountSearchHighlight)?.node.classList.remove("account-search-highlight");
 clearTimeout(accountHighlightTimer);
 accountSearchHighlight=name;
 void row.offsetWidth;
 row.classList.add("account-search-highlight");
 row.focus({preventScroll:true});
 row.scrollIntoView({block:"center",inline:"nearest",behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"instant":"smooth"});
 accountHighlightTimer=setTimeout(()=>{
  rowCache.get("users")?.get(name)?.node.classList.remove("account-search-highlight");
  accountSearchHighlight="";
 },4500);
}
searchInput.addEventListener("input",showAccountSearch);
searchInput.addEventListener("focus",showAccountSearch);
searchInput.addEventListener("keydown",event=>{
 if(event.key==="Escape"){hideAccountSearch();return;}
 if(!accountSearchMatches.length)return;
 if(event.key==="Enter"&&accountSearchIndex!==-1){
  event.preventDefault();focusAccount(accountSearchMatches[accountSearchIndex].name);return;
 }
 if(event.key!=="ArrowDown"&&event.key!=="ArrowUp")return;
 event.preventDefault();
 const delta=event.key==="ArrowDown"?1:-1;
 const size=accountSearchMatches.length;
 accountSearchIndex=accountSearchIndex===-1?(delta===1?0:size-1):(accountSearchIndex+delta+size)%size;
 [...searchResults.querySelectorAll('[role="option"]')].forEach((option,index)=>{
  option.setAttribute("aria-selected",String(index===accountSearchIndex));
  if(index===accountSearchIndex){searchInput.setAttribute("aria-activedescendant",option.id);option.scrollIntoView({block:"nearest"});}
 });
});
document.addEventListener("pointerdown",event=>{if(!el("account-search-box").contains(event.target))hideAccountSearch();});
function applyDirectoryAccess(level,force=false,inviteMode=inviteAccess){
 const next=directoryLevels.includes(level)?level:"hidden";
 if(!force&&next===directoryAccess&&inviteMode===inviteAccess)return;
 setInviteAccess(inviteMode);
 directoryAccess=next;
 const visible=next!=="hidden",detailed=next==="detailed";
 document.querySelectorAll('[data-view="accounts"]').forEach(item=>item.hidden=!visible&&inviteAccess==="hidden");
 const invitesOnly=!visible&&inviteAccess!=="hidden";
 el("accounts-grid").classList.toggle("invites-only",invitesOnly);
 el("accounts-title").textContent=t(invitesOnly?"注册授权码":"账号管理");
 el("accounts-title").nextElementSibling.hidden=invitesOnly;
 el("account-directory").hidden=el("account-count").hidden=!visible;
 el("account-activity-hint").hidden=!detailed;
 el("account-action-heading").hidden=!visible;
 el("accounts-grid").classList.toggle("accounts-readonly",role==="player");
 el("account-directory").classList.toggle("account-basic",!detailed);
 document.querySelectorAll("[data-account-detail]").forEach(column=>{column.hidden=!detailed;});
 rowCache.delete("users");el("users").replaceChildren();el("account-count").textContent="";
 accountSearchRows=[];accountSearchSignature="";accountSearchHighlight="";
 clearTimeout(accountHighlightTimer);
 el("account-search").value="";hideAccountSearch();
 if(!visible&&inviteAccess==="hidden"&&!el("view-accounts").hidden)showView("overview","replace");
}
function configureAccountCreation(){
 const canCreate=role==="root"||role==="admin";
 el("create-account-card").classList.toggle("creation-locked",!canCreate);
 el("create-fields").disabled=el("create-user-submit").disabled=!canCreate;
 el("create-account-lock").hidden=canCreate;
 el("create-role-hint").hidden=role!=="admin";
 el("create-account-hint").textContent=t(canCreate?"密码通过安全渠道交给使用者。":"需要管理员权限才能创建账号。");
 el("create-user-submit").querySelector(".account-lock").hidden=canCreate;
 const {control,input}=roleSwitch("player",role==="root",!canCreate);
 input.id="new-role";createRole=input;
 el("new-role-slot").replaceChildren(control);
 createScope=directorySwitch("basic");
 const scopeSlot=el("create-directory-access");
 scopeSlot.replaceChildren(createScope.field);
 const update=()=>{scopeSlot.hidden=!canCreate||input.checked;};
 input.onchange=update;update();
}
el("new-name").oninput=()=>el("new-name").setCustomValidity("");
el("create-user").addEventListener("submit",async e=>{
 e.preventDefault();
 const button=el("create-user-submit");
 if(button.disabled||(role!=="root"&&role!=="admin")||!validNewUsername(el("new-name")))return;
 button.disabled=true;
 try{
  const newRole=role==="root"&&createRole.checked?"admin":"player";
  const body={username:el("new-name").value,password:el("new-password").value,role:newRole};
  if(newRole==="player")body.directory_access=createScope.selected();
  await api("users",body);
  e.target.reset();configureAccountCreation();
  await refresh();message(t("账号已创建，请通过安全渠道告知使用者。"));
 }catch(error){message(error.message,true);}
 finally{button.disabled=role!=="root"&&role!=="admin";}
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
  const control = el("theme-mode");
  const rails = document.querySelectorAll(".theme-rail");
  const system = matchMedia("(prefers-color-scheme: dark)");
  const modes = ["system","light","dark"];
  const labels = {system:t("跟随系统"),light:t("亮色"),dark:t("暗色")};
  let mode = localStorage.getItem("appearance") || "dark";
  function paint() {
    document.documentElement.dataset.theme = mode === "system" ? (system.matches ? "dark" : "light") : mode;
    control.textContent = labels[mode];
    const dark = document.documentElement.dataset.theme === "dark";
    for(const rail of rails){
      rail.setAttribute("aria-checked",String(dark));
      rail.setAttribute("aria-label",labels.dark);
      rail.title = dark ? labels.light : labels.dark;
    }
    document.querySelector('meta[name="theme-color"]').content = dark ? "#0b0b0c" : "#faf9f5";
  }
  function choose(next){
    mode = next;
    localStorage.setItem("appearance",mode);
    paint();
  }
  control.onclick = () => choose(modes[(modes.indexOf(mode)+1)%3]);
  for(const rail of rails)rail.onclick = () => choose(document.documentElement.dataset.theme==="dark"?"light":"dark");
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


// Dot lettering shares the same grid at every resolution, without a font download.
;(() => {
 const glyphs={
  A:[14,17,17,31,17,17,17],E:[31,16,16,30,16,16,31],T:[31,4,4,4,4,4,4],
  H:[17,17,17,31,17,17,17],R:[30,17,17,30,20,18,17],L:[16,16,16,16,16,16,31],
  O:[14,17,17,17,17,17,14],M:[17,27,21,21,17,17,17]
 };
 const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
 svg.setAttribute('viewBox','0 0 59 7');
 [...'AETHERLOOM'].forEach((letter,x)=>glyphs[letter].forEach((mask,y)=>{
  for(let col=0;col<5;col++)if(mask&(16>>col)){
   const dot=document.createElementNS(svg.namespaceURI,'circle');
   dot.setAttribute('cx',6*x+col+.5);dot.setAttribute('cy',y+.5);dot.setAttribute('r',.375);
   dot.setAttribute('fill','currentColor');svg.append(dot);
  }
 }));
 el('dot-title').append(svg);

 const nav=el('launcher'),search=nav.querySelector('input'),list=nav.querySelector('.launch-list');
 const actions={overview:'服务器概况',instances:'共享房间',streams:'会话流',accounts:'账号管理',profile:'用户中心',preferences:'设置',settings:'面板设置'};
 const available=name=>!!document.querySelector('[data-view="'+name+'"]:not([hidden])');
 function filter(){
  list.replaceChildren();
  const query=search.value.trim().toLowerCase();
  for(const [name,title] of Object.entries(actions)){
   if(!available(name)||![t(title),name,title].some(s=>s.toLowerCase().includes(query)))continue;
   const item=element('button','',t(title));
   item.onclick=()=>{
    nav.close();
    if(available(name))showView(name);
   };
   list.append(item);
  }
  if(!list.childElementCount)list.append(element('p','muted',t('没有匹配的页面')));
 }
 function launch(){
  if(!token||el('workspace').hidden||document.querySelector('dialog[open]'))return;
  search.value='';filter();nav.showModal();search.focus();
 }
 el('jump').onclick=launch;
 search.oninput=filter;
 nav.addEventListener('click',e=>{if(e.target!==nav)return;
  const b=nav.getBoundingClientRect();
  if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)nav.close();
 });
 nav.addEventListener('keydown',e=>{
  if(e.isComposing)return;
  if(e.key==='Enter'&&e.target===search){e.preventDefault();list.querySelector('button')?.click()}
  if(e.key==='ArrowDown'||e.key==='ArrowUp'){
   e.preventDefault();
   const items=[search,...list.querySelectorAll('button')];
   items[(items.indexOf(document.activeElement)+(e.key==='ArrowDown'?1:-1)+items.length)%items.length].focus();
  }
 });
 document.addEventListener('keydown',e=>{
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&!el('workspace').hidden){
   e.preventDefault();if(nav.open)nav.close();else launch();
  }
 });
 const reduced=matchMedia('(prefers-reduced-motion: reduce)');
 document.addEventListener('pointermove',e=>{
  if(reduced.matches||e.pointerType==='touch')return;
  const card=e.target.closest('.surface,.metric,.quick-actions>button,.login-submit');
  if(!card)return;
  const box=card.getBoundingClientRect();
  card.style.setProperty('--px',e.clientX-box.left+'px');
  card.style.setProperty('--py',e.clientY-box.top+'px');
 });
 document.addEventListener('pointerdown',e=>{
  const button=e.target.closest('button:enabled');
  if(!button||reduced.matches||!button.animate)return;
  button.animate([{scale:'1'},{scale:'.958',offset:.32},{scale:'1.012',offset:.75},{scale:'1'}],{duration:265,easing:'ease-out'});
 });
})();
