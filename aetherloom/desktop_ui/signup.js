"use strict";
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
 const presets={initial:"首字母",grass:"草方块",bee:"蜜蜂",fox:"狐狸",slime:"史莱姆",ore:"钻石",pumpkin:"南瓜"};
 for(const [key,label] of Object.entries(presets)){
  const option=make("label");
  option.title=t(label);
  const radio=make("input");
  radio.type="radio";
  radio.name="avatar";
  radio.value=key;
  radio.checked=key==="initial";
  radio.setAttribute("aria-label",t(label));
  const icon=make("span");
  if(key==="initial"){
   name.oninput=()=>icon.textContent=Array.from(name.value)[0]?.toUpperCase()||"A";
   name.oninput();
  }else{
   const image=make("img");
   image.src="avatar-"+key+".png";
   image.alt="";
   icon.append(image);
  }
  option.append(radio,icon);
  choices.append(option);
 }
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
