"use strict";
let inviteAccess="hidden", inviteGeneration=0, inviteClock=0;
let inviteSignature="", inviteScope, inviteSubmitting=false;
const inviteLabels={hidden:"不可见",basic:"基础",detailed:"详细"};
const grantLabels={hidden:"不可见",view_all:"全部可见",view_selected:"部分可见",manage:"可操作",limited:"限次创建"};

function setPermanentAccess(allowed){
 const fields=el("invite-form").elements;
 fields.forever.parentElement.hidden=!allowed;
 fields.forever.disabled=!allowed;
 if(!allowed)fields.forever.checked=false;
 for(const field of ["days","hours","minutes"])fields[field].disabled=fields.forever.checked;
}

function setInviteAccess(mode="hidden"){
 setPermanentAccess(false);
 inviteAccess=mode;
 inviteGeneration++;
 inviteSignature="";
 el("invite-tools").hidden=mode==="hidden";
 el("invite-rows").replaceChildren();
 el("invite-fields").disabled=true;
 if(mode==="hidden")return;
 if(!inviteScope){
  inviteScope=directorySwitch("basic");
  el("invite-scope").append(inviteScope.field);
  const form=el("invite-form");
  form.elements.forever.onchange=()=>setPermanentAccess(!form.elements.forever.disabled);
  form.onsubmit=issueInvite;
 }
}

async function issueInvite(event){
 event.preventDefault();
 const fields=event.target.elements;
 if(inviteSubmitting||el("invite-fields").disabled)return;
 const minutes=Number(fields.days.value)*1440+Number(fields.hours.value)*60+Number(fields.minutes.value);
 const permanent=!fields.forever.disabled&&fields.forever.checked;
 if(!permanent&&(minutes<1||minutes>36500*1440)){
  message(t("有效期须在 1 分钟至 36500 天之间"),true);
  return;
 }
 const body={uses:Number(fields.uses.value),minutes:permanent?null:minutes,
             note:fields.note.value,directory_access:inviteScope.selected()};
 inviteSubmitting=true;
 el("invite-submit").disabled=true;
 try{
  const created=await api("panel/invites",body);
  fields.note.value="";
  await refreshInvites();
  const row=el("invite-"+created.id);
  if(row){
   row.scrollIntoView({block:"nearest",behavior:"smooth"});
   row.classList.add("invite-fresh");
  }
  message(t("授权码已生成"));
 }catch(error){message(error.message,true);}
 finally{inviteSubmitting=false;el("invite-submit").disabled=false;}
}

function inviteCell(row,text){
 const cell=element("td","",text);
 row.append(cell);
 return cell;
}
function inviteTime(){
 const now=(Date.now()+inviteClock)/1000;
 let expired=false;
 for(const time of document.querySelectorAll("#invite-rows time")){
  const seconds=Math.ceil(Number(time.dataset.until)-now);
  if(seconds<=0){
   time.closest("tr").remove();
   expired=true;
   continue;
  }
  const parts=[Math.floor(seconds/86400),Math.floor(seconds/3600)%24,Math.floor(seconds/60)%60,seconds%60];
  const clock=parts.slice(1).map(n=>String(n).padStart(2,"0")).join(":");
  time.textContent=(parts[0]?parts[0]+" "+t("天")+" ":"")+clock;
  time.classList.toggle("invite-soon",seconds<3600);
 }
 if(expired){
  inviteSignature="";
  refreshInvites().catch(error=>message(error.message,true));
 }
}
setInterval(inviteTime,1000);

function deleteInvite(item){
 const modal=element("dialog","account-modal invite-delete"),form=element("form");
 const danger=element("span","invite-danger","Danger Zone");
 const title=element("h2","",t("删除授权码？"));
 const code=element("strong","invite-code",item.code);
 const note=element("p","muted",t("删除后立即失效，已注册的账号仍可使用。"));
 const error=element("p","dialog-error");
 const {actions,submit}=accountModalActions(modal,"确认删除","invite-remove");
 form.append(danger,title,code,note,error,actions);
 modal.append(form);
 modal.onclose=()=>modal.remove();
 form.onsubmit=async event=>{
  event.preventDefault();
  if(submit.disabled)return;
  submit.disabled=true;
  try{
   await api("panel/invites/"+item.id,undefined,"DELETE");
   modal.close();
   await refreshInvites();
  }catch(e){error.textContent=e.message;}
  finally{submit.disabled=false;}
 };
 openAccountModal(modal);
}

