from engine import *
import sys
import hostswitch
import plainmods
if __name__=='__main__' and sys.argv[1:2]==['--stop-owned-server']:
    try:
        if len(sys.argv)!=5:sys.exit(2)
        hostswitch.stop_console(int(sys.argv[2]),Path(sys.argv[3]).resolve(),int(sys.argv[4]))
    except Exception:sys.exit(2)
    sys.exit(0)
import session as net
import quickplay
import storage
from history import History
from preferences import Preferences
choices=Preferences()
from browser import Browser
from gallery import USER,library,changes,plan_changes,Item,thumbnail
from PIL import ImageTk
import tkinter as tk
from tkinter import ttk, filedialog as fd, messagebox as mb
import threading,queue,sys

from version import TITLE
import windows, clientpacks, packdialog
if __name__=='__main__' and not sys.argv[1:] and windows.activate_existing(TITLE):
    sys.exit(0)
root=tk.Tk()
root.title(TITLE)
packs=clientpacks.Packs()
root.geometry(f"970x{min(680,root.winfo_screenheight()-80)}")
root.minsize(880,660)
bg='#111720'
panel='#1c2532'
accent='#ff821f'
white='#f2f5fc'
soft='#a4b5cb'
root.configure(bg=bg)
root.option_add('*Font','{Segoe UI} 10')
style=ttk.Style()
style.theme_use('clam')
style.configure('TCombobox',padding=7,arrowsize=16)
def frame(parent,color=bg):
    return tk.Frame(parent,bg=color)
def label(p,t,c=soft,size=10):
    return tk.Label(p,text=t,fg=c,bg=p['bg'],anchor='w',font=('Segoe UI',size))
buttons=[]
def button(p,t,cmd,hi=False):
    b=tk.Button(p,text=t,command=cmd,relief='flat',bd=0,padx=14,pady=8,cursor='hand2',bg=accent if hi else '#324259',fg=bg if hi else white,activebackground='#a5efd9')
    b.pack(side='left',padx=(0,7))
    buttons.append(b)
    return b
def row(p):
    r=frame(p,p['bg'])
    r.pack(fill='x',pady=5)
    return r
def choose(var,file=False):
    v=fd.askopenfilename(filetypes=[('BeamDesk','*.zip')]) if file else fd.askdirectory()
    if v:var.set(str(Path(v)))
def pathrow(p,title,var,zip=False):
    r=row(p)
    label(r,title).pack(side='left',ipadx=4)
    tk.Entry(r,textvariable=var,bg='#111923',fg=white,insertbackground=white,relief='flat').pack(side='left',fill='x',expand=True,ipady=8,padx=8)
    button(r,'Папка',lambda:choose(var))
    if zip: button(r,'ZIP',lambda:import_pack(True))
def combo(p,title):
    r=row(p)
    label(r,title).pack(side='left',ipadx=5)
    w=ttk.Combobox(r,state='readonly')
    w.pack(side='left',expand=True,fill='x',padx=8)
    return w
prefs=APP/'BeamDesk'/'paths.json'
try:
    paths=json.loads(prefs.read_text('utf8'))
    if not isinstance(paths,dict): paths={}
except (ValueError,OSError):
    paths={}
from discovery import discover
detected=discover(paths,running)
server=tk.StringVar(value=detected['server'])
game=tk.StringVar(value=detected['game'])
launcher=tk.StringVar(value=detected['launcher'])
source=tk.StringVar(value=paths.get('source',''))
batch=paths.get('batch',[])
def set_sources(files):
    global batch
    batch=[str(p) for p in files] if len(files)>1 else []
    source.set(f'Выбрано ZIP: {len(batch)}  ·  {files[0].name} и другие' if batch else str(files[0]))
source.trace_add('write',lambda *_:batch.clear() if not source.get().startswith('Выбрано ZIP: ') else None)
profile=tk.StringVar(value=detected['profile'])
address=tk.StringVar(value=paths.get('address','127.0.0.1:30814'))
share=tk.BooleanVar(value=paths.get('share',True))
players=tk.StringVar(value='8')
cars=tk.StringVar(value='1')
def save():
    prefs.parent.mkdir(exist_ok=True)
    prefs.write_text(json.dumps(dict(server=server.get(),game=game.get(),launcher=launcher.get(),source=source.get(),batch=batch,profile=profile.get(),address=address.get(),share=share.get())),encoding='utf8')
def path(v):
    if not v.get().strip(): raise ValueError('Укажите путь')
    return Path(v.get().strip().strip('"')).resolve()
q=queue.Queue()
busy=False
startup_pending=True
play_waiting=False
def log(msg): q.put(str(msg))
def poll():
    global busy
    while not q.empty():
        x=q.get()
        if callable(x):
            try:x()
            except Exception as e:log('Ошибка • '+str(e))
        elif x is None:
            busy=False
            for b in buttons:b.configure(state='normal')
            if quick_pending or play_waiting:play_btn.configure(state='disabled')
            if quick_pending:switch_btn.configure(state='disabled')
            pack_box.configure(state='readonly')
            addr.configure(state='normal')
            progress.stop()
        else:
            journal.insert('end',x+'\n')
            journal.see('end')
    root.after(100,poll)
def job(fn):
    global busy
    if busy:return
    save()
    busy=True
    for b in buttons:b.configure(state='disabled')
    if startup_pending and not play_waiting:play_btn.configure(state='normal')
    pack_box.configure(state='disabled')
    addr.configure(state='disabled')
    progress.start(12)
    def worker():
        try:fn()
        except Exception as e:
            log('Ошибка  ·  '+str(e))
            q.put(lambda:summary.config(text='Нет проверки') if summary.cget('text')=='Проверяю…' else None)
        finally:q.put(None)
    threading.Thread(target=worker,daemon=True).start()
