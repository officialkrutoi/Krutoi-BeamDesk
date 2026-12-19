import tkinter as tk
from tkinter import ttk, messagebox

BG='#1c2532'
FG='#f2f5fc'
MUTED='#b4c3d6'
ACCENT='#ff821f'


def choose(root,packs,current,base,lines,*,server=False,offline=False,join=False,extend=False):
    win=tk.Toplevel(root,bg=BG)
    win.transient(root)
    win.title('Krutoi BeamDesk  •  Модпаки')
    win.resizable(False,False)
    box=tk.Frame(win,bg=BG)
    box.pack(padx=22,pady=18)
    def label(text,color=MUTED,size=10):
        tk.Label(box,text=text,bg=BG,fg=color,font=('Segoe UI',size),justify='left',
                 wraplength=545).pack(anchor='w',pady=(0,7))
    title='Импорт модпака'
    if server:title='Проверка модпака' if offline else 'Состав сервера и модпака'
    label(title,FG,16)
    if current:label('Выбран набор «'+current+'»')
    if offline:label('Сервер не передал список. Проверены только локальные файлы.',ACCENT)
    area=tk.Frame(box,bg=BG)
    area.pack(fill='x',pady=(0,12))
    listing=tk.Listbox(area,width=70,height=min(8,max(2,len(lines))),bg='#111720',fg=FG,
                       relief='flat',bd=0,highlightthickness=0,selectbackground='#324259')
    bar=ttk.Scrollbar(area,command=listing.yview)
    listing.configure(yscrollcommand=bar.set)
    bar.pack(side='right',fill='y')
    listing.pack(fill='x',expand=True)
    for line in lines:listing.insert('end',line)
    result=[]
    mode=tk.StringVar(value='once' if server else 'update' if current and extend else 'new')
    name=tk.StringVar(value=packs.suggest(base))
    entry=tk.Entry(box,textvariable=name,bg='#111720',fg=FG,insertbackground=FG,relief='flat')
    def refresh():
        entry.configure(state='normal' if mode.get() in ('new','copy') else 'disabled')
    def option(key,text):
        tk.Radiobutton(box,text=text,variable=mode,value=key,command=refresh,bg=BG,fg=FG,
            activebackground=BG,activeforeground=FG,selectcolor='#111720',anchor='w').pack(fill='x',pady=2)
    if server:
        option('once','Продолжить без изменения набора' if join else 'Оставить как есть')
        option('add','Выбрать ZIP для дополнения набора')
        if not offline:
            option('update','Обновить выбранный набор по списку сервера')
            option('new','Сохранить список сервера отдельным модпаком')
        label('Сохранение меняет список. Недостающие файлы при входе скачивает BeamMP.')
    else:
        option('new','Создать новый модпак')
        if current:
            option('update','Дополнить выбранный набор и обновить совпадающие имена')
            option('copy','Дополнить набор и сохранить отдельной копией')
        label('Устанавливайте только доверенные ZIP. Остальные моды останутся в кэше.')
    if not offline:entry.pack(fill='x',ipady=7,pady=(0,12))
    refresh()
    def submit(*_):
        action=mode.get()
        value=name.get().strip() if action in ('new','copy') else current
        if action in ('new','copy') and (not value or len(value)>60 or not value.isprintable()
                or any(n.casefold()==value.casefold() for n in packs.items)):
            return messagebox.showwarning('Название','Укажите свободное название от 1 до 60 символов.',parent=win)
        result.append((action,value))
        win.destroy()
    foot=tk.Frame(box,bg=BG)
    foot.pack(fill='x')
    for text,cmd,color,fg in [('Продолжить' if server else 'Установить',submit,ACCENT,'#111720'),('Отмена',win.destroy,'#324259',FG)]:
        tk.Button(foot,text=text,command=cmd,bg=color,fg=fg,relief='flat',padx=16,pady=7).pack(side='left',padx=(0,8))
    win.bind('<Escape>',lambda e:win.destroy())
    win.bind('<Return>',submit)
    win.update_idletasks()
    x=root.winfo_rootx()+(root.winfo_width()-win.winfo_width())//2
    y=root.winfo_rooty()+max(0,(root.winfo_height()-win.winfo_height())//2)
    win.geometry(f'+{max(0,x)}+{max(0,y)}')
    win.grab_set()
    win.focus_set()
    win.wait_window()
    return result[0] if result else None