function renderInvite(item,writable){
 const row=element("tr","invite-record");
 const code=element("div","invite-value");
 if(item.redacted){
  const mask=element("span","invite-redacted");
  mask.setAttribute("role","img");
  mask.setAttribute("aria-label",t("授权码已隐藏"));
  mask.append(lockIcon());
  code.append(mask);
 }else{
  row.id="invite-"+item.id;
  const copy=element("button","invite-copy","⧉");
  copy.type="button";
  copy.title=t("复制授权码");
  copy.setAttribute("aria-label",copy.title);
  copy.onclick=async()=>{
   try{
    await navigator.clipboard.writeText(item.code);
    copy.textContent="✓";
    setTimeout(()=>copy.textContent="⧉",1600);
   }catch{message(t("复制失败，请手动复制"),true);}
  };
  code.append(element("strong","invite-code",item.code),copy);
 }
 inviteCell(row).append(code);
 inviteCell(row).append(element("span","badge accent",String(item.remaining)));
 const expiry=inviteCell(row);
 if(item.expires_at){
  const time=element("time");
  time.dataset.until=item.expires_at;
  const date=new Date(item.expires_at*1000);
  time.dateTime=date.toISOString();
  expiry.append(time,element("small","",date.toLocaleString(document.documentElement.lang)));
 }else expiry.append(element("span","badge success",t("永久有效")));
 inviteCell(row,item.note||"—").className="invite-note";
 inviteCell(row).append(element("strong","invite-creator",item.creator));
 inviteCell(row,t(inviteLabels[item.directory_access]));
 if(writable&&item.redacted)inviteCell(row).append(lockIcon());
 else if(writable){
  const remove=element("button","invite-remove compact",t("删除"));
  remove.type="button";
  remove.onclick=()=>deleteInvite(item);
  inviteCell(row).append(remove);
 }
 const headings=["授权码","剩余次数","有效期","备注","创建者","账号面板可见范围","Danger Zone"];
 Array.from(row.cells).forEach((cell,index)=>cell.dataset.label=t(headings[index]));
 return row;
}

async function refreshInvites(){
 if(inviteAccess==="hidden"||el("view-accounts").hidden)return;
 const serial=++inviteGeneration;
 let result;
 try{result=await api("panel/invites");}
 catch(error){
  if(serial!==inviteGeneration)return;
  if(error.status!==404)throw error;
  applyDirectoryAccess(directoryAccess,true,"hidden");
  return;
 }
 if(serial!==inviteGeneration)return;
 inviteClock=result.server_time*1000-Date.now();
 const {mode,items,quota}=result;
 const permanent=result.can_issue_permanent===true;
 const signature=JSON.stringify([mode,items,quota,permanent]);
 if(signature===inviteSignature)return;
 inviteSignature=signature;
 inviteAccess=mode;
 const writable=mode==="manage"||mode==="limited";
 const locked=!writable||mode==="limited"&&quota===0;
 setPermanentAccess(permanent);
 el("invite-fields").disabled=locked;
 const heading=el("invite-state");
 heading.replaceChildren();
 if(locked)heading.append(lockIcon());
 heading.append(document.createTextNode(!writable?t("无权限"):mode==="limited"?t("剩余创建次数")+" · "+quota:t(grantLabels[mode])));
 el("invite-danger").hidden=!writable;
 el("invite-count").textContent=items.length;
 const rows=items.map(item=>renderInvite(item,writable));
 if(!items.length){
  const row=element("tr");
  const cell=inviteCell(row);
  cell.colSpan=writable?7:6;
  cell.append(element("p","muted",t("暂无活动授权码")));
  rows.push(row);
 }
 el("invite-rows").replaceChildren(...rows);
 inviteTime();
}

function inviteSwitch(values,selected,change){
 const bar=element("div","invite-switch");
 const group="invite-mode-"+(++directorySwitchCount);
 for(const [key,text] of Object.entries(values)){
  const label=element("label"),input=element("input");
  input.type="radio";input.name=group;input.value=key;input.checked=key===selected;
  input.onchange=()=>{if(input.checked)change(key);};
  label.append(input,element("span","",t(text)));
  bar.append(label);
 }
 return bar;
}