def error(t,e,tb):mb.showerror('Krutoi BeamDesk',str(e))
root.report_callback_exception=error
top=frame(root)
top.pack(fill='x',padx=24,pady=(15,12))
label(top,TITLE,white,18).pack(side='left')
body=frame(root,panel);body.pack(fill='both',expand=True,padx=24)
host,guest,settings=[frame(body,panel) for _ in range(3)]
def tab(p):
    for w,b in [(host,hb),(guest,gb),(settings,sb)]:
        w.pack_forget()
        b.configure(bg=accent if p==w else '#324259',fg=bg if p==w else white)
    p.pack(fill='both',expand=True,padx=20,pady=14)
sb=button(top,'Настройки',lambda:tab(settings))
gb=button(top,'Подключиться',lambda:tab(guest))
hb=button(top,'Мой сервер',lambda:tab(host))
for b in (sb,gb,hb):b.pack_configure(side='right')
play_btn=button(top,'▶  Играть',lambda:play(),True)
play_btn.configure(font=('Segoe UI',11,'bold'))
play_btn.pack_configure(padx=(15,5))
for t,v in [('Сервер',server),('BeamNG.drive',game),('Профиль BeamNG',profile),('BeamMP Launcher',launcher)]:
    pathrow(settings,t,v)
r=row(settings)
for title,var in [('Игроков',players),('Машин на игрока',cars)]:
    label(r,title).pack(side='left')
    tk.Spinbox(r,textvariable=var,from_=1,to=255,width=6).pack(side='left',padx=12,ipady=4)
tk.Checkbutton(settings,text='Показывать мой сервер и список модов в локальной сети • порт 39841',variable=share,bg=panel,fg=white,selectcolor=bg,activebackground=panel,activeforeground=white).pack(anchor='w',pady=6)
r=row(settings)
button(r,'Применить пути и обновить каталог',lambda:scan(),True)
button(r,'Найти пути автоматически',lambda:auto_paths())
def update_dev():
    import updater
    try:
        path=updater.download()
    except Exception as exc:
        q.put(lambda message=str(exc):mb.showerror('Обновление',message,parent=root))
        return
    def show():
        if not path:
            mb.showinfo(TITLE,'Более новых рабочих сборок пока нет.',parent=root)
        elif mb.askyesno(TITLE,f'Скачано и проверено\n{path}\n\nЗапустить эту версию?',parent=root):
            subprocess.Popen([str(path)],cwd=path.parent,env=dict(os.environ,PYINSTALLER_RESET_ENVIRONMENT='1'))
            root.after(150,close)
    q.put(show)
button(row(settings),'Обновить до рабочей версии',lambda:job(update_dev))
label(settings,'Импорт модпака',white,13).pack(anchor='w',pady=(10,0))
pathrow(settings,'Моды',source,True)
r=row(settings)
button(r,'Установить в кэш',lambda:import_pack())
button(r,'Убрать расширение входа',lambda:remove_bridge())
host_title=label(host,'Свой сервер',white,17);host_title.pack(anchor='w',pady=(2,10))
tiles=row(host)
cards={}
def card(p,k,t):
    b=button(p,t,lambda:browse(k))
    b.pack_configure(expand=True,fill='both')
    b.configure(compound='top',font=('Segoe UI',11,'bold'),bg='#303c4b',padx=2,pady=8)
    cards[k]=b
card(tiles,'maps','Карта');card(tiles,'repo','Моды сервера')
r=row(host)
switch_btn=button(r,'Применить и переподключиться',lambda:switch_map(),True)
button(r,'Сохранить',lambda:commit(False))
button(r,'Зайти к себе',lambda:play())
button(r,'Собрать ZIP сервера',lambda:pack())
label(host,'Перетащите сюда ZIP карт и машин. «Играть» применит текущий выбор.').pack(anchor='w')
host_info=label(host,'');host_info.pack(anchor='w',pady=8)
r=row(guest)
label(r,'Модпак',white,11).pack(side='left')
pack_box=ttk.Combobox(r,state='readonly',width=28)
pack_box.pack(side='left',fill='x',expand=True,padx=10)
button(r,'Добавить ZIP…',lambda:import_pack(True))
def reveal_client():
    from explorer import reveal
    files=packs.items.get(selected_pack())
    if not files:raise ValueError('Выберите модпак с файлами.')
    folder=cache(path(launcher))
    reveal(folder/net.cached_name(n,h) for n,h in net.check_manifest(files).items())
