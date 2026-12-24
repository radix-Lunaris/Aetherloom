"use strict";
window.WorldTools=(()=>{
 const tr=s=>Loom.tr(s);
 const n=(tag,text,cls)=>node(tag,text,cls);
 function action(label,handler,cls=""){
  const b=button(tr(label),handler);if(cls)b.className=cls;return b;
 }
 const title="托管存档清理|Managed saves|管理セーブの整理";
 const labels={
  cancel:"取消|Cancel|キャンセル",export:"导出|Export|書き出す",del:"删除|Delete|削除",
  browse:"选择目录|Browse|フォルダー",next:"完成|Done|完了"
 };
 function field(text,control){
  const lab=n("label",tr(text),"cx-field");lab.append(control);return lab;
 }
 function ask(text){
  return Loom.confirmBox(tr("请确认操作|Confirm action|操作の確認"),text);
 }
 function edit({title,value="",label=title,help,check,ok="保存|Save|保存",choices,number,folder,cover,alt}){
  return new Promise(resolve=>{
   const {d,main}=Loom.dialog(tr(title),"AETHERLOOM   /   "+(folder?"EXPORT":"WORLD"));
   d.classList.add("wt-edit");
   const form=n("form"),control=n(choices?"select":"input"),actions=n("div",null,"wt-actions");
   let result=null;
   if(choices)choices.forEach(item=>control.add(new Option(item.name+" · "+item.id,item.name)));
   else {
    control.type=number?"number":"text";control.required=true;
    if(number){control.min="0";control.step="1";}else control.maxLength=folder?1024:80;
   }
   control.value=value;
   if(cover){
    const preview=n("div",null,"wt-preview"),image=n("img");
    image.alt="";image.src=cover;preview.append(image,n("strong",value));form.append(preview);
   }
   if(help)form.append(n("p",folder?tr(help):help));
   form.append(field(label,control));
   if(folder)form.append(action(labels.browse,async()=>{
    const path=await call("managed_cleanup",{op:"folder"});if(path)control.value=path;
   },"wt-browse"));
   if(check){
    const c=n("input");c.type="checkbox";c.required=true;
    const l=n("label",null,"wt-check");l.append(c,n("span",tr(check)));form.append(l);
   }
   actions.append(action(labels.cancel,()=>d.close()));
   if(alt){const secondary=action(alt,()=>{});secondary.type="submit";secondary.value="alt";actions.append(secondary)}
   const submit=action(ok,()=>{},"primary");submit.type="submit";actions.append(submit);
   if(alt)actions.insertBefore(submit,actions.children[1]);
   form.onsubmit=e=>{
    e.preventDefault();
    if(!control.value.trim())return control.focus();
    result={value:control.value.trim(),alt:e.submitter?.value==="alt"};d.close();
   };
   form.append(actions);main.append(form);control.focus();
   if(control.type==="text")control.select();
   d.addEventListener("close",()=>resolve(result),{once:true});
  });
 }
 async function publish(world){
  const root=state.root,version=state.version,role=state.role;
  const result=await edit({title:"发布共享世界|Publish shared world|共有ワールドを公開",label:"共享房间名称",
    value:world.world_name.slice(0,80),cover:world.icon,ok:"发布",help:version+" · "+(state.roles[role]?.name||""),
    check:"我已确认存档版本和当前游戏角色匹配|I checked the game version and player identity|バージョンとプレイヤーを確認しました"});
  if(!result)return;
  if(root!==state.root||version!==state.version||role!==state.role)return toast(tr("实例或角色已变化，请刷新|Profile changed. Refresh first.|再読み込みしてください"));
  await call("publish",{name:result.value,world:world.folder,confirmed:true});
 }
 async function prune(world){
  const result=await edit({title:"区块清理",label:"区块 InhabitedTime 阈值",value:"0",number:true,help:world.world_name,
    ok:"仅预览|Preview|プレビュー",alt:"生成清理副本|Create cleaned copy|整理したコピーを作成"});
  if(result)await call("prune",{world:world.folder,threshold:result.value,copy:result.alt});
 }
 async function invoke(op,body={}){
  const reply=await window.pywebview.api.invoke("managed_cleanup",{op,...body});
  if(reply.error)throw Error(reply.error);return reply.value;
 }
 let checked=false,opening=false;
 function startup(){
  if(!checked&&!opening&&!state.busy&&state.user&&!state.cleanup_muted&&!state.login_pending&&!state.room_restore_pending
     &&!state.task?.active&&!document.querySelector("dialog[open]"))open(false);
 }
 async function open(manual=true){
  if(opening)return;
  checked=true;opening=true;
  let rows=[],selected=new Set(),busy=false,finished=false,modal,notice="",folder="";
  const actor=state.user?.name;
  const mute=n("input");mute.type="checkbox";mute.checked=!!state.cleanup_muted;
  mute.onchange=async()=>{
   try{await invoke("mute",{muted:mute.checked})}catch(e){mute.checked=!mute.checked;modal.d.querySelector(".cx-error").textContent=e.message}
  };
  function show(){
   modal=Loom.dialog(tr(title),"STORAGE   /   LOCAL");
   modal.d.classList.add("wt-cleanup");
   modal.d.oncancel=e=>{if(busy)e.preventDefault()};
   modal.d.addEventListener("close",()=>{opening=false;invoke("clear").catch(()=>{})},{once:true});
  }
  function lock(flag){
   busy=flag;modal.d.querySelector(".cx-x").disabled=flag;
  }
  async function run(exporting){
   const picked=rows.filter(row=>selected.has(row.key));
   if(busy||!picked.length)return;
   const count=picked.length+" · "+bytes(picked.reduce((s,r)=>s+r.size,0));
   if(exporting){
    const choice=await edit({title:"导出并移除|Export and remove|書き出して削除",folder:true,value:folder,
      help:"每个世界单独保存为 ZIP，校验通过后移除对应本地副本。|One ZIP per world. Local copies are removed after verification.|ZIP を個別に保存し、確認後にローカルコピーを削除します。",
      label:"导出目录|Destination|出力先",ok:"导出并移除|Export and remove|書き出して削除"});
    if(!choice)return;folder=choice.value;
   }else if(!await Loom.confirmBox(tr("永久删除本地副本？|Delete local copies permanently?|ローカルコピーを完全に削除しますか？"),
    count+"\n"+picked.slice(0,4).map(r=>r.instance+" / "+r.name).join("\n")+(picked.length>4?"\n…":"")+"\n\n"+
    tr("此操作无法撤销。|This cannot be undone.|元に戻せません。")))return;
   const pending=!exporting&&picked.some(r=>r.pending);
   if(pending&&!await Loom.confirmBox(tr("丢弃未同步进度？|Discard unsynced progress?|未同期の進行状況を破棄しますか？"),
      tr("所选副本中有尚未同步的存档，删除后无法从云端找回。建议取消，改用导出。|These saves include unsynced progress. Cancel and export to keep it.|未同期のデータがあります。保存するにはキャンセルして書き出してください。")))return;
   if(!modal.d.open||state.user?.name!==actor)return;
   lock(true);
   const track=n("progress"),caption=n("p"),headline=n("strong",tr(exporting?"压缩并校验|Packing and verifying|圧縮と検証":"移除本地副本|Removing copies|コピーを削除中"));
   track.max=100;
   modal.main.replaceChildren(headline,track,caption);
   let reading=false;
   const timer=setInterval(async()=>{
    if(reading)return;reading=true;
    try{
     const p=await invoke("progress");
     if(p.total){track.value=p.percent;caption.textContent=p.index+" / "+p.total+"　"+p.name+"　"+p.percent+"%"}
    }catch{}finally{reading=false}
   },150);
   try{
    const report=await invoke(exporting?"export":"delete",{keys:picked.map(r=>r.key),confirmed:true,discard_pending:pending,folder});
    track.value=100;
    notice=tr("已完成|Completed|完了")+" "+report.done.length+" / "+picked.length+(exporting&&report.done.length?" · "+folder:"");
    finished=true;
    modal.d.querySelector(".cx-error").textContent=report.errors.join("\n");
    rows=[];selected.clear();
    rows=await invoke("scan");
    if(!rows.length&&!report.errors.length){toast(notice);modal.d.close();return}
   }catch(e){modal.d.querySelector(".cx-error").textContent=e.message}
   finally{clearInterval(timer);lock(false);if(modal.d.open)render()}
  }
  function render(){
   const info=n("div",null,"wt-info"),tools=n("div",null,"wt-tools"),list=n("div",null,"wt-list"),
    summary=n("strong"),foot=n("div",null,"wt-foot"),actions=n("div",null,"wt-actions");
   const del=action(finished?"继续删除|Delete more|続けて削除":labels.del,()=>run(false),"cx-danger");
   const out=action(finished?"继续导出|Export more|続けて書き出す":labels.export,()=>run(true),"primary");
   const skip=action(finished||!rows.length?labels.next:"跳过|Skip|スキップ",()=>modal.d.close());
   const reminder=n("label",null,"wt-check");reminder.append(mute,n("span",tr("不再主动询问|Don't ask on startup|起動時に確認しない")));
   const tail=n("div",null,"wt-tail");tail.append(reminder,skip);
   const inputs=[];
   function update(){
    inputs.forEach(([c,row])=>{c.checked=selected.has(row.key)});
    const chosen=rows.filter(r=>selected.has(r.key));
    summary.textContent=chosen.length+" / "+rows.length+"　·　"+bytes(chosen.reduce((s,r)=>s+r.size,0));
    del.disabled=!chosen.length;out.disabled=!chosen.length;
   }
   if(!modal.d.querySelector(".cx-error").textContent&&state.user)info.append(n("p",tr(rows.length?"云端已删除，以下副本仍占用本机空间。|These local copies remain after cloud deletion.|クラウドで削除済みのローカルコピーです。":"没有发现可清理的托管存档。|No retired saves found.|整理対象はありません。")));
   if(notice)info.prepend(n("strong",notice));
   if(rows.length){
    tools.append(summary,action("全选|Select all|すべて選択",()=>{selected=new Set(rows.map(r=>r.key));update()}),
     action("清空选择|Clear selection|選択解除",()=>{selected.clear();update()}));
    for(const row of rows){
     const block=n("label",null,"wt-row"),c=n("input"),img=n("img"),meta=n("div");
     img.alt="";img.src=row.cover||"mark.png";c.type="checkbox";
     c.onchange=()=>{if(c.checked)selected.add(row.key);else selected.delete(row.key);update()};
     inputs.push([c,row]);
     const played=new Date(row.last_played*1000);
     const date=row.last_played&&Number.isFinite(played.getTime())
      ? tr("上次保存|Last saved|最終保存")+" · "+played.toLocaleString(document.documentElement.lang||undefined)
      : "";
     const location=n("small",row.path);
     location.title=row.path;
     meta.append(n("strong",row.name),n("span",row.instance+(date?" · "+date:"")),location);
     if(row.pending)meta.append(n("em",tr("未完成同步 · 建议先导出|Unfinished sync · Export recommended|同期未完了・書き出し推奨")));
     block.append(c,img,meta,n("span",bytes(row.size),"wt-size"));list.append(block);
    }
    actions.append(del,out);
   }
   foot.append(actions,tail);
   modal.main.replaceChildren(info,...(rows.length?[tools,list]:[]),foot);update();
  }
  try{
   if(manual){show();lock(true);modal.main.append(n("p",tr("正在核对已登记实例与云端存档…|Checking registered instances…|登録済みのセーブを確認中…")),n("progress"))}
   if(!state.user){
    if(!manual){opening=false;return}
    notice=tr("登录后可核对存档。|Sign in to check saves.|ログインして確認してください。");
   }else rows=await invoke("scan");
   if(!manual){
    if(!rows.length||state.user?.name!==actor){opening=false;return}
    if(document.querySelector("dialog[open]")||state.task?.active){opening=false;checked=false;return}
    show();
   }
   if(modal.d.open){lock(false);render()}
  }catch(e){
   if(manual&&modal){lock(false);modal.d.querySelector(".cx-error").textContent=e.message;render()}
   else opening=false;
  }
 }
 return {ask,edit,open,startup,publish,prune};
})();
