"""Native shell integrations and restricted desktop operations."""
import html
import json
import re
import sys
import time
import uuid
import webbrowser
from pathlib import Path
from . import __version__
from .cloud import CloudWorld
from .diagnostics import safe

ROUTES = {
    "GET":r"(?:versions|host-settings|messages|cover|activity\?offset=\d{1,6})",
    "POST":r"(?:messages(?:/read)?|versions/[a-f0-9]{32}/(?:restore|pin|discard))",
    "DELETE":r"messages/[a-f0-9]{32}",
    "PUT":r"(?:retention|host-settings)"
}


def operation(d,body):
    op=body.get('op')
    if op=='download-update':
        webbrowser.open_new_tab("https://github.com/radix-Lunaris/Aetherloom/releases/latest")
        return True
    if op=='close-mode':
        mode=body['mode']
        if mode not in ('exit','tray'):raise ValueError('未知关闭方式')
        d.data['close_mode']=mode
        d._save()
        return True
    if op=='close':
        if body.get('tray'):
            if d.tray is None:raise ValueError('系统托盘不可用')
            d.window.hide()
        elif d.job:raise ValueError('请先保存并结束共享任务')
        else:
            d.quitting=True
            if d.popup:d.popup.destroy()
            d.window.destroy()
        return True
    if op=='report':
        target=d._dialog("SAVE",save_filename="Aetherloom-diagnostic.txt")
        if target:
            report=diagnose(d,d.failure.get('error',''),True)
            Path(target[0]).write_text(report,encoding='utf8')
        return True
    if op=='ack':
        d.failure={}
        return True
    api=d._authenticated()
    if op=='lab':
        result=api('/api/lab',{'enabled':body['enabled']},method='PUT')
        if d.api is api:d.user.update(result)
        return result
    if op=='compat':
        return {**api('/api/compatibility',timeout=6),'local':__version__}
    room=d._room(body['room'])['id']
    base='/api/rooms/'+room+'/'
    if op=='copy':
        d._idle()
        vid=body['vid']
        if not re.fullmatch('[a-f0-9]{32}',vid):raise ValueError('版本无效')
        target=d._dialog("FOLDER")
        if not target:return
        path=Path(target[0])/('Aetherloom-Archive-'+vid[:8]+'-'+uuid.uuid4().hex[:6])
        d._work(lambda:CloudWorld(api,d.directory/"cache",workers=int(d.data["transfer_workers"]),
                    on_progress=lambda p:d._notify('progress',p)).download(room,path,vid),
                    lambda _:d._note('副本已保存 '+str(path)))
        return True
    method=body.get('method','GET')
    if method not in ROUTES or not re.fullmatch(ROUTES[method],op):raise ValueError('操作不可用')
    result=api(base+op,body.get('data'),method=method)
    if api is not d.api:raise ValueError('登录状态已改变')
    return result


def diagnose(d,error,full=False):
    tail=''
    try:
        if d.game_log and Path(d.game_log).is_file():
            with open(d.game_log,'rb') as f:
                f.seek(max(0,f.seek(0,2)-65536))
                tail=f.read().decode('utf8','replace')
    except OSError:pass
    raw=str(error)+'\n'+tail
    kind='unknown'
    for key,pattern in [
        ('memory',r'OutOfMemoryError|Could not reserve enough|heap space|内存不足'),
        ('java',r'UnsupportedClassVersion|java.{0,24}(?:版本|不存在|不支持)|需要 Java'),
        ('dependency',r'missing mods|requires .+ version|NoClassDefFoundError|缺失依赖|缺少库'),
        ('locked',r'文件占用|session.lock|仍被游戏占用|另一个程序正在使用'),
        ('save',r'校验失败|corrupt blob|hash mismatch|损坏|缺少数据块'),
        ('agent',r'Agent|未报告|世界.{0,10}就绪|游戏控制'),
        ('network',r'通道|中继|握手|隧道|网络|身份冲突|timed out|connection refused')]:
        if re.search(pattern,raw,re.I):
            kind=key
            break
    if not full:return {'kind':kind,'error':redact(str(error))[:420]}
    relevant=[line for line in tail.splitlines() if re.search(r'ERROR|WARN|Exception|fatal|missing|caused by',line,re.I)]
    info={k:d.data.get(k) for k in ('version','memory','java','transfer_workers')}
    return redact('\n'.join(['Aetherloom '+__version__,json.dumps(info,ensure_ascii=False),kind,str(error),
                             *d.logs[-70:],*relevant[-60:]]))