button(r,'Показать в проводнике',reveal_client)
r=row(guest)
addr=ttk.Combobox(r,textvariable=address,width=31)
addr.pack(side='left',fill='x',expand=True,padx=(0,8))
button(r,'Найти в сети',lambda:search())
button(r,'Мой сервер',lambda:mine())
found_label=label(guest,'IP или домен • стандартный порт 30814')
found_label.pack(anchor='w')
r=row(guest)
left=frame(r,panel);left.pack(side='left',fill='both',padx=(0,14))
card(left,'cars','Выбрать машину')
right=frame(r,panel);right.pack(side='left',fill='both',expand=True)
actions=row(right)
button(actions,'Проверить моды',lambda:check())
summary=label(actions,'Нет проверки')
summary.pack(side='left')
table=ttk.Treeview(right,columns=('name','state'),show='headings',height=6)
table.heading('name',text='Мод');table.heading('state',text='Состояние')
table.column('name',width=205);table.column('state',width=138,stretch=False)
scroll=ttk.Scrollbar(right,command=table.yview)
table.configure(yscrollcommand=scroll.set)
scroll.pack(side='right',fill='y');table.pack(fill='both',expand=True)
style.configure('Treeview',background=bg,foreground=white,fieldbackground=bg,rowheight=22,borderwidth=0)
style.configure('Treeview.Heading',background='#334358',foreground=white,relief='flat')
table.tag_configure('ok',foreground='#83e1bc');table.tag_configure('missing',foreground='#ffc184')
r=row(guest)
button(r,'Подключиться',lambda:connect(),True)
button(r,'Без машины',lambda:clear_car())
button(r,'Привязать к адресу',lambda:link_pack())
label(guest,'Без аккаунта BeamMP вход выполняется автоматически как гость.').pack(anchor='w')
catalogue={}
ad_stop=threading.Event()
servers={}
def clear_table(*_):
    table.delete(*table.get_children())
    summary.configure(text='Нет проверки')
    found_label.config(text=servers.get(address.get(),'IP или домен • стандартный порт 30814'))
def selected_pack():
    return pack_box.get() if pack_box.current()>0 else ''

def refresh_packs(name=''):
    names=sorted(packs.items,key=str.casefold)
    pack_box.configure(values=['Без модпака']+names)
    pack_box.current(names.index(name)+1 if name in names else 0)
    clear_table()
    if name in packs.items:summary.configure(text=f'{len(packs.items[name])} модов')

def link_pack():
    global auto_pack
    name=selected_pack()
    packs.link(address.get(),name)
    auto_pack=name
    log(('Привязан модпак «'+name+'»' if name else 'Привязка снята')+'  ·  '+address.get())

auto_pack=''
def change_address(*_):
    global auto_pack
    name=selected_pack()
    linked=packs.linked(address.get())
    refresh_packs(linked or (name if name!=auto_pack else ''))
    auto_pack=linked
address.trace_add('write',change_address)
pack_box.bind('<<ComboboxSelected>>',lambda event:clear_table())
change_address()
def clear_car():
    choices.choose(None)
    catalogue['car']=None;update_cards()
def update_cards():
    d=catalogue
    for k,i in [('maps',d.get('level')),('cars',d.get('car')),('repo',next((a for a in d.get('repo',[]) if a.pic and a.key in d['wanted']),None))]:
        b=cards[k]
        title={'maps':'Карта','cars':'Моя машина','repo':'Моды сервера'}[k]
        name=str(len(d.get('wanted',[])))+' выбрано из '+str(len(d.get('repo',[]))) if k=='repo' else i.name if i else 'Без машины' if k=='cars' else 'Настроить сервер'
        if k=='cars' and i:
            title=i.model.name[:32]
            name=i.name
        b.photo=None
        size=(270,136) if k=='cars' else (350,185)
        if i and i.pic:
            try:b.photo=ImageTk.PhotoImage(thumbnail(i.pic,size))
            except Exception:pass
        if not b.photo:
            from PIL import Image,ImageDraw
            im=Image.new('RGB',size,'#263448')
            x,y=size[0]//2,size[1]//2
            draw=ImageDraw.Draw(im)
            draw.rounded_rectangle((x-25,y-25,x+25,y+25),radius=12,outline='#8193ac',width=2)
            draw.line((x-12,y,x+12,y),fill=accent,width=3)
            draw.line((x,y-12,x,y+12),fill=accent,width=3)
            b.photo=ImageTk.PhotoImage(im)
        b.config(image=b.photo,text=title+'  ›\n'+(name if len(name)<34 else name[:32]+'…'))
def announce(s,proc=None):
    global ad_stop
    ad_stop.set()
    if not share.get():return
    ad_stop=threading.Event()
    stop=ad_stop
    _,data,folder=config(s)
    def run():
        if stop.wait(.65):return
        def alive():
            return proc.poll() is None if proc else running('BeamMP-Server.exe')==s
        net.advertise(stop,data.get('Name','BeamMP'),data.get('Port',30814),folder,log,alive)
    threading.Thread(target=run,daemon=True).start()
def auto_paths():
    vars={'server':server,'game':game,'launcher':launcher,'profile':profile}
    found=discover({k:v.get().strip() for k,v in vars.items()},running)
    for k,v in vars.items(): v.set(found[k])
    save()
    if not found['server']:log('BeamMP Server не найден. Для гостя он не нужен.')
    for k,title in [('game','BeamNG.drive'),('profile','профиль BeamNG'),('launcher','BeamMP Launcher')]:
        if not found[k]:log('Не найдено: '+title+'. Путь можно указать в настройках.')
    scan()

