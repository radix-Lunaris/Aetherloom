// Run with Playwright and a Chromium browser. Artwork uses the launcher's local assets.
const {chromium}=require("playwright"),fs=require('node:fs'),path=require('node:path');
const root=path.resolve(__dirname,'..'),out=path.join(root,'promo/1.4.0');
const source="https://poster.invalid/";
const face=k=>'<img class="avatar" src="avatar-'+k+'.png">';
const unit=(k,sub,title,side)=>'<div class="unit">'+face(k)+'<div><small>'+sub+'</small><b>'+title+'</b></div><em>'+side+'</em></div>';
const block=(label,body)=>'<div class="box"><div class="cap"><i></i>'+label+'<span>风起之谷</span></div>'+body+'</div>';
const line=(a,b)=>'<div class="line"><span>'+a+'</span><b>'+b+'</b></div>';
const slides=[
["CONTINUUM","每一次离开，","都有人继续你的世界。","共享世界　·　智能接续　·　存档时光机",
'<div class="orbit"><div></div><img src="mark.png">'+face("fox")+face("bee")+'</div>',"#a9ffda","YOUR WORLD. ALWAYS WITH YOU."],
["WORLD ACTIVITY","我们不一定同时在线，","却生活在同一个世界。","打开世界动态，看看谁来过、谁接过了 Host，<br>还有你们一起度过的时光。",
block("世界动态",unit("fox","周六　19:24","Luna 开始托管","HOST")+unit("bee","周六　20:06","Mika 加入世界","PLAYER")+unit("grass","周六　22:37","云端存档已更新","1.82 GiB")),"#96e7ff","房间卡片　→　世界动态"],
["SAVE HISTORY","有些冒险，","值得再来一次。","默认保留最近三份云存档。选中一个重要时刻，<br>固定它，下载副本，或在停服后恢复。",block("存档时间线",unit("grass","今天　22:37　 /　云端最新","村庄亮灯的夜晚","＋ 3.6 MiB")+unit("ore","昨天　21:12　 /　已固定","第一座信标","◆")+line("恢复方式","生成新版本，保留恢复前的副本")),"#e0cbff","共享世界　→　•••　→　存档时间线"],
["JOIN WHEN READY","朋友还在开服？","先去做点别的。","点击「就绪后加入」，确认后就能离开这页。<br>朋友一开好世界，你的游戏就会自动启动。",block("就绪后加入",unit("bee","HOST　 /　正在准备","Mika 正在开服","●")+"<h3>就绪后自动加入？</h3><div class='meter'></div>"+line("只等这一次，随时可以取消","确认等待　5 s")),"#a5f3cf","仅等待原 Host 的本次会话"],
["PLAYER IDENTITY","每一个世界，","都记得你是谁。","切换房间，找回上次成功进入的角色。想换一个？<br>在首页点头像，离线和在线启动会同步切换。",block("当前游戏角色",unit("fox","上次使用　 /　已选中","Luna","✓")+unit("bee","其他离线角色","Mika","切换")+line("房间 Host 预设","换人托管，规则沿用")),"#ffc982","房间未设规则时，沿用首次成功托管者的本地预设"],
["TASK ISLAND","看得见的进度，","心里有数的等待。","从校验到下载，再到启动和保存。无论在哪一页，<br>底部任务岛都会告诉你现在走到了哪一步。",block("任务详情",line("＋ 0 s","正在检查本地环境")+line("＋ 2 s","校验 SHA-256")+"<div class='pill'><strong>增量下载 <em>62.0%</em></strong><p>62.00 MB / 100.00 MB　·　8.1 MiB/s　·　约 5 秒</p><div class='meter'></div></div>"),"#9adfff","点击任务岛　→　查看阶段与耗时"],
["LAUNCH DIAGNOSTICS","启动没成功，","接下来该查什么？","遇到常见的 Java、内存、依赖和网络问题，<br>从任务详情查看可能原因，再去对应页面排查。",block("启动诊断",unit("ore","JAVA　 /　运行环境","游戏需要更高的 Java 版本","↗")+line("建议","检查推荐的 Java 版本")+line("需要朋友帮忙？","导出脱敏诊断报告")),"#ffbcaa","报告仅在你选择导出时保存"],
["LABS　 /　 WORLD NOTES","给下一个进来的人，","留一句话。","给朋友写一张带坐标的便笺。确认启动后，未读留言<br>会随游戏加载一起弹出，看完再关就好。",block("世界留言簿",unit("fox","未读　 /　今天　21:12","Luna","LABS")+"<blockquote>地狱交通修好了，回家记得走蓝冰道。<br>仓库左边那两个箱子先别动。</blockquote><aside>⌖　minecraft:the_nether　128　64　-372</aside>"),"#ffe5a9","设置　→　更多　→　实验室功能　·　双方均需开启"],
["LITTLE THINGS","每一次点击，","都有回应。","连接质量放在最前面，原来的详细数据都还在。<br>关闭窗口时，可以选择留在托盘里继续运行。",block("联机状态",unit("slime","LINK　 /　LIVE","优秀　 ·　 38 ms","P2P")+line("交互细节","按钮动效、表单间距")+line("在线版本门","默认要求版本一致")),"#a3f5e1","请和朋友一起升级　·　离线启动不受影响"]
];
function html(s,i){
 const [kicker,one,two,intro,content,color,note]=s;
 return '<!DOCTYPE html><html><head><meta charset="utf-8"><base href="'+source+'"><style>'+css+'</style></head><body style="--c:'+color+';--x:'+(i*11+4)+'%" class="'+(i?'':'hero')+'"><header><img src="mark.png"> Aetherloom <mark>1.4.0</mark><span>0'+(i+1)+'　/　09</span></header><main><div class="kicker">'+kicker+'</div><h1>'+one+'<br><span>'+two+'</span></h1><p>'+intro+'</p></main><section>'+content+'</section><footer><b>'+note+'</b><span>✦</span></footer></body></html>'
}
const css=`
*{box-sizing:border-box} body{margin:0;position:relative;background:#101829;color:#f8fbff;font:17px "Segoe UI","Microsoft YaHei",sans-serif;width:720px;height:960px;padding:49px 53px;overflow:hidden;isolation:isolate}
body:before,body:after{content:"";position:absolute;inset:0;z-index:-1}
body:before{background:linear-gradient(178deg,#0b1120 4%,#0c1426cc 34%,#11182f33 60%,#0b101ffa 97%),url(landscape.webp) var(--x) center/cover}
body:after{background:radial-gradient(ellipse at 88% 16%,color-mix(in srgb,var(--c) 15%,transparent),transparent 47%),radial-gradient(#ffffff26 .8px,transparent 1px) 1px 1px / 22px 22px;mask-image:linear-gradient(to left,#000,transparent 79%)}
header,footer,.cap,.unit,.line{display:flex;align-items:center}header{font-size:24px;letter-spacing:-.8px;font-weight:680;gap:12px}
header img{width:40px;border-radius:11px}
mark{font:600 13px Consolas;color:var(--c);background:#ffffff10;border:1px solid #ffffff30;border-radius:24px;padding:5px 12px;letter-spacing:1px}
header span,.kicker,.cap,small,em,aside{font:600 14px Consolas,'Microsoft YaHei',sans-serif;letter-spacing:1px}
header span,.cap span,em,footer span{margin-left:auto}
main{margin-top:77px}
.kicker{color:var(--c);letter-spacing:3px}.kicker:before{content:'';display:inline-block;width:30px;border-top:2px solid;vertical-align:middle;margin-right:14px}
h1{font-size:56px;line-height:1.19;margin:24px 0 17px;letter-spacing:-2px;font-weight:780} h1 span,em,aside,.cap,footer span{color:var(--c)}
p{font-size:19px;color:#f2f6ff;margin:0;line-height:1.8;text-shadow:0 1px 7px #131e3988}
section{position:absolute;inset:483px 53px 122px;display:grid;align-content:center}
.box{border-radius:28px;border:1px solid #ffffff38;background:linear-gradient(120deg,#161f34eb,#0c182adc);backdrop-filter:blur(21px);box-shadow:0 24px 60px #050b2038,inset 0 1px #ffffff14;padding:26px 31px}
.cap{margin-bottom:13px}.cap span{color:#d6e1f2}.cap i{width:7px;height:7px;border-radius:50%;background:var(--c);margin-right:12px;box-shadow:0 0 18px var(--c)}
.unit,.line{padding:16px 0;gap:17px}.unit+.unit,.line{border-top:1px solid #ffffff1c}
.avatar{width:44px;height:44px;image-rendering:pixelated;border-radius:12px}
.unit b,small{display:block}small{font-size:13px;font-weight:500;color:#bac5da;margin-bottom:6px}em{font-style:normal;letter-spacing:.4px}
.line{justify-content:space-between}.line span{color:#becada}.line b{font-weight:550}
h3{margin:12px 0 18px;font-size:24px}.meter{background:#ffffff1a;height:6px;border-radius:6px}.meter:before{display:block;content:'';width:62%;height:6px;border-radius:6px;background:linear-gradient(90deg,#9580ff,var(--c))}
.pill{background:#ffffff10;border-radius:22px;padding:18px 24px;margin-top:12px}.pill strong{display:flex}.pill p{font-size:14px;margin:8px 0}
blockquote{font-size:22px;line-height:1.6;margin:10px 0 18px}
footer{position:absolute;bottom:46px;left:53px;right:53px;border-top:1px solid #ffffff35;padding-top:20px;color:#dfe9fc;font-size:16px}footer span{font-size:25px}footer b{font-weight:500}
.hero main{margin-top:104px}.hero h1{font-size:58px}.hero p{font-size:22px;letter-spacing:3px}.hero footer b{letter-spacing:4px;font:600 16px Consolas}.hero:before{background:linear-gradient(180deg,#10172a 1%,#10172acc 35%,#10172a05 68%,#0a1224 96%),url(landscape.webp) center center/cover}
.orbit{position:relative;width:550px;height:310px;margin:auto;display:grid;place-items:center}
.orbit div,.orbit div:before,.orbit div:after{position:absolute;content:"";width:510px;height:180px;border:1.5px solid #cdffeebe;border-radius:50%;transform:rotate(-16deg);box-shadow:0 0 14px #abffcb33}
.orbit div:before{transform:rotate(31deg);border-style:dashed}.orbit div:after{transform:rotate(-10deg) scale(.78);border-color:#fff6}
.orbit img{position:absolute;width:137px;border-radius:38px;box-shadow:0 14px 35px #0b112e82,0 0 0 8px #ffffff45}.orbit img.avatar{width:58px;height:58px;border-radius:14px;left:24px;top:166px}.orbit img.avatar:last-child{left:auto;right:16px;top:56px}
`;
(async()=>{
 fs.mkdirSync(out,{recursive:true});
 const browser=await chromium.launch(process.env.EDGE_PATH?{executablePath:process.env.EDGE_PATH}:{});
 try{
  const p=await browser.newPage({viewport:{width:720,height:960},deviceScaleFactor:2});
  await p.route(source+'**',route=>{
   const file=new URL(route.request().url()).pathname.slice(1);
   if(!/^[a-z-]+\.(webp|png)$/.test(file))return route.abort();
   return route.fulfill({path:path.join(root,'aetherloom/desktop_ui',file)})
  });
  for(const [i,s] of slides.entries()){
   await p.setContent(html(s,i));await p.evaluate(()=>document.fonts.ready);
   const fits=await p.evaluate(()=>{const rect=q=>document.querySelector(q).getBoundingClientRect();return rect("main").bottom<rect("section>*").top&&rect("section>*").bottom<rect("footer").top&&document.images[0].naturalWidth>0});
   if(!fits)throw Error("Unexpected poster layout "+i);
   await p.screenshot({path:path.join(out,'0'+(i+1)+'.png')})
  }
  console.log("9 posters rendered");
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
