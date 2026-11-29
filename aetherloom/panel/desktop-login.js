"use strict";
async function initialize(){
 const context=await window.pywebview.api.get_context();
 const byId=id=>document.getElementById(id);
 document.documentElement.dataset.theme=context.theme==="light"?"light":"dark";
 byId("title").textContent=context.title||"登录 Aetherloom";
 byId("submit").textContent=context.submit||"登录";
 byId("description").textContent=context.server?"登录后接续你的共享世界。":"仅绑定皮肤，不改变离线角色的存档身份。";
 byId("server-field").hidden=!context.server;
 byId("remember-field").hidden=!context.server;
 byId("role-field").hidden=!!context.server;
 byId("url").value=context.url||"";
 byId("url").required=!!context.server;
 byId("cancel").addEventListener("click",()=>window.pywebview.api.cancel());
 byId("login").addEventListener("submit",async event=>{
  event.preventDefault();
  const data={username:byId("username").value.trim(),password:byId("password").value};
  if(context.server){data.url=byId("url").value.trim();data.remember=byId("remember").checked;}
  else data.role=byId("role").value.trim();
  byId("submit").disabled=true;
  try{await window.pywebview.api.submit(data);}
  catch(error){byId("error").textContent="无法提交登录信息，请重试。";byId("submit").disabled=false;}
 });
 byId("username").focus();
 document.documentElement.dataset.ready="true";
}
window.addEventListener("pywebviewready",()=>initialize().catch(()=>{document.getElementById("error").textContent="登录窗口初始化失败，请关闭后重试。";}));