def scan():
    if not profile.get().strip():
        log('Профиль BeamNG не найден. Запустите игру один раз или укажите папку профиля в настройках.')
        return
    s=path(server) if server.get().strip() else None
    g=path(game) if game.get().strip() else None
    u=path(profile)
    def work():
        data={};folder=u/'settings/krutoiBeamDesk/unavailable'
        if s and (s/'ServerConfig.toml').exists():
            _,data,folder=config(s)
        draft=choices.read_draft(s) if data else None
        extra=[Path(p) for p in draft['extra'] if Path(p).is_file()] if draft else []
        d=library(g,folder,u,log,extra) if g and (g/'content/vehicles').is_dir() else dict(maps=[],cars=[],repo=[],mine=[])
        d.update(s=s,g=g,u=u,folder=folder,wanted={i.key for i in d['repo'] if i.active},car=None,history=History(u))
        if data:
            d['level']=next((i for i in d['maps'] if i.key.lower()==data['Map'].lower()),Item(data['Map'],data['Map'],''))
        if draft:
            d['wanted']=set(draft['mods'])
            d['level']=next((i for i in d['maps'] if i.key.lower()==draft['level'].lower()),Item(draft['level'],draft['level'],'Недоступно',enabled=False))
            missing=d['wanted']-{i.key for i in d['repo']}
            for key in missing:
                d['repo'].append(Item(key,key,'Недоступно',enabled=False,note='Нет файла'))
            if missing:log('Отсутствуют моды • '+', '.join(missing))
        def show():
            d['choices']=choices
            try:
                d['car']=choices.restore(d,u)
                if d['car'] and not choices.vehicle.exists() and sys.argv[1:]!=['--check']:
                    choices.choose(d['car'])
            except (LookupError,ValueError,OSError) as exc:log(exc)
            catalogue.clear();catalogue.update(d)
            players.set(data.get('MaxPlayers',8));cars.set(data.get('MaxCars',1))
            host_title.config(text=data.get('Name','Свой сервер')[:58])
            host_info.config(text='Порт '+str(data.get('Port',30814))+'   •   '+str(len(d['wanted']))+' модов на сервере' if data else 'Укажите папку BeamMP Server в настройках.')
            update_cards()
            if draft:host_info.config(text='Выбор восстановлен • Для применения нажмите «Сохранить».')
            if data and running('BeamMP-Server.exe')==s:announce(s)
            else:ad_stop.set()
            log('Каталог готов' if d['cars'] else 'Для выбора машины укажите папку BeamNG.drive в настройках.')
        q.put(show)
    job(work)
def checked():
    d=catalogue
    if not d.get('level') or d.get('s')!=path(server) or d.get('u')!=path(profile) or d.get('g')!=path(game):raise ValueError('Укажите пути в настройках и обновите каталог.')
    if not d.get('cars'):raise ValueError('Проверьте папку BeamNG.drive')
    return d
def browse(mode):
    d=catalogue if mode=='cars' else checked()
    if not d.get('cars'):raise ValueError('Укажите папку игры в настройках')
    if mode=='cars' and d.get('client_address')==address.get() and d.get('client_catalog'):
        d=dict(d,**d['client_catalog'])
    def pick(i):
        if mode=='cars':
            choices.choose(i)
            catalogue['car']=i
        else:
            d['level']=i;d['wanted'].update(i.needs)
            choices.draft(d,d['wanted'],i)
            host_info.config(text='Выбор сохранён • Изменения ещё не применены к серверу.')
        update_cards();return True
    def accept(wanted,preferred=None):
        extra=[i.source for i in d['repo'] if i.group=='С диска' and i.key in wanted]
        fresh=library(d['g'],d['folder'],d['u'],log,extra) if extra else d
        level=d['level']
        if level.needs-wanted and preferred:
            level=next((m for m in fresh['maps'] if m.key==preferred and m.needs<=wanted),level)
        choices.draft(d,wanted,level)
        if extra:d.update(fresh)
        d['level']=level
        d['wanted']=set(wanted)
        update_cards()
        if level.needs-wanted or not level.enabled:
            host_info.config(text='Галочки сохранены • Выберите другую карту или включите мод текущей карты.')
        else:host_info.config(text='Выбор сохранён • Для применения нажмите «Сохранить».')
        return True
    if mode=='repo':d['repo']=[i for i in d['repo'] if i.group!='С диска' or i.key in d['wanted']]
    view=Browser(root,d,mode,d['wanted'],pick,accept)
    view.rescan=scan
    if mode=='repo':view.add_archives=lambda files:handle_drop(files,view)
    windows.attach(view,lambda files:handle_drop(files,view))
    return view
def commit(start=False):
    d=checked();stopped()
    if not d['level'].enabled or d['level'].needs-d['wanted']:raise ValueError('Выберите другую карту или включите мод текущей карты.')
    missing=d['wanted']-{i.key for i in d['repo'] if i.enabled and i.source and i.source.is_file()}
    if missing:raise ValueError('Снимите галочки или верните файлы • '+', '.join(missing))
    if d['folder'].resolve().is_relative_to((d['u']/'mods').resolve()):raise ValueError('Папка сервера совпадает с локальной сборкой')
    args=(d['s'],d['level'].key,'',int(players.get()),int(cars.get()))
    diff=[('＋ ' if not i.active else '− ')+i.source.name for i in d['repo'] if i.active!=(i.key in d['wanted'])]
    if (d['folder']/CAR).exists():diff.append('− Общая стартовая машина старой версии')
    if diff and not mb.askyesno('Изменения сервера','\n'.join(diff[:16])+f'\nПрименить изменений • {len(diff)}?'):return
    def work():
        done=changes(d['folder'],d['repo'],d['wanted'],log)
        try:apply(*args)
        except Exception:
            for dst,src in reversed(done):
                if src:dst.rename(src)
                else:dst.unlink()
            raise
        choices.applied(d['s'])
        def after():
            if start:
                s=args[0]
                proc=subprocess.Popen([str(s/'BeamMP-Server.exe')],cwd=s,creationflags=subprocess.CREATE_NEW_CONSOLE)
                announce(s,proc);mine()
                log('Сервер запускается. Дождитесь готовности в консоли.')
            else:log('Настройки сервера сохранены')
            root.after(350,scan)
        q.put(lambda:root.after(120,after))
    job(work)
quick_pending=False

