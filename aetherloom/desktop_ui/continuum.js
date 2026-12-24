"use strict";
window.Loom=(()=>{
 const desktop=!!document.getElementById("quick-room");
 const loc=(z,e,j)=>({en:e,ja:j})[document.documentElement.lang.slice(0,2)]||z;
 const tr=s=>s.includes("|")?loc(...s.split("|")):window.AetherloomI18n.t(s);
 const n=(tag,text,cls)=>{const x=document.createElement(tag);if(cls)x.className=cls;if(text!=null)x.textContent=text;return x};
 const say=s=>desktop?toast(s):message(s,true);
 const btn=(label,run,cls="")=>{
  const b=n("button",tr(label),cls); b.type="button";
  b.onclick=async event=>{
   event.stopPropagation();if(b.disabled)return;b.disabled=true;
   try{await run(b)}catch(e){const box=b.closest("dialog")?.querySelector(".cx-error");if(box)box.textContent=e.message;else say(e.message)}
   finally{b.disabled=false}
  };return b
 };
 const bridge=async body=>{
  const result=await window.pywebview.api.invoke("continuum",body);
  if(result.error)throw Error(result.error);return result.value;
 };
 const request=(r,op,data,method=data?"POST":"GET")=>desktop?bridge({room:r.id,op,data,method}):api("rooms/"+r.id+"/"+op,data,method);
 const time=x=>x?new Date(x).toLocaleString(document.documentElement.lang):"—";
 const fmt=x=>{let unit=0;while(x>=1024&&unit<4){x/=1024;unit++}return x.toFixed(unit?1:0)+" "+["B","KiB","MiB","GiB","TiB"][unit]};
 const duration=x=>Math.floor(x/3600)+"h "+Math.floor(x/60)%60+"m "+Math.floor(x%60)+"s";
 function dialog(title,kicker="AETHERLOOM　 /　 CONTINUUM"){
  const d=n("dialog",null,"cx-dialog"),header=n("header"),main=n("div",null,"cx-body");
  const close=btn("×",()=>d.close(),"cx-x");close.ariaLabel=tr("关闭");
  header.append(n("small",kicker),n("h2",title),close);
  d.append(header,n("div",null,"cx-error"),main);document.body.append(d);
  d.addEventListener("close",()=>d.remove(),{once:true});d.showModal();
  return {d,main}
 }
 function confirmBox(title,text){
  return new Promise(resolve=>{
   const {d,main}=dialog(title,"AETHERLOOM　 /　 CONFIRM");
   main.append(n("p",text),bar(btn("取消",()=>d.close()),btn("确认",()=>d.close("yes"),"primary")));
   d.onclose=()=>resolve(d.returnValue==="yes");
  })
 }
 function bar(...children){const x=n("div",null,"cx-bar");x.append(...children);return x}
 function cell(a,b){const x=n("div",null,"cx-stat");x.append(n("small",tr(a)),n("strong",String(b)));return x}
 function field(label,x){const a=n("label",tr(label),"cx-field");a.append(x);return a}
 function input(type,value){const i=n("input");i.type=type;i.value=value;return i}
 function select(values,selected){
  const x=n("select");for(const [k,v] of Object.entries(values))x.add(new Option(tr(v),k));x.value=selected;return x
 }
 const labels={
 publish:"创建世界并发布存档|Published the world|ワールドを公開",commit:"同步完成|Saved|同期完了",host:"开始托管|Hosting started|ホスト開始",join:"加入世界|Joined|参加",
 left:"离开世界|Left|退出",saved_exit:"结束游戏|Session ended|プレイ終了",interrupted:"异常断开|Disconnected|切断",candidate:"提交恢复候选|Recovery submitted|復旧候補を提出",
 restore:"恢复存档|Restored|復元",discard:"放弃候选|Discarded|候補を破棄",rules:"修改游戏规则|Changed rules|ルール変更",pin:"固定版本|Pinned|固定",unpin:"取消固定|Unpinned|固定解除"
 };
 async function activity(r,box){
  let offset=0;const data=await request(r,"activity?offset=0");
  const total=Object.values(data.stats).reduce((a,v)=>a+v.count,0);
  box.append(bar(cell("世界运行|World time|稼働時間",duration(data.uptime)),cell("托管次数|Sessions|回数",total),cell("创建时间|Created|作成",time(data.created))));
  for(const [name,s] of Object.entries(data.stats)){
   const row=n("div",null,"cx-line");
   const label=n("b",name);
   if(s.last_role && s.last_epoch===data.epoch){
    const prefix=s.online?tr("在线|Online|オンライン"):tr("最近一局|Last session|直近の回");
    label.append(n("small",prefix+" · "+(s.last_role==="host"?"Host":"Player"),"cx-role cx-"+s.last_role));
   }
   const split=n("div",null,"cx-playtime");
   if(s.count)split.append(n("small",tr("累计托管|Hosted|ホスト累計")+" · "+duration(s.host)+" × "+s.count));
   if(s.plays||s.seconds>s.host)split.append(n("small",tr("累计参与|Joined|参加累計")+" · "+duration(s.player??s.seconds-s.host)+(s.plays?" × "+s.plays:"")));
   row.append(label,n("span",duration(s.seconds)),split);box.append(row)
  }
  const feed=n("div",null,"cx-feed"),more=btn("加载更多|Load more|さらに表示",async()=>append((await request(r,"activity?offset="+offset)).items));
  function append(items){
   for(const e of items){
    const row=n("div",null,"cx-entry"), pic=n("span",e.actor[0]?.toUpperCase(),"cx-initial");
    pic.replaceChildren(window.accountPortraits.image(e.avatar));
    const info=n("div"); info.append(n("b",(e.nickname||e.actor)+"  ·  "+tr(labels[e.kind]||e.kind)),n("small",time(e.stamp)+(e.detail.size!=null?"  ·  "+fmt(e.detail.size):"")));
    row.append(pic,info);feed.append(row)
   }
   offset+=items.length;more.hidden=items.length<50
  }
  append(data.items);box.append(feed,more)
 }
 async function historyPage(r,box,d){
  const data=await request(r,"versions"),head=data.items.find(v=>v.current);
  const refresh=async()=>{box.replaceChildren();await historyPage(r,box,d);if(desktop)refreshRooms();else refreshPanel()};
  const candidates=data.items.filter(v=>v.candidate);
  if(r.state==="recovery_required"||candidates.length||desktop&&(state.pending_rooms?.includes(r.id)||state.legacy_pending?.includes(r.id))){
   const warning=n("section",null,"cx-warning");
   warning.append(n("b",tr("存档恢复中心|Recovery center|復旧センター")),n("p",[
    "Host · "+(data.last_host||"—"),tr("最后活动|Last activity|最終活動")+" "+time(data.last_seen*1000),
    tr("最后保存|Last save|最終保存")+" "+time(head?.stamp)].join("  /  ")));
   if(data.last_seen&&head?.stamp&&data.last_seen*1000>head.stamp)warning.append(n("p",tr("可能未同步|Potentially unsaved|未同期の可能性")+" ≈ "+duration(data.last_seen-head.stamp/1000)));
   if(!candidates.length)warning.append(n("p",data.manage?tr("暂无恢复候选"):tr("可联系房主检查恢复候选|Contact the owner to review copies|管理者に候補の確認を依頼")));
   if(desktop){
    const ops=bar(btn("继续等待|Wait|待機",()=>d.close()));
    if((state.pending_rooms?.includes(r.id)||state.legacy_pending?.includes(r.id)))ops.append(btn("离线恢复检查",async()=>{
      if(await confirmBox(tr("离线恢复检查"),tr("创建独立副本进行离线检查并提交恢复候选？"))){d.close();call("recovery",{room:r.id,inspection:true})}
    }));
    if(["idle","recovery_required"].includes(r.state)&&head?.available)ops.append(btn("从云端继续|Continue from cloud|クラウドから再開",()=>{d.close();online(r.id)},"primary"));
    warning.append(ops)
   }
   box.append(warning)
  }
  if(data.manage){
   const form=n("details",null,"cx-retain"),p=data.policy;
   form.append(n("summary",tr("历史保留策略|History retention|履歴の保持")+" · "+p.count));
   const mode=select({"1":"极简 · 1|Minimal · 1|最小 · 1","3":"标准 · 3|Standard · 3|標準 · 3","5":"安全 · 5|Extended · 5|安全 · 5",custom:"自定义"},!p.days&&!p.mib&&[1,3,5].includes(p.count)?p.count:"custom");
   const count=input("number",p.count),days=input("number",p.days),mib=input("number",p.mib);
   const more=bar(field("版本数|Copies|世代数",count),field("天数|Days|日数",days),field("MiB",mib));
   mode.onchange=()=>more.hidden=mode.value!=="custom";mode.onchange();
   form.append(mode,more,n("small",tr("含当前版本。天数和容量填 0 不限制，固定和待审核副本单独保护。|Includes current. Zero disables age or size limits. Pins and candidates are protected.|現行を含む。日数・容量の0は無制限。固定・審査中は保護。")),btn("保存",async()=>{
    if(!await confirmBox(tr("保存"),tr("超出策略的历史可能被回收，是否继续？|Older history may be collected. Continue?|古い履歴が削除される可能性があります。続行しますか？")))return;
    await request(r,"retention",mode.value==="custom"?{count:+count.value,days:+days.value,mib:+mib.value}:{count:+mode.value},"PUT");await refresh()
   }));box.append(form)
  }
  for(const v of [...data.items].sort((a,b)=>b.candidate-a.candidate||Number(b.current)-Number(a.current))){
   if(v.kind==="discarded"||v.kind==="retired")continue;
   const x=n("article",null,"cx-version");
   const kind=v.candidate?tr("待审核|Pending review|承認待ち"):v.current?tr("云端最新|Current|最新"):v.rollback?tr("回退保护|Rollback copy|復元用"):tr("历史版本|History|履歴");
   x.append(n("b",kind+(v.pinned?"  ◆":"")+"　"+v.actor),n("small",time(v.stamp)+" · "+v.vid.slice(0,9)+" ← "+(v.parent?.slice(0,9)||"—")));
   x.append(bar(cell("存档大小|Size|容量",fmt(v.size)),cell("增量|Delta|増分",fmt(v.delta)),cell("变化文件|Changed files|変更",v.changes),cell("独占|Exclusive|専有",fmt(v.exclusive)),cell("预计可回收|Reclaimable|解放可能",fmt(v.reclaimable))));
   const ops=bar();
   if(!v.available)ops.append(n("small",tr("数据不完整或已回收|Unavailable or retired|欠損または削除済み")));
   else if(data.manage){
    const modify=(label,action,payload)=>btn(label,async()=>{
     if(!await confirmBox(tr(label),r.name+" · "+time(v.stamp)+" · "+v.actor+"\n"+(action==="restore"?tr("恢复操作会生成新的云端版本并保留上一个版本。|Restore creates a new cloud version and keeps the previous one.|復元時は直前の世代を保持して新規作成します。"):action==="discard"?tr("此候选将不再受保护。|This candidate will no longer be protected.|候補の保護を解除します。"):v.vid.slice(0,9))))return;
     await request(r,"versions/"+v.vid+"/"+action,payload);await refresh()
    });
    if(desktop){
     ops.append(btn("下载副本|Save copy|コピーを保存",()=>bridge({room:r.id,op:"copy",vid:v.vid})));
     if(state.bound.includes(r.id))ops.append(btn("离线预览|Preview offline|オフライン確認",()=>{d.close();call("recovery",{room:r.id,inspection:true,preview:v.vid})}))
    }
    if(v.candidate)ops.append(modify("放弃候选|Discard|破棄","discard",{discard:true}));
    else ops.append(modify(v.pinned?labels.unpin:labels.pin,"pin",{pin:!v.pinned}));
    if(!v.current)ops.append(modify(v.candidate?"批准恢复|Approve restore|復元承認":labels.restore,"restore",{expected_head:data.head}))
   }
   x.append(ops);box.append(x)
  }
 }
 function refreshPanel(){if(!desktop)refresh().catch(e=>say(e.message))}
 const schemas={
 mode:["房客游戏模式|Guest mode|ゲストモード",["生存","创造","冒险","旁观"]],pvp:["PVP",["允许","禁止"]],difficulty:["难度",["和平","简单","普通","困难"]],
 time:["时间",["白天","正午","夜晚","午夜"]],weather:["天气",["晴天","下雨","雷暴"]],
 players:["玩家上限"],view_distance:["区块视距"],simulation_distance:["模拟距离"],world_border:["世界边界直径"],game_rules:["游戏规则"],allowlist:["允许列表"],cheats:["开放联机作弊|Allow LAN cheats|LAN チートを許可",true],official_auth:["正版验证|Online authentication|認証",true]
 };
 async function settings(r,box,d){
  const data=await request(r,"host-settings"),form=n("form",null,"cx-rules"),fields={};
  const canEdit=data.can_edit===true;
  box.append(n("p",tr("房客按联机模式加入。关闭联机作弊后，Host 沿用世界原权限，房客无作弊权限。")));
  box.append(n("p",data.revision?"#"+data.revision+" · "+data.actor+" · "+tr("下次托管生效|Applies next session|次回有効"):tr("尚未配置，首次成功托管后采用该玩家的本地预设。|The first successful host supplies the defaults.|初回ホスト成功時に設定を引き継ぎます。")));
  for(const [k,[label,choices]] of Object.entries(schemas)){
   const value=data.settings[k],f=choices===true?input("checkbox",""):choices?select(Object.fromEntries(["",...choices].map(o=>[o,o||"沿用世界"])),value||""):input("text",value||"");
   if(choices===true)f.checked=!!value;
   f.disabled=!canEdit;fields[k]=f;form.append(field(label,f))
  }
  box.append(form);
  if(canEdit)box.append(bar(btn("保存 Host 预设",async()=>{
   const settings=Object.fromEntries(Object.entries(fields).map(([k,v])=>[k,v.type==="checkbox"?v.checked:v.value]));
   if(settings.official_auth&&!await confirmBox(tr("正版验证|Online authentication|認証"),tr("离线身份可能无法加入。|Offline players may be unable to join.|オフラインでは参加できない場合があります。")))return;
   await request(r,"host-settings",{settings,revision:data.revision},"PUT");d.close()
  },"primary")))
 }
 async function notes(r,box,d){
  const data=await request(r,"messages"),area=n("textarea"),pos=input("text","");
  area.maxLength=500;area.placeholder=tr("给下一个人留句话…|Leave a note…|次の人へ…");pos.placeholder="minecraft:overworld 128 64 -372";
  const publish=btn("留言|Post|投稿",async()=>{await request(r,"messages",{text:area.value,pos:pos.value});box.replaceChildren();await notes(r,box,d)},"primary");
  box.append(area,field("坐标 · 可选|Coordinates · optional|座標 · 任意",pos),bar(publish));
  for(const note of data){
   const card=n("article",null,"cx-version"),name=n("b",(note.unread?"● ":"")+note.actor);
   const face=window.accountPortraits.image(note.avatar);
   card.append(bar(face,name,n("small",time(note.stamp))),n("p",note.text),n("small",note.pos));
   if(note.own)card.append(btn("删除",async()=>{if(await confirmBox(tr("删除"),note.text)){await request(r,"messages/"+note.id,undefined,"DELETE");card.remove()}}));
   box.append(card)
  }
  const ids=data.filter(m=>m.unread).map(m=>m.id);
  if(ids.length)d.addEventListener("close",()=>request(r,"messages/read",{ids}).catch(()=>{}),{once:true})
 }
 const tabs={activity:"世界动态|Activity|アクティビティ",history:"存档时间线|Save history|保存履歴",settings:"房间预设|Host rules|ルーム設定",notes:"世界留言簿|World notes|伝言帳"};
 async function detail(r,start="activity"){
  const {d,main}=dialog(r.name||r.id),nav=bar(),box=n("div",null,"cx-content");
  let serial=0;
  async function load(key){
   const ticket=++serial;
   for(const b of nav.children)b.classList.toggle("primary",b.dataset.key===key);
   const part=n("div");box.replaceChildren(part);part.append(n("small","···"));
   try{await ({activity,history:historyPage,settings,notes})[key](r,part,d);part.firstElementChild?.matches("small")&&part.firstElementChild.remove()}
   catch(e){if(ticket===serial)part.replaceChildren(n("p",e.message))}
  }
  for(const [k,v] of Object.entries(tabs)){
   if(k==="settings"&&!desktop)continue;
   if(k==="notes"&&(!desktop||!state.user?.lab))continue;
   const b=btn(v,()=>load(k));b.dataset.key=k;nav.append(b)
  }
  main.append(nav,box);await load(start)
 }
 let gateShown=false,gateError=null,waiting=null,watching=false,checkedUser=null;
 function versionAlert(info,manual=false){
  if(gateShown&&!manual)return;
  gateShown=true;
  const {main,d}=dialog(tr("需要更新|Update required|更新が必要"),"AETHERLOOM  /  VERSION");
  const download=btn("前往 GitHub 下载|Download on GitHub|GitHub でダウンロード",()=>bridge({op:"download-update"}),"primary github-download");
  download.prepend(el("github-mark").content.cloneNode(true));
  main.append(n("p",tr("客户端和服务器版本不同。离线启动与存档救援仍可使用。|Versions differ. Offline play and recovery remain available.|バージョンが異なります。オフライン起動と復旧は利用できます。")),
   bar(cell("客户端|Client|クライアント",info.local),cell("服务器|Server|サーバー",info.version)),
   bar(btn("稍后更新|Later|後で",()=>d.close()),download))
 }
 async function checkGate(manual){
  const info=await bridge({op:"compat"});
  gateError=info.local!==info.version&&!info.relaxed?info:null;
  if(gateError)versionAlert(info,manual);
  return !gateError
 }
 function wait(r,ticket){
  waiting={id:r.id,epoch:ticket.epoch,host:ticket.host,key:identity()};
  renderWait()
 }
 function identity(){return JSON.stringify([state.user?.uid,state.user?.name,state.room,state.root,state.version,state.role])}
 function renderWait(){
  const w=el("cx-wait");
  w.hidden=!waiting;
  drawTask(state.task);
  if(waiting)w.replaceChildren(n("span",tr("正在等待|Waiting for|待機中")+" "+waiting.host+" · "+tr("世界就绪后自动加入|Auto-join when ready|準備完了後に自動参加")),btn("取消",()=>{waiting=null;renderWait()}))
 }
 function watch(){
  if(!waiting||watching)return;
  const w=waiting,r=state.rooms.find(x=>x.id===w.id);
  if(w.key!==identity()||!r?.membership_role||state.busy||r.epoch!==w.epoch||r.host!==w.host||!["preparing","ready"].includes(r.state)){
   waiting=null;renderWait();say(tr("等待已取消|Wait cancelled|待機を解除しました"));return
  }
  if(r.state==="ready"&&!confirmingOnline){
   waiting=null;renderWait();watching=true;
   online(r.id,w).finally(()=>watching=false)
  }
 }
 function action(r){
  if(!state.user)return "登录后继续|Sign in|ログイン";
  if(!r)return "选择共享世界|Choose a world|ワールド選択";
  if(!r.membership_role)return "加入房间";
  if(gateError)return "需要更新|Update required|更新が必要";
  const binding=state.bindings[r.id];
  if(!binding||binding.root!==state.root||binding.version!==state.version)return "选择游戏实例|Choose instance|インスタンス選択";
  if(waiting?.id===r.id)return "取消等待|Cancel wait|待機解除";
  if((state.pending_rooms?.includes(r.id)||state.legacy_pending?.includes(r.id))&&r.state==="idle")return "查看恢复方案|Recovery|復旧";
  if(r.reserved)return "正在确认启动|Confirming|確認中";
  if(r.state==="preparing")return r.host&&r.head?"就绪后加入|Join when ready|準備完了後に参加":"准备中";
  return ({ready:"加入世界|Join world|参加",uploading:"正在同步存档|Syncing|同期中",recovery_required:"查看恢复方案|Recovery|復旧",idle:"托管并进入|Host & play|ホストで開始"})[r.state]||"在线启动"
 }
 async function primary(r){
  if(!state.user)return openLogin();
  if(state.busy)return showTasks();
  if(!r)return show("rooms");
  if(!r.membership_role){if(await call("room_admin",{room:r.id,action:"join"}))refreshRooms();return}
  if(waiting?.id===r.id){waiting=null;return renderWait()}
  if(gateError&&!(await checkGate(true)))return;
  if(action(r).startsWith("选择游戏")){
   if(!state.version)return show("versions");
   await call("select_room",{room:r.id});return
  }
  if(state.room!==r.id){
   await call("select_room",{room:r.id});
   state=await window.pywebview.api.snapshot();
   if(state.room!==r.id)return;
  }
  if(state.missing_role===r.id){say(tr("角色已删除，请重新选择|Select a role again|キャラクターを選択してください"));return show("accounts")}
  if(r.state==="recovery_required"||(state.pending_rooms?.includes(r.id)||state.legacy_pending?.includes(r.id))&&r.state==="idle")return detail(r,"history");
  if(r.reserved||r.state==="uploading"||!r.head)return detail(r);
  return online(r.id)
 }
 const covers=new Map();
 function roomCard(r,card,head,row,bound,selected){
  const icon=iconImage(instanceIcon(currentVersion())),group=n("div",null,"cx-world-info");
  icon.className="cx-cover";head.prepend(icon);
  if(r.membership_role&&r.head){
   const key=(state.user?.uid||"")+r.id+r.head;
   if(covers.size>80)covers.delete(covers.keys().next().value);
   if(!covers.has(key))covers.set(key,request(r,"cover").catch(()=>null));
   covers.get(key).then(info=>{if(info?.image)icon.src=info.image})
  }
  const people=n("div",null,"cx-people");
  for(const p of (r.players||[]).slice(0,5)){
   const face=n("span",p.name[0],"cx-initial");face.title=p.name;
   face.replaceChildren(window.accountPortraits.image(p.avatar));
   people.append(face)
  }
  if(state.user?.lab&&r.unread)people.append(btn(tr(tabs.notes)+" · "+r.unread,()=>detail(r,"notes")));
  if(r.players?.length)people.append(n("small",r.players.length+" "+tr("在线")));
  group.append(people,n("small",tr("最近保存|Last saved|最終保存")+"  "+time(r.saved)+(r.size!=null?"    ·    "+fmt(r.size):"")));
  card.append(group);
  if(r.membership_role){
   row.append(btn(tabs.activity,()=>detail(r)));
   row.append(btn("成员",()=>memberDialog(r)),btn("•••",()=>{
    const {d,main}=dialog(r.name,"WORLD  /  OPTIONS");
    const add=(s,run,style)=>main.append(btn(s,()=>{d.close();return run()},style));
    main.classList.add("cx-menu");
    add(tabs.history,()=>detail(r,"history"));add(tabs.settings,()=>detail(r,"settings"));
    if(state.user?.lab)add(tabs.notes,()=>detail(r,"notes"));
    add(selected?"已选中":"设为当前房间",()=>call("select_room",{room:r.id}));
    if(bound){
     add("下载首份副本",()=>call("download",{room:r.id}));
     add("离线恢复检查",async()=>{if(await confirmBox(tr("离线恢复检查"),tr("创建独立副本进行离线检查并提交恢复候选？")))call("recovery",{room:r.id,inspection:true})});
     main.append(n("small",state.bindings[r.id]?.world))
    }
    if(r.can_manage)add("改名",async()=>{const name=(await WorldTools.edit({title:"房间名称",value:r.name}))?.value;if(name)call("room_admin",{room:r.id,action:"rename",name}).then(refreshRooms)});
    if(r.can_preremove)add("移入待删除区",async()=>{if(await confirmBox(tr("待删除 12 小时"),tr("期间服务器管理员可以撤销，倒计时结束后云端存档将彻底清理。|Administrators can restore this world for 12 hours; its cloud save is then permanently removed.|12時間以内は管理者が復元できます。期限後、クラウドセーブは完全に削除されます。"))){await call("room_admin",{room:r.id,action:"delete"});refreshRooms()}},"cx-danger")
   }))
  }
  const b=btn(action(r),()=>primary(r),"primary cx-play");
  b.dataset.room=r.id;row.append(b);card.append(row)
 }
 function rolePicker(){
  const slot=el("cx-role"),r=state.roles[state.role];
  if(!r){slot.replaceChildren(btn("选择角色|Select player|キャラクター選択",()=>show("accounts")));return}
  if(r.skin&&!state.faces[r.skin])call("face",{id:state.role});
  const face=n("img");face.src=state.faces[r.skin]||"instance-grass.png";
  const b=btn("▾",()=>{
   const {main,d}=dialog(tr("选择角色|Select player|キャラクター選択"));
   for(const [id,role] of Object.entries(state.roles)){
    const item=btn(role.name,async()=>{await call("role",{mode:"select",id});d.close()},id===state.role?"primary":"");
    const im=n("img");im.src=state.faces[role.skin]||"instance-grass.png";im.width=26;item.prepend(im);item.append(n("small",id.slice(0,8)));main.append(item)
   }
  },"cx-picker");b.prepend(face,n("b",r.name));slot.replaceChildren(b)
 }
 function latencyText(ms){return Number.isFinite(ms)?ms.toFixed(1)+" ms":"—"}
 function linkGrade(score){
  return !Number.isFinite(score)?"off":score>=90?"excellent":score>=75?"good":score>=60?"fair":"poor";
 }
 function quality(net){
  const {peers,nat}=net, health=net.health||{}, score=health.score;
  const summary=n("section",null,"cx-quality"), active=peers.flatMap(p=>p.paths);
  const grade=linkGrade(score);
  summary.dataset.grade=grade;
  const labels={excellent:"优秀|Excellent|優秀",good:"良好|Good|良好",fair:"一般|Fair|普通",poor:"较差|Poor|不良"};
  const label=labels[grade]||(peers.length?"采样中|Sampling|計測中":nat.measuring?"检测中|Measuring|測定中":"未连接");
  const top=n("div",null,"cx-health-head"), title=n("div"), meta=n("div",null,"cx-health-meta");
  const dial=n("div",null,"cx-health-dial");
  dial.style.setProperty("--score",(score??0)+"%");
  dial.append(n("b",score??"—"));
  title.append(n("small","LINK  /  LIVE"),n("strong",tr(label)));
  const count=path=>active.filter(p=>p===path).length;
  meta.append(n("span","P2P · "+count("direct")+"　"+tr("中继")+" · "+count("relay")),
    n("small",tr("近 60 秒|Last 60 s|直近 60 秒")+"　"+(health.rated||0)+"/"+peers.length+" "+tr("个对端已评分|peers rated|接続先を評価済み")));
  top.append(dial,title,meta);
  top.title=tr("延迟 40% · 抖动 20% · 探测丢包 25% · 稳定性 15%|Latency 40% · Jitter 20% · Probe loss 25% · Stability 15%|遅延 40% · ジッター 20% · プローブ損失 25% · 安定性 15%")+
   (peers.length>1?"\n"+tr("对端评分中位数 80% + 均值 20%|80% median peer score + 20% mean|接続先スコアの中央値 80% + 平均値 20%"):"");
  summary.append(top);
  if(!peers.length)return summary;
  let peak=null,who="";
  for(const peer of peers)for(const path of peer.paths){
   const ms=peer[path+"_rtt_ms"];
   if(Number.isFinite(ms)&&(peak===null||ms>peak)){peak=ms;who=peer.name}
  }
  const stats=n("div",null,"cx-health-stats");
  const add=(text,value,tip)=>{
   const cell=n("div");cell.title=tr(tip);
   cell.append(n("small",tr(text)),n("b",value));stats.append(cell);
   return cell;
  };
  const pct=x=>Number.isFinite(x)?x.toFixed(1)+"%":"—";
  add("延迟中位数|Median RTT|遅延中央値",latencyText(health.latency),"各对端往返延迟中位数的中位数|Median of peer median RTTs|各接続先の遅延中央値の中央値");
  add("抖动|Jitter|ジッター",latencyText(health.jitter),"同路径相邻 RTT 差的绝对值均值，多人取中位数|Mean absolute change in consecutive RTTs on the same path, median across peers|同一経路の連続 RTT の絶対差の平均、複数人は中央値");
  add("探测丢包率|Probe loss|プローブ損失率",pct(health.loss),"3 秒内未收到有效回包的探测比例，多人取均值|Probes without a valid reply within 3 s, averaged across peers|3 秒以内に応答のないプローブの割合、複数人は平均");
  add("连接稳定性|Stability|接続安定性",pct(health.stability),"可用且未发生直连回退的采样占比，多人取均值|Share of samples online without fallback, averaged across peers|接続可能でフォールバックのない標本の割合、複数人は平均");
  const high=add("最高延迟|Highest RTT|最大遅延",latencyText(peak),"当前活动路径的最高实测往返延迟|Highest current RTT on active paths|使用中の経路の現在の最大往復遅延");
  if(peak>180)high.className="cx-high-delay";
  if(who){const name=n("span",who);name.title=who;high.lastChild.append(name)}
  summary.append(stats);
  return summary
 }
 const hints={
 memory:"减少分配内存或关闭其他应用|Reduce memory allocation or close other apps|メモリ割り当てを減らしてください",
 java:"检查推荐 Java 版本|Check recommended Java|推奨 Java を確認",
 dependency:"请核对日志中的缺少依赖和版本|Check dependencies and versions in the log|依存関係を確認",
 locked:"请先关闭占用这个实例的游戏|Close the game using this instance|使用中のゲームを終了",
 save:"先保留本地副本，再重新校验|Keep a local copy before verifying again|コピーを保存して再検証",
 agent:"检查 Agent 的世界加载和 LAN 事件|Check Agent world and LAN events|Agent と LAN を確認",
 network:"检查网络路径与房间状态|Check the route and room status|接続状態を確認",
 unknown:"暂时无法确定原因|Cause unknown|原因不明"
 };
 let openTask;
 function showTasks(){
  if(openTask?.d.open)return;
  openTask=dialog(tr("任务详情|Task details|タスク詳細"),"AETHERLOOM   /   TASKS");
  updateTask(state.task)
 }
 // Only nudge controls that were visible when the island appeared or resized.
 // Observing geometry (not task ticks) keeps manual scrolling under user control.
 if(desktop){
  const home=document.getElementById("home"),island=document.getElementById("task-progress");
  const observer=new ResizeObserver(()=>{
   if(!home.clientHeight||island.hidden||state?.login_pending)return;
   const bottom=home.querySelector(".launch-grid").getBoundingClientRect().bottom;
   const overlap=bottom-island.offsetTop+14;
   if(overlap>0&&bottom<=home.getBoundingClientRect().bottom+16){
    home.scrollBy({top:Math.ceil(overlap),behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"instant":"smooth"});
   }
  });
  observer.observe(home);
  observer.observe(island);
 }
 let exitAnimation;
 function taskVisibility(island,visible){
  if(visible){
   exitAnimation?.cancel();exitAnimation=null;
   island.hidden=false;
  }else if(!island.hidden&&!exitAnimation){
   if(matchMedia("(prefers-reduced-motion: reduce)").matches){island.hidden=true;return}
   exitAnimation=island.animate([{opacity:1,transform:"none"},{opacity:0,transform:"translateY(14px) scale(.96)"}],
    {duration:230,easing:"ease-in",fill:"forwards"});
   exitAnimation.onfinish=event=>{
    if(exitAnimation!==event.target)return;
    island.hidden=true;exitAnimation.cancel();exitAnimation=null;
   };
  }
 }
 function updateTask(task){
  const island=el("task-progress"),p=task.progress||{},fail=task.failure?.error;
  const visible=!!(task.active||fail||waiting);
  taskVisibility(island,visible);
  const stage=fail?"error":waiting&&!task.active?"wait":p.percent>=100?"done":p.operation||task.phase||"working";
  const symbol=({error:"info",wait:"network",done:"check",download:"download",java:"download",upload:"cloud",recovery:"cloud",loading:"play"})[stage]||"instance";
  if(visible&&island.dataset.stage!==stage){
   if(island.dataset.stage&&!matchMedia("(prefers-reduced-motion: reduce)").matches){
    el("task-status").animate([{opacity:.3,transform:"translateY(3px)"},{opacity:1,transform:"none"}],{duration:230});
   }
   island.dataset.stage=stage;
   el("task-symbol").setAttribute("href","#i-"+symbol);
  }
  if(visible)island.classList.toggle("cx-failure",!!fail);

  if(fail){el("task-status").textContent=tr("启动诊断|Diagnostics|診断")+" · "+fail;el("task-percent").textContent="↗"}
  else if(waiting&&!task.active){el("task-status").textContent=tr("就绪后加入|Join when ready|準備完了後に参加");el("task-percent").textContent="•••"}
  const barEl=el("cx-meter");
  if(visible)barEl.hidden=p.percent==null||!!fail||!!(waiting&&!task.active);
  if(visible){
   const pct=barEl.hidden?0:Math.max(0,Math.min(100,p.percent));
   island.toggleAttribute("data-busy",barEl.hidden&&!fail);
   island.style.setProperty("--pct",pct);
   barEl.style.width=pct+"%";
  }
  if(p.rate&&!el("task-detail").textContent.includes("/s")){
   el("task-detail").textContent+=(el("task-detail").textContent?"  ·  ":"")+fmt(p.rate)+"/s"+(p.eta!=null?"  ·  ≈ "+p.eta+"s":"");
   el("task-detail").hidden=false;
  }
  if(!openTask?.d.open)return;
  const {main,d}=openTask;
  if(main.matches(":has(button:focus,button:hover)"))return;
  const area=n("div",null,"cx-content");
  area.append(n("b",el("task-status").textContent),n("small",duration(task.elapsed||0)+"  ·  "+el("task-detail").textContent));
  for(const s of task.steps||[]){
   const item=n("div",null,"cx-step");
   item.append(n("small","+"+s.at+"s"),n("span",tr(s.text.replaceAll("|","｜"))));
   area.append(item)
  }
  if(task.phase==="loading"&&task.elapsed>90)area.append(n("p",tr("仍在等待游戏事件，不会自动强制结束。|Waiting for game events. The process will not be killed.|ゲームの応答を待っています。")));
  if(fail){
   area.append(n("p",tr(hints[task.failure.kind]),"cx-warning"));
   const page=({java:"settings",memory:"settings",network:"network",save:"rooms"})[task.failure.kind]||"logs";
   area.append(bar(btn("查看详情|Details|詳細",()=>{d.close();show(page)}),btn("导出诊断|Export report|診断を出力",()=>bridge({op:"report"})),btn("关闭",async()=>{await bridge({op:"ack"});d.close()})))
  }
  if(state.busy&&["connecting","syncing","loading","active","ready"].includes(task.phase))area.append(btn("停止共享会话",()=>call("stop")));
  main.replaceChildren(area)
 }
 function closeChoice(){
  if(document.querySelector(".cx-close"))return;
  const {d,main}=dialog(tr("关闭窗口时|When closing|閉じるとき"));d.classList.add("cx-close");
  for(const [k,title] of [["tray","最小化到托盘|Minimize to tray|トレイに最小化"],["exit","退出 Aetherloom|Exit Aetherloom|終了"]]){
   main.append(btn(title,async()=>{await bridge({op:"close-mode",mode:k});d.close();await bridge({op:"close",tray:k==="tray"})}))
  }
 }
 function more(){
  const box=el("cx-more");
  const mode=select({ask:"首次关闭时询问|Ask on close|確認",exit:"退出 Aetherloom|Exit Aetherloom|終了",tray:"最小化到托盘|Minimize to tray|トレイに最小化"},state.close_mode||"ask");
  mode.options[0].disabled=true;mode.options[2].disabled=!state.tray;
  mode.onchange=()=>bridge({op:"close-mode",mode:mode.value}).catch(e=>say(e.message));
  const inputBox=input("checkbox","");inputBox.disabled=!state.user;inputBox.checked=!!state.user?.lab;
  inputBox.onchange=()=>bridge({op:"lab",enabled:inputBox.checked}).catch(e=>{inputBox.checked=!inputBox.checked;say(e.message)});
  const lab=n("details");lab.append(n("summary",tr("实验室功能|Labs|実験的機能")),field(tabs.notes,inputBox));
  box.replaceChildren(n("h2",tr("更多|More|その他")),field("关闭窗口时|When closing|閉じるとき",mode),btn("托管存档清理|Managed saves|管理セーブの整理",()=>WorldTools.open()),lab)
 }
 function desktopTick(r){
  watch();
  const uid=state.user?.uid;
  if(uid!==checkedUser){
   if(checkedUser){covers.clear();document.querySelectorAll(".cx-dialog[open]").forEach(d=>d.close())}
   checkedUser=uid;gateError=null;if(uid)checkGate(false).catch(()=>{})}
  patch("cx-role",[state.role,state.roles,state.faces],rolePicker);
  patch("cx-more",[state.close_mode,state.tray,uid,state.user?.lab],more);
  const onlineBtn=document.querySelector("[data-action=online]");
  onlineBtn.disabled=!!state.busy;
  onlineBtn.querySelector("span").textContent=tr(action(r));
  document.querySelectorAll(".cx-play").forEach(b=>{
   const room=state.rooms.find(x=>x.id===b.dataset.room);if(room)b.textContent=tr(action(room))
  })
 }
 function panelGate(){
  const old=el("cx-gate");if(old)old.remove();
  if(!["root","admin"].includes(role))return;
  const box=n("div",null,"surface cx-gate");box.id="cx-gate";el("view-preferences").append(box);
  const info=n("span"),toggle=n("input");
  toggle.type="checkbox";toggle.setAttribute("role","switch");
  toggle.setAttribute("aria-label",tr("版本校验|Version checking|バージョン確認"));
  toggle.disabled=true;
  box.append(n("h3",tr("版本门|Version gate|バージョン制限")),info,toggle);
  function paint(data){
   toggle.checked=!data.relaxed;
   info.textContent=data.version+" · "+tr(data.relaxed?"已关闭，允许不同版本连接|Off · versions may differ|オフ・異なるバージョンを許可":"已开启，要求版本一致|On · exact version required|オン・同一バージョンのみ");
   toggle.disabled=false
  }
  toggle.onchange=async()=>{
   const enabled=toggle.checked;toggle.disabled=true;
   try{paint(await api("panel/version-gate",{allow:!enabled},"PUT"))}
   catch(e){toggle.checked=!enabled;toggle.disabled=false;info.textContent=e.message}
  };
  api("panel/version-gate").then(paint).catch(e=>info.textContent=e.message);

 }
 return {dialog,confirmBox,isWaiting:()=>!!waiting,detail,roomCard,desktopTick,primary,quality,linkGrade,latencyText,updateTask,showTasks,closeChoice,wait,checkGate,panelGate,manage:async r=>{const {d,main}=dialog(tr("房间预设|Host rules|ルーム設定"));await settings(r,main,d)},tr}
})();