function attachInviteGrant(item,before){
 const section=element("section","invite-grant");
 const open=element("button","secondary",t("授权码权限"));
 open.type="button";
 const summary=element("span","badge");
 section.append(open,summary);
 before.before(section);
 const path="panel/invite-grants/"+encodeURIComponent(item.name);
 api(path).then(grant=>summary.textContent=t(grantLabels[grant.mode])).catch(()=>summary.hidden=true);
 open.onclick=async()=>{
  open.disabled=true;
  try{
   const [grant,listing]=await Promise.all([api(path),api("panel/invites")]);
   const {modal,form}=accountModal("授权码权限",item,"invite-access-dialog");
   let level=grant.mode.startsWith("view")?"view":grant.mode==="hidden"?"hidden":"operate";
   let view=grant.mode==="view_selected"?"view_selected":"view_all";
   let operation=grant.mode==="limited"?"limited":"manage";
   const modeSwitch=inviteSwitch({hidden:"不可见",view:"可见",operate:"可操作"},level,key=>{level=key;update();});
   const viewSwitch=inviteSwitch({view_all:"全部可见",view_selected:"部分可见"},view,key=>{view=key;update();});
   const operateSwitch=inviteSwitch({manage:"管理全部",limited:"限次创建"},operation,key=>{operation=key;update();});
   const quota=element("label","field",t("剩余创建次数")),count=element("input");
   count.type="number";count.min=1;count.max=2147483647;count.required=true;
   count.value=grant.mode==="limited"?grant.quota:1;
   quota.append(count);
   const choices=element("section","invite-pick"),toolbar=element("div","invite-picker-actions");
   const help=element("p","muted");
   const ids=new Set(grant.selected);
   const boxes=[];
   for(const [text,checked] of [["全选",true],["全不选",false]]){
    const button=element("button","compact",t(text));
    button.type="button";
    button.onclick=()=>boxes.forEach(box=>box.checked=checked);
    toolbar.append(button);
   }
   choices.append(toolbar);
   for(const entry of listing.items){
    const row=element("label","invite-pick-row"),box=element("input");
    box.type="checkbox";box.value=entry.id;box.checked=ids.has(entry.id);
    boxes.push(box);
    row.append(box,element("strong","invite-code",entry.code),element("span","muted",entry.note||entry.creator));
    choices.append(row);
   }
   if(!boxes.length)choices.append(element("p","muted",t("暂无活动授权码")));
   function update(){
    viewSwitch.hidden=level!=="view";
    operateSwitch.hidden=level!=="operate";
    choices.hidden=level!=="view"||view!=="view_selected";
    count.disabled=quota.hidden=level!=="operate"||operation!=="limited";
    help.textContent=t(level==="hidden"?"隐藏授权码入口。":level==="view"?
      (view==="view_selected"?"仅显示已勾选的码值，其余授权码仍展示基本信息。新增码默认遮挡。":"可查看并复制所有当前和未来的授权码。"):
      (operation==="limited"?"每生成一个码消耗一次额度，仅可管理自己创建的码。":"可创建、查看和删除所有授权码。"));
   }
   update();
   const error=element("p","dialog-error");
   const {actions,submit}=accountModalActions(modal,"保存权限","primary");
   form.append(modeSwitch,viewSwitch,operateSwitch,help,quota,choices,error,actions);
   form.onsubmit=async event=>{
    event.preventDefault();
    const mode=level==="hidden"?"hidden":level==="view"?view:operation;
    const body={mode};
    if(mode==="limited")body.quota=Number(count.value);
    if(mode==="view_selected")body.selected=boxes.filter(box=>box.checked).map(box=>box.value);
    submit.disabled=true;
    try{
     await api(path,body,"PUT");
     summary.textContent=t(grantLabels[mode]);
     modal.close();
    }catch(e){error.textContent=e.message;}
    finally{submit.disabled=false;}
   };
   openAccountModal(modal);
  }catch(error){summary.textContent=error.message;}
  finally{open.disabled=false;}
 };
}