def play():
    global quick_pending,play_waiting
    if startup_pending:
        play_waiting=True;play_btn.configure(state='disabled');log('Играть • дождусь загрузки каталога и запущу сохранённый сервер.');return
    if busy or quick_pending:return
    s,l,u=path(server),path(launcher),path(profile)
    if not (s/'ServerConfig.toml').is_file():raise ValueError('Укажите папку собственного BeamMP Server в настройках.')
    if catalogue.get('u')!=u or catalogue.get('s')!=s:
        raise ValueError('Обновите каталог после изменения папок в настройках.')
    _,settings,folder=config(s)
    level=catalogue.get('level')
    wanted=catalogue.get('wanted')
    if level and wanted is not None and plainmods.needs_apply(settings.get('Map'),level.key,wanted,catalogue['repo']):
        log('Играть • применяю выбранную карту и моды, а не предыдущую сборку.')
        return switch_map()
    port=int(settings.get('Port',30814))
    a='127.0.0.1:'+str(port);net.endpoint(a)
    item=choices.restore(catalogue,u)
    target=cache(l);mp=u/'mods/multiplayer'
    address.set(a)
    quick_pending=True
    def work():
        try:
            moddata={}
            def prepare():
                moddata.update(net.manifest(folder))
                if item and item.needs-{n.lower() for n in moddata}:raise ValueError('Сохранённая машина требует мод, которого нет на сервере.')
                sources=[folder,u/'mods',u/'mods/repo']
                rows=list(net.inspect_mods(moddata,target,sources))
                sizes={n:(folder/n).stat().st_size for n in moddata}
                storage.budget(rows,moddata,sizes,target,mp,log)
                net.prepare(moddata,target,sources,log)
            log('Играть • запускаю BeamMP и проверяю сохранённый сервер.')
            since=time.time()
            proc,(req,r)=quickplay.launch_host(s,port,lambda:net.boot_client(u,l),prepare,
                lambda:net.request(u,l,a,item,log,True,started=True,quick=True),log,
                running=running,probe_factory=quickplay.ReadyLog)
            threading.Thread(target=watch_storage,args=(req,r,l,target,mp,moddata,since),daemon=True).start()
            q.put(lambda:announce(s,proc))
            q.put(lambda:monitor(req,r))
        except Exception:
            q.put(end_play)
            raise
    try:job(work)
    except Exception:
        end_play();raise

def switch_map():
    global quick_pending
    if busy or quick_pending:return
    d=checked()
    s,u,l,folder=d['s'],d['u'],path(launcher),d['folder']
    level,wanted=d['level'],set(d['wanted'])
    f,settings,actual=config(s)
    if actual.resolve()!=folder.resolve():raise ValueError('Папка модов изменилась. Обновите каталог.')
    if folder.resolve().is_relative_to((u/'mods').resolve()):raise ValueError('Папка сервера совпадает с локальной сборкой.')
    port=int(settings.get('Port',30814));a=f'127.0.0.1:{port}';net.endpoint(a)
    params=(level.key,int(players.get()),int(cars.get()))
    target=cache(l);mp=u/'mods/multiplayer'
    saved=None
    try:saved=choices.restore(d,u)
    except LookupError as exc:log(exc)
    if saved and saved.needs-wanted:
        log('На новой карте нет мода выбранной машины. Запущу стандартную, сохранённый выбор не изменю.')
    car=saved if saved and not saved.needs-wanted else None
    diff=sum(i.active!=(i.key in wanted) for i in d['repo'])
    if settings.get('Map')==level.key and not diff and params[1:]==(settings.get('MaxPlayers',8),settings.get('MaxCars',1)):
        raise ValueError('Выберите другую карту или измените состав модов.')
    if not mb.askyesno('Применить и переподключиться',
            f'Загрузить карту «{level.name}» и применить изменения модов: {diff}?\n\nСвоя сессия сервера перезапустится. Подключённых игроков отключит, BeamNG закрываться не будет.',
            parent=root):return
    address.set(a);quick_pending=True
    snapshot=(f.read_bytes(),{x.name.lower() for x in folder.glob('*.zip') if x.name.lower()!=CAR.lower()})
    def validate():
        if not level.enabled or level.needs-wanted:raise ValueError('Выбранная карта требует отключённый мод.')
        available={i.key:i.source for i in d['repo'] if i.enabled and i.source and i.source.is_file()}
        if wanted-available.keys():raise ValueError('Выбранные ZIP отсутствуют • '+', '.join(wanted-available.keys()))
        if not level.source or not level.source.is_file():raise ValueError('Не найден архив выбранной карты.')
        with zipfile.ZipFile(level.source) as z:
            if level.key.lstrip('/') not in z.NameToInfo:raise ValueError('Выбранной карты нет в ZIP. Обновите каталог.')
        if snapshot!=(f.read_bytes(),{x.name.lower() for x in folder.glob('*.zip') if x.name.lower()!=CAR.lower()}):
            raise ValueError('Настройки или моды сервера поменялись. Обновите каталог.')
        config_update(s,*params)
        plan_changes(folder,d['repo'],wanted)
    def work():
        recovery_queued=False
        def rejoin(proc,item):
            nonlocal recovery_queued
            data=net.manifest(folder)
            folders=[folder,u/'mods',u/'mods/repo']
            if item and item.needs-{n.lower() for n in data}:item=None
            rows=list(net.inspect_mods(data,target,folders))
            sizes={n:(folder/n).stat().st_size for n in data}
            storage.budget(rows,data,sizes,target,mp,log)
            net.prepare(data,target,folders,log)
            when=time.time()
            req,r=net.request(u,l,a,item,log,True,quick=True)
            threading.Thread(target=watch_storage,args=(req,r,l,target,mp,data,when),daemon=True).start()
            q.put(lambda:announce(s,proc))
            q.put(lambda:monitor(req,r))
            recovery_queued=True
        try:
            proc=hostswitch.switch(s,port,f,folder,validate=validate,
                preflight=lambda:net.prepare_switch(u,l,port,log),
                update_mods=lambda:changes(folder,d['repo'],wanted,log),
                apply=lambda:apply(s,params[0],'',params[1],params[2]),
                running=running,log=log,recover=lambda proc:rejoin(proc,saved))
            choices.applied(s)
            log('Новый сервер готов • '+level.name)
            rejoin(proc,car)
            q.put(lambda:root.after(300,scan))
        except Exception:
            if not recovery_queued:q.put(end_play)
            raise
    try:job(work)
    except Exception:
        end_play();raise