def redact(text):
    text=safe(text)
    text=re.sub(r'(?i)(?:https?|wss?)://\S+', '[URL]',text)
    text=re.sub(r'(?im)^.*(?:pass(?:word)?|lease|accessToken|token|secret|ticket|sessionid|authlib|authorization|授权码|密码|凭据|邀请码|--username|signature|clientid|cookie).*$', '[private]',text)
    text=re.sub(r'(?im)(?:[a-z]:[\\/]|\\\\|/home/|/Users/).*$', '[path]',text)
    return re.sub(r'\b(?=[a-zA-Z0-9]{10}\b)(?=\w*\d)[a-zA-Z0-9]{10}\b','[code]',text)


def unread(d,api,room):
    import webview
    if d.api is not api or not (d.user or {}).get('lab'):return
    url='/api/rooms/'+room+'/messages'
    try:notes=[n for n in api(url,timeout=5) if n['unread']]
    except Exception:return
    if not notes or d.api is not api or not (d.user or {}).get('lab'):return
    esc=html.escape
    label={'en':'World notes','ja':'世界の伝言帳'}.get(d.data.get('language'),'世界留言簿')
    def card(n):
        stamp=time.strftime("%m/%d  %H:%M",time.localtime(n["stamp"]/1000))
        return ("<article><small style='float:right'>"+stamp+"</small><b>"+esc(n["actor"])+
                "</b><p>"+esc(n["text"])+"</p><small>"+esc(n["pos"])+"</small></article>")
    content="".join(map(card,notes))
    markup="""<!doctype html><meta charset="utf-8"><style>
    body{font:15px/1.65 "Segoe UI","Microsoft YaHei",sans-serif;color:#e6edff;background:linear-gradient(135deg,#20233f,#101923);margin:24px}
    small{color:#77e5ca;letter-spacing:1px}h2{margin:4px 0 18px}article{border:1px solid #ffffff21;border-radius:16px;padding:16px;background:#ffffff09;margin:10px 0}
    b{color:#c2baff}p{white-space:pre-wrap;overflow-wrap:anywhere;margin:6px 0}button{border:0;border-radius:10px;padding:9px 22px;color:white;background:#6854da;cursor:pointer;float:right}
    </style><small>AETHERLOOM　/　LABS</small><h2>"""+label+' · '+str(len(notes))+'</h2>'+content
    popup=webview.create_window(label,html=markup,on_top=True,width=460,height=460,min_size=(340,260))
    def mark():
        if d.api is api and not d.quitting:
            try:api(url+'/read',{'ids':[n['id'] for n in notes]},timeout=4)
            except Exception:pass
        if d.popup is popup:d.popup=None
    d.popup=popup
    popup.events.closed+=mark


def request_close(d):
    """Return from native FormClosing before touching WebView or the window."""
    if d.quitting:return True
    import threading
    if getattr(d,"close_dispatching",False):return False
    d.close_dispatching=True
    def dispatch():
        try:
            mode=d.data.get("close_mode")
            if d.tray is not None and mode=="tray":
                d.window.hide()
            elif not mode and d.tray is not None:
                d.window.evaluate_js("window.Loom.closeChoice()")
            elif d.job:
                d._note("请先保存并结束共享任务")
                d.window.evaluate_js("window.Loom.showTasks()")
            else:
                d.quitting=True
                if d.popup:d.popup.destroy()
                d.window.destroy()
        except Exception as error:
            d._note("关闭窗口失败 "+str(error))
        finally:d.close_dispatching=False
    threading.Thread(target=dispatch,daemon=True).start()
    return False


def tray(d):
    if sys.platform!='win32':return
    from System import Action
    from System.Drawing import Icon
    from System.Windows.Forms import NotifyIcon,ContextMenuStrip
    def install():
        icon=NotifyIcon()
        icon.Icon=Icon.ExtractAssociatedIcon(sys.executable)
        icon.Text='Aetherloom '+__version__
        menu=ContextMenuStrip()
        def show(*args):
            d.window.show()
            d.window.restore()
        def task(*args):
            show()
            d.window.evaluate_js("window.Loom.showTasks()")
        def quit_app(*args):
            if d.job:
                show()
                d._note('请先保存并结束共享任务')
                return
            d.quitting=True
            if d.popup:d.popup.destroy()
            d.window.destroy()
        def label(zh,en,ja):return {'en':en,'ja':ja}.get(d.data.get('language'),zh)
        menu.Items.Add(label('显示主窗口','Show window','表示')).Click+=show
        status=menu.Items.Add('Aetherloom')
        status.Enabled=False
        def update(*args):
            status.Text=(d.task_message or d.message)[:56]
        menu.Opening+=update
        menu.Items.Add(label('查看当前任务','Current task','タスク')).Click+=task
        menu.Items.Add(label('退出','Exit','終了')).Click+=quit_app
        icon.DoubleClick+=show
        icon.ContextMenuStrip=menu
        icon.Visible=True
        d.tray=icon
    d.window.native.Invoke(Action(install))
