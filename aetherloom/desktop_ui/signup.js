"use strict";
// Stable profile IDs are independent from instance artwork and Minecraft skins.
window.accountPortraits=(()=>{
 const groups=[
  ["方块工坊",{grass:"竹林熊猫",bee:"岭南醒狮",fox:"稻荷狐",slime:"招福猫",ore:"铁盔骑士",sheep:"雪岭羊",pumpkin:"荒原野牛",raccoon:"松林浣熊"}],
  ["像素世界",{island:"浮空草岛",pickaxe:"钻石镐",portal:"下界之门",lamp:"暮光灯笼",pagoda:"落日古塔",book:"附魔书",redstone:"红石晶簇",cabin:"雪夜木屋"}]
 ];
 const valid=new Set(groups.flatMap(([,items])=>Object.keys(items)));
 function image(key){
  const img=document.createElement("img");
  img.alt="";img.width=img.height=32;
  img.className="account-portrait";
  img.src="avatar-"+(key==="root"||valid.has(key)?key:"island")+".png";
  return img;
 }
 function choices(container,root,build){
  const t=window.AetherloomI18n.t;
  container.replaceChildren();
  const entries=root?[["专属", {root:"最高权限 · Root"}],...groups]:groups;
  for(const [title,items] of entries){
   const group=document.createElement("div");
   group.className="portrait-group";
   const label=document.createElement("span");
   label.className="portrait-title";label.textContent=t(title);
   group.append(label);
   for(const [key,text] of Object.entries(items))group.append(build(key,t(text)));
   container.append(group);
  }
 }
 return {image,choices};
})();
window.openSignup = function openSignup({register, complete}) {
 const {t}=window.AetherloomI18n;
 const make=(tag,cls,text)=>{
  const item=document.createElement(tag);
  if(cls)item.className=cls;
  if(text)item.textContent=t(text);
  return item;
 };
 const dialog=make("dialog","signup-dialog");
 dialog.setAttribute("aria-labelledby","signup-heading");
 const form=make("form","signup-form");
 const title=make("h2","","注册软件账号");
 title.id="signup-heading";
 const close=make("button","signup-close","×");
 close.type="button";
 close.setAttribute("aria-label",t("取消"));
 close.onclick=()=>dialog.close();
 const head=make("header","signup-head");
 head.append(title,close);
 form.append(head);
 function field(key,label,placeholder,type,limit){
  const group=make("label","signup-field",label);
  const input=make("input");
  input.type=type;
  input.name=key;
  input.placeholder=t(placeholder);
  input.required=true;
  input.maxLength=limit;
  input.autocomplete=type==="password"?"new-password":key==="username"?"username":"off";
  if(type==="password")input.minLength=6;
  group.append(input);
  form.append(group);
  return input;
 }
 const name=field("username","账号名称","英文字母、数字或 !！@#￥%&*","text",32);
 const password=field("password","密码","6至20位","password",40);
 const confirmation=field("confirmation","确认密码","请再次输入密码","password",40);
 const code=field("code","授权码","10 位字母和数字，区分大小写","text",10);
 code.spellcheck=false;
 code.autocapitalize="off";
 code.minLength=10;
 const avatars=make("fieldset","signup-avatars");
 avatars.append(make("legend","","选择头像"));
 const choices=make("div","signup-choices");
 window.accountPortraits.choices(choices,false,(key,label)=>{
  const option=make("label");
  option.title=label;
  const radio=make("input");
  radio.type="radio";
  radio.name="avatar";
  radio.value=key;
  radio.checked=key==="island";
  radio.setAttribute("aria-label",label);
  const icon=make("span");
  icon.append(window.accountPortraits.image(key));
  option.append(radio,icon);
  return option;
 });
 avatars.append(choices);
 const alert=make("p","signup-error");
 alert.setAttribute("role","alert");
 const submit=make("button","primary","注册账号");
 submit.type="submit";
 form.append(avatars,alert,submit);
 dialog.append(form);
 document.body.append(dialog);
 dialog.onclose=()=>{form.reset();dialog.remove();};
 dialog.oncancel=event=>{if(submit.disabled)event.preventDefault();};
 form.onsubmit=async event=>{
  event.preventDefault();
  if(submit.disabled)return;
  const invalid=(input,text)=>{alert.textContent=t(text);input.focus();};
  if(!/^[A-Za-z0-9!！@#￥%&*]+$/u.test(name.value))return invalid(name,"用户名仅允许英文字母、数字和 !！@#￥%&*");
  const length=Array.from(password.value).length;
  if(length<6||length>20)return invalid(password,"密码应为6至20位");
  if(password.value!==confirmation.value)return invalid(confirmation,"两次密码输入不一致");
  if(!/^[A-Za-z0-9]{10}$/.test(code.value))return invalid(code,"请输入 10 位授权码");
  submit.disabled=close.disabled=true;
  alert.textContent="";
  try{
   const result=await register(Object.fromEntries(new FormData(form)));
   dialog.close();
   complete(result.username);
  }catch(error){
   alert.textContent=t(error.message||"请求失败，请稍后重试");
  }finally{submit.disabled=close.disabled=false;}
 };
 dialog.showModal();
 name.focus();
};