def end_play():
    global quick_pending
    quick_pending=False
    play_btn.configure(state='normal')
    switch_btn.configure(state='normal')

def mine():
    _,data,_=config(path(server))
    address.set('127.0.0.1:'+str(data.get('Port',30814)));tab(guest)
def search():
    def work():
        result=net.discover()
        def show():
            servers.clear();servers.update(result)
            addr.configure(values=list(result))
            if result:
                address.set(next(iter(result)))
                if len(result)>1:addr.event_generate('<Down>')
                log('Найдено серверов • '+str(len(result)))
            else:log('Нет ответов. Укажите адрес вручную или проверьте доступ по сети на хосте.')
        q.put(show)
    job(work)
def get_list(a,s):
    host,num=net.endpoint(a)
    if host in ('localhost','127.0.0.1') and s and (s/'ServerConfig.toml').exists():
        _,data,folder=config(s)
        if data.get('Port',30814)==num:
            files=net.manifest(folder)
            return files,[folder],{n:(folder/n).stat().st_size for n in files}
    try:
        info=net.remote(a,sizes=True)
        if info:return info[0],[],info[1]
    except (OSError,ValueError):pass
    return None,[],{}
def show_list(a,rows):
    if a!=address.get():return
    clear_table()
    if rows is None:summary.config(text='Список недоступен');return
    for n,state,_ in rows:table.insert('','end',values=(n,state),tags=('ok' if state in ('Готово','Есть локально') else 'missing',))
    summary.config(text=f"Доступно {sum(x[1] in ('Готово','Есть локально') for x in rows)} из {len(rows)}")
def ask_ui(callback):
    # The worker waits for the user's decision without blocking Tk's event loop.
    done=threading.Event()
    result=[]
    def invoke():
        try:result.append(callback())
        finally:done.set()
    q.put(invoke)
    done.wait()
    return result[0] if result else None

def check(join=False):
    if join and quick_pending:return
    a=address.get();net.endpoint(a)
    s=path(server) if server.get().strip() else None
    l,u=path(launcher),path(profile)
    gamepath=catalogue.get('g')
    item=catalogue.get('car')
    current=selected_pack()
    saved=packs.items.get(current)
    summary.config(text='Проверяю…')
    def work():
        data,folders,sizes=get_list(a,s)
        folders.extend([u/'mods',u/'mods/repo'])
        rows=None
        mp=u/'mods/multiplayer'
        target=cache(l)
        if saved is not None:
            required=data if data is not None else saved
            action='once'
            changes=clientpacks.difference(saved,required)
            rows=list(net.inspect_mods(required,target,folders))
            issues=[state+'  ·  '+n for n,state in changes.items()]
            for n,state,src in rows:
                if state not in ('Готово','Есть локально'):
                    issues.append(('Нет файла' if state=='Скачает BeamMP' else state)+'  ·  '+n)
            if data is None or issues:
                q.put(lambda rows=rows:show_list(a,rows))
                decision=ask_ui(lambda:packdialog.choose(root,packs,current,current,
                    issues or ['Все файлы набора доступны локально'],server=True,offline=data is None,join=join))
                if not decision:
                    q.put(lambda:summary.config(text='Проверено локально' if data is None else f'Отличий: {len(issues)}'))
                    return
                action,name=decision
                if action=='add':
                    q.put(lambda:after_job(lambda:import_pack(True,extend=True)))
                    return
                if action!='once':
                    packs.save(name,required,a,replace=action=='update')
                    q.put(change_address)
                    log('Сохранён состав сервера  ·  '+name)
                elif changes:log('Состав отличается  ·  '+str(len(changes))+' изменений')
            else:log('Модпак совпадает с сервером  ·  '+current)
            if data is None and join:
                storage.budget(rows,saved,{},target,mp,log)
                net.prepare(saved,target,folders,log)
        if data is not None:
            rows=list(net.inspect_mods(data,target,folders))
            if join:
                storage.budget(rows,data,sizes,target,mp,log)
                net.prepare(data,target,folders,log)
                rows=list(net.inspect_mods(data,target,folders))
        elif join:
            storage.space((target,0),(mp,0))
            log('Сервер не передал размеры модов. Точный расход места неизвестен.')
        if not join and data is not None and gamepath and (gamepath/'content/vehicles').is_dir():
            available={n:src or target/net.cached_name(n,data[n]) for n,state,src in rows if src or state=='Готово'}
            client_catalog=library(gamepath,u/'settings/krutoiBeamDesk/unavailable',u,lambda msg:None,client=available)
            def client_ready():
                catalogue.update(client_address=a,client_catalog=client_catalog)
                if address.get()==a and not catalogue.get('car'):
                    try:catalogue['car']=choices.restore(client_catalog,u)
                    except (LookupError,ValueError,OSError):return
                    update_cards()
            q.put(client_ready)
        def report():
            show_list(a,rows)
            if saved is not None and address.get()==a:
                if data is None:summary.config(text='Проверено локально')
                elif changes and action=='once':summary.config(text=f'Отличий от сервера: {len(changes)}')
                elif all(state in ('Готово','Есть локально') for _,state,_ in rows):summary.config(text='Модпак совпадает')
        q.put(report)
        if join:
            if data and CAR.lower() in {n.lower() for n in data}:
                log('На сервере включена общая машина версии 0.2. Хосту нужно сохранить настройки в 0.3.')
            if item and data is not None and item.needs-{n.lower() for n in data}:
                log('Машины нет в списке сервера. Выберите другую или нажмите «Без машины».');return
            own=bool(s and net.endpoint(a)[0]=='127.0.0.1' and running('BeamMP-Server.exe')==s and net.endpoint(a)[1]==config(s)[1].get('Port',30814))
            since=time.time()
            folder,r=net.request(u,l,a,item,log,own)
            threading.Thread(target=watch_storage,args=(folder,r,l,target,mp,data,since),daemon=True).start()
            q.put(lambda:monitor(folder,r))
        elif data is None:log('Хост не передал список. Вход по адресу доступен, моды проверит BeamMP.')
    job(work)
def watch_storage(folder,r,launcher,target,mp,data,since):
    seen=None
    while time.time()<r['expires']:
        time.sleep(1.5)
        try:
            if json.loads((folder/'request.json').read_text('utf8'))['id']!=r['id']:return
            result=json.loads((folder/'status.json').read_text('utf-8-sig'))
            if result['id']!=r['id']:continue
            state=result['status']
            if state in ('busy','failed','guestFailed','spawnFailed'):return
            if state not in ('connecting','joined','spawning','spawned'):continue
            stamp=(launcher/'Launcher.log').stat().st_mtime_ns
            if stamp==seen and state=='connecting':continue
            seen=stamp
            status,actual=storage.launcher_state(launcher,since)
            if status in ('space','copy'):
                log(('Мало места' if status=='space' else 'Не удалось записать мод')+' • '+str(mp.resolve()))
                return
            if status=='done' or state in ('joined','spawning','spawned'):
                storage.compact(target,mp,actual or data or {},log)
                return
        except (ValueError,OSError,KeyError):continue

def monitor(folder,r,last=''):
    try:
        active=json.loads((folder/'request.json').read_text('utf8'))
        if active['id']!=r['id']:
            if r.get('quick'):end_play()
            return
        status=json.loads((folder/'status.json').read_text('utf-8-sig'))
        if status['id']==r['id'] and last!=status['status']:
            last=status['status']
            log(dict(launcher='Ожидаю лаунчер',login='Вхожу в BeamMP как гость…',guestFailed='BeamMP не подтвердил гостевой вход. Проверьте соединение и повторите попытку.',connecting='Запрос передан BeamMP. Проверьте окно игры.',joined='Вы на сервере',spawning='На сервере. Ожидаю появления машины…',spawned='На сервере • машина появилась',spawnFailed='Вы на сервере, но появление машины не подтверждено. Проверьте конфигурацию машины.',busy='Сначала выйдите из текущей сессии BeamMP',failed='BeamMP не выполнил запрос').get(last,last))
            if last in ('busy','guestFailed','failed','joined','spawned','spawnFailed'):
                if r.get('quick'):end_play()
                return
    except (ValueError,OSError,KeyError):pass
    if time.time()<r['expires']:root.after(1200,lambda:monitor(folder,r,last))
    else:
        if r.get('quick'):end_play()
        log('Нет подтверждения от игры. Проверьте окно BeamMP.')
def connect():check(True)
def pack():
    if not server.get().strip(): raise ValueError('Укажите папку сервера BeamMP в настройках.')
    folder=config(path(server))[2]
    hub=Path('E:/Krutoi BeamDesk')
    out=fd.asksaveasfilename(initialdir=str(hub) if (hub/'migration.json').is_file() else None,initialfile='BeamDesk-Mods.zip',defaultextension='.zip',filetypes=[('ZIP','*.zip')])
    if out:job(lambda:export(folder,Path(out),log))
def after_job(callback):
    if busy:root.after(100,lambda:after_job(callback))
    else:callback()

def handle_drop(files,view=None):
    if not files:return
    if busy:
        after_job(lambda:handle_drop(files,view));return
    if view and not view.winfo_exists():view=None
    if not view and isinstance(root.grab_current(),Browser):view=root.grab_current()
    if root.grab_current() not in (None,view):
        log('Закройте диалог и перетащите ZIP ещё раз.');return
    if any(Path(f).suffix.lower()!='.zip' or not Path(f).is_file() for f in files):
        mb.showwarning(TITLE,'Выберите только ZIP-файлы.',parent=view or root);return
    try:kind=plainmods.route(files)
    except (OSError,ValueError) as exc:mb.showwarning(TITLE,str(exc),parent=view or root);return
    if kind=='mod' and (host.winfo_manager()=='pack' or (view and view.kind=='repo')):
        try:install_server_mods(files,view)
        except (OSError,ValueError) as exc:mb.showwarning(TITLE,str(exc),parent=view or root)
        return
    if view:
        view.back_or_close()
        if view.winfo_exists():return
    import_pack(files=files)

def install_server_mods(files,view=None):
    """Add archives to the selected host draft; never restart the playing server here."""
    if quick_pending:
        log('Дождитесь переподключения, затем перетащите ZIP ещё раз.');return
    d=checked()
    s,u,g,folder=d['s'],d['u'],d['g'],d['folder']
    parked=folder.parent/'BeamDesk-disabled'
    if folder.resolve().is_relative_to((u/'mods').resolve()) or parked.resolve().is_relative_to((u/'mods').resolve()):
        raise ValueError('Папка сервера совпадает с локальной сборкой.')
    # The repo window saves every toggle. Take its most recent in-memory choice
    # before closing it. Reopen the same catalog after the worker finishes.
    wanted=set(view.wanted if view and view.kind=='repo' else d['wanted'])
    level=d['level']
    extra=[i.source for i in d['repo'] if i.group=='С диска' and i.source and i.key in wanted]
    kinds=view.kind if view else ''
    if view:view.finish()
    def work():
        try:
            existing=[i.source for i in d['repo'] if i.source]
            for p in (parked,folder,u/'mods',u/'mods/repo'):
                existing.extend(mods(p) if p.is_dir() else ())
            known=plainmods.catalog_names(existing)
            def persist(added):
                fresh=library(g,folder,u,log,extra)
                fresh.update(s=s,g=g,u=u,folder=folder)
                missing=added-{i.key for i in fresh['repo'] if i.enabled}
                if missing:raise ValueError('Не удалось добавить ZIP в каталог: '+', '.join(sorted(missing)))
                selected=next((m for m in fresh['maps'] if m.key.lower()==level.key.lower()),level)
                choices.draft(fresh,wanted|added,selected)
                fresh.update(level=selected,wanted=wanted|added)
                return fresh,len(added)
            fresh,count=plainmods.stage_mods(files,parked,known,persist)
            def show():
                catalogue.update(fresh);update_cards()
                host_info.config(text=f'ZIP в сборке: {count} • «Играть» применит выбор.')
                log(f'Добавлено в сборку: {count} ZIP. Игра и сервер не перезапускались.')
            q.put(show)
        finally:
            if kinds:q.put(lambda:root.after(200,lambda:after_job(lambda:browse(kinds))))
    job(work)
def import_pack(choose_new=False,files=None,extend=False):
    if busy:return
    if choose_new:
        files=fd.askopenfilenames(parent=root,filetypes=[('Моды и наборы BeamDesk','*.zip')])
        if not files:return
    sources=unique_sources(files or batch or [path(source)])
    tab(guest)
    if not launcher.get().strip() or not (path(launcher)/'Launcher.cfg').is_file():
        set_sources(sources)
        tab(settings)
        log('ZIP выбраны. Укажите папку BeamMP Launcher и нажмите «Установить в кэш».')
        return
    dst=cache(path(launcher))
    current=selected_pack()
    match=PART.fullmatch(sources[0].name)
    base=(match['base'] if match else sources[0].stem) if len(sources)==1 else 'Модпак'
    decision=packdialog.choose(root,packs,current,base,
        [p.name+('  ·  все части' if PART.fullmatch(p.name) else '') for p in sources],extend=extend)
    if not decision:return
    action,name=decision
    previous=packs.items[current] if action in ('copy','update') else {}
    set_sources(sources)
    def work():
        def save_manifest(files):
            packs.save(name,clientpacks.combine(previous,files),replace=action=='update')
        sync(sources,dst,True,log,on_ready=save_manifest)
        def done():
            refresh_packs(name)
            log(f'Модпак «{name}» выбран  ·  {len(packs.items[name])} модов')
        q.put(done)
    job(work)
def remove_bridge():
    u=path(profile)
    if not mb.askyesno('Krutoi BeamDesk','Удалить расширение входа из профиля?'):return
    (u/'settings/krutoiBeamDesk/request.json').unlink(missing_ok=True)
    for f,body in net.bridge_paths(u):
        if f.exists() and f.read_text('utf8')==body:f.unlink()
    log('Расширение отключится после перезапуска игры.')
progress=ttk.Progressbar(root,mode='indeterminate')
progress.pack(fill='x',padx=24,pady=(10,3))
journal=tk.Text(root,height=3,bg=bg,fg=accent,relief='flat',font=('Segoe UI',10),wrap='word')
journal.pack(fill='x',padx=24,pady=(0,10))
tab(host if server.get() and (Path(server.get())/'ServerConfig.toml').is_file() else guest)
poll()
if sys.argv[1:]!=['--check']:windows.install(root,handle_drop)
def initial_scan():
    if busy:root.after(100,initial_scan);return
    scan()
    def finish():
        global startup_pending,play_waiting
        if busy:root.after(100,finish);return
        startup_pending=False
        if play_waiting:
            play_waiting=False;play_btn.configure(state='normal')
            try:play()
            except Exception as exc:log('Не удалось запустить • '+str(exc))
    root.after(100,finish)
root.after(180,initial_scan)
def close():
    if busy:mb.showinfo('Krutoi BeamDesk','Дождитесь окончания операции.')
    else:ad_stop.set();save();root.destroy()
root.protocol('WM_DELETE_WINDOW',close)
if sys.argv[1:]==['--check']:
    root.withdraw()
    save=lambda:None
    share.set(False)
    def verify():
        if busy:
            root.after(100,verify);return
        Path('smoke03.txt').write_text(journal.get('1.0','end')+str([b.cget('text') for b in cards.values()]),encoding='utf8')
        root.destroy()
    root.after(600,verify)
root.mainloop()
