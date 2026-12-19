from gallery import *
import explorer
from history import History
import tkinter as tk
from tkinter import messagebox as mb,filedialog as fd
from PIL import ImageTk
from tkinter import ttk,simpledialog
from preferences import Preferences
import threading,queue

dark='#171b23';grey='#303c4b';orange='#ff791c';white='#fafafa';soft='#c4ceda'
class Browser(tk.Toplevel):
    def __init__(self,parent,data,mode,wanted,pick,accept):
        super().__init__(parent,bg=dark)
        self.title('Krutoi BeamDesk • Каталог')
        self.geometry(f'{min(1440,self.winfo_screenwidth()-70)}x{min(875,self.winfo_screenheight()-100)}')
        self.minsize(820,520)
        self.transient(parent)
        self.data,self.mode,self.wanted,self.pick,self.accept=data,mode,set(wanted),pick,accept
        self.images={}
        self.kind=mode
        self.hist=data.get('history') or History(data.get('u',USER))
        self.recent=self.hist.sort.get(mode,False)
        self.model=None
        self.seq=0
        self.tasks=queue.Queue()
        self.ready=queue.Queue()
        top=tk.Frame(self,bg=dark);top.pack(fill='x',padx=15,pady=12)
        def btn(p,t,cmd,hi=False):
            tk.Button(p,text=t,command=cmd,bg=orange if hi else grey,fg=dark if hi else white,relief='flat',bd=0,padx=14,pady=8,cursor='hand2').pack(side='left',padx=3)
        btn(top,'‹  Назад',self.back)
        self.titlebar=tk.Label(top,bg=dark,fg=white,font=('Segoe UI',17,'bold italic'))
        self.titlebar.pack(side='left',padx=10)
        self.sorter=tk.Button(top,text='Недавние' if self.recent else 'По умолчанию',command=self.toggle,relief='flat',bd=0,padx=10,pady=8,bg=grey,fg=white,cursor='hand2')
        self.sorter.pack(side='right',padx=8)
        self.query=tk.StringVar()
        self.query.trace_add('write',lambda *a:self.draw())
        tk.Entry(top,textvariable=self.query,bg=grey,fg=white,insertbackground=white,relief='flat',width=22).pack(side='right',ipady=7)
        tk.Label(top,text='Поиск   ',bg=dark,fg=soft).pack(side='right')
        foot=tk.Frame(self,bg=dark);foot.pack(side='bottom',fill='x',padx=16,pady=10)
        if mode=='repo':
            self.store=data.get('choices') or Preferences()
            self.pack_level=None
            self.initial_wanted=set(self.wanted)
            line=tk.Frame(self,bg=dark)
            line.pack(fill='x',padx=18,pady=(0,10))
            tk.Label(line,text='Модпак   ',fg=soft,bg=dark).pack(side='left')
            self.pack_box=ttk.Combobox(line,state='readonly',width=24)
            self.pack_box.pack(side='left',padx=(0,10))
            self.pack_box.bind('<<ComboboxSelected>>',self.load_pack)
            btn(line,'Сохранить как…',self.save_pack,True)
            btn(line,'Обновить',lambda:self.save_pack(True))
            btn(line,'Удалить',self.delete_pack)
            btn(foot,'Показать в проводнике',lambda:explorer.reveal(
                i.source for i in self.data['repo'] if i.key in self.wanted))
            self.refresh_packs()
            btn(foot,'+ ZIP с диска',self.external)
            btn(foot,'Готово',self.submit,True)
        elif mode=='cars':
            btn(foot,'Мои конфиги',lambda:self.go('mine'))
            btn(foot,'Все машины',lambda:self.go('cars'))
            btn(foot,'Без машины',lambda:self.select(None))
        self.status=tk.Label(foot,bg=dark,fg=soft)
        self.status.pack(side='right')
        bar=tk.Scrollbar(self);bar.pack(side='right',fill='y')
        self.c=c=tk.Canvas(self,bg='#394653',highlightthickness=0,yscrollcommand=bar.set)
        bar.config(command=c.yview);c.pack(fill='both',expand=True)
        self.timer=None
        c.bind('<Configure>',self.resize)
        self.bind('<MouseWheel>',lambda e:c.yview_scroll(-int(e.delta/60),'units'))
        self.bind('<Escape>',lambda e:self.back())
        self.protocol('WM_DELETE_WINDOW',self.back_or_close)
        threading.Thread(target=self.worker,daemon=True).start()
        self.tick=self.after(30,self.poll)
        self.grab_set()
    def finish(self):
        self.seq+=1
        self.after_cancel(self.tick)
        if self.timer:self.after_cancel(self.timer)
        self.tasks.put(None)
        self.images={}
        self.query.trace_remove('write',self.query.trace_info()[0][1])
        self.grab_release()
        self.destroy()
        self.query=None
    def worker(self):
        cached=lru_cache(180)(thumbnail)
        while True:
            job=self.tasks.get()
            if job is None:return
            seq,id,pic,size=job
            if seq!=self.seq:continue
            try:self.ready.put((seq,id,cached(pic,size)))
            except Exception:pass
    def poll(self):
        for _ in range(12):
            if self.ready.empty():break
            seq,id,image=self.ready.get()
            if seq==self.seq:
                self.images[id]=ImageTk.PhotoImage(image)
                self.c.itemconfigure(id,image=self.images[id])
        self.tick=self.after(30,self.poll)
    def resize(self,e):
        if self.timer:self.after_cancel(self.timer)
        self.timer=self.after(120,self.draw)
    def toggle(self):
        self.recent=not self.recent
        self.hist.sort[self.kind]=self.recent
        self.hist.write()
        self.sorter.config(text='Недавние' if self.recent else 'По умолчанию')
        self.draw()
    def go(self,mode,model=None):
        self.model=model;self.mode=mode;self.query.set('')
    def back(self):
        if self.model or self.mode=='mine':self.go('cars')
        else:self.back_or_close()
    def back_or_close(self):
        if self.kind=='repo':self.submit()
        else:self.finish()
    def autosave(self):
        self.store.draft(self.data,self.wanted,self.data['level'])
    def context(self,event,item):
        path=item.personal or item.source
        if not path or not path.is_file():
            mb.showinfo('Проводник','Файл не найден.',parent=self)
            return
        menu=tk.Menu(self,tearoff=False)
        menu.add_command(label='Показать в проводнике',command=lambda:explorer.reveal([path]))
        protected=(item.group=='Игра' or path.resolve().is_relative_to((self.data['g']/'content').resolve())
                   or path.name.lower() in ('beammp.zip',CAR.lower()))
        if not protected:
            menu.add_command(label='Переместить в корзину…',command=lambda:self.trash(path))
        try:menu.tk_popup(event.x_root,event.y_root)
        finally:menu.destroy()

    def trash(self,path):
        if path.parent.resolve()==self.data['folder'].resolve() and running('BeamMP-Server.exe'):
            mb.showwarning('Сервер запущен','Сначала остановите сервер.',parent=self)
            return
        note='\n\nВ корзину попадёт весь архив со всем его содержимым.' if path.suffix.lower()=='.zip' else ''
        if not mb.askyesno('Переместить в корзину?',str(path.absolute())+note,parent=self,default='no'):return
        if not explorer.recycle(path):return
        for mod in self.data['repo']:
            if mod.source==path:self.wanted.discard(mod.key)
        if self.kind!='cars':self.autosave()
        self.finish()
        self.master.after_idle(self.rescan)

    def select(self,item):
        if item and not item.enabled and not (self.mode=='repo' and item.key in self.wanted):
            mb.showwarning('Недоступно','Не найден архив модели или ZIP повреждён.',parent=self)
            return
        if self.mode=='repo':
            self.wanted.symmetric_difference_update([item.key])
            self.autosave()
            self.hist.mark('repo',item)
            self.show_pack_name()
            self.draw(True)
        elif self.mode=='cars':
            previous=self.data.get('car')
            if not previous or previous.model.key!=item.key:
                default=Item('Заводская комплектация','','По умолчанию',item.pic,item.needs)
                default.model=item
                self.pick(default)
                self.data['car']=default
            self.hist.mark('cars',item)
            self.go('configs',item)
        elif self.pick(item):
            self.hist.mark(self.kind,item)
            self.finish()
    def import_selection(self,files):
        from engine import validate
        known={i.key:i for i in self.data['repo']}
        added={}
        for path in files:
            p=Path(path).resolve()
            key=validate(p.name).lower()
            if key in (CAR.lower(),'beammp.zip') or not zipfile.is_zipfile(p):
                raise ValueError('Недоступный мод • '+p.name)
            item=known.get(key) or added.get(key)
            if item and (not item.source or not item.source.samefile(p)):
                raise ValueError('Имя уже занято в каталоге сервера • '+p.name)
            if not item:
                item=Item(p.stem,key,'С диска',source=p,note='Только сервер')
                with zipfile.ZipFile(p) as archive:
                    item.is_map=any(n.lower().startswith('levels/') and n.lower().endswith('/info.json') for n in archive.namelist())
            added[key]=item
        if not added:return
        n=1
        while f'Модпак {n}' in self.packs:n+=1
        name=simpledialog.askstring('Импорт модов сервера',f'Новый модпак из {len(added)} ZIP заменит текущий выбор. Название',initialvalue=f'Модпак {n}',parent=self)
        if not name or not name.strip():return
        name=name.strip()
        if any(k.casefold()==name.casefold() for k in self.packs):raise ValueError('Название занято')
        self.store.save_pack(name,added.values(),set(added),self.data.get('level'))
        self.data['repo'].extend(i for k,i in added.items() if k not in known)
        self.wanted=set(added)
        self.refresh_packs(name)
        self.pack_level=self.packs[name].get('level') or ''
        self.autosave()
        self.query.set('')

    def external(self):
        for path in fd.askopenfilenames(parent=self,filetypes=[('Моды','*.zip')]):
            p=Path(path); key=p.name.lower()
            if key in (CAR.lower(),'beammp.zip') or any(i.key==key for i in self.data['repo']) or not zipfile.is_zipfile(p):
                mb.showwarning('Пропущено','Имя занято или некорректный архив • '+p.name,parent=self)
                continue
            item=Item(p.stem,key,'С диска',source=p,note='Только сервер')
            self.data['repo'].append(item);self.wanted.add(key)
            self.autosave()
        self.show_pack_name()
        self.query.set('')
    def refresh_packs(self,name=None):
        self.packs=self.store.packs()
        self.pack_box['values']=sorted(self.packs,key=str.casefold)
        self.active_pack=name or next((k for k,v in self.packs.items() if set(v['files'])==self.wanted),'')
        self.show_pack_name()
    def show_pack_name(self):
        name=self.active_pack
        changed=name and set(self.packs[name]['files'])!=self.wanted
        self.pack_box.set((name+('  • изменён' if changed else '')) if name else 'Текущий выбор')
    def save_pack(self,update=False):
        if update and self.active_pack:
            name=self.active_pack
        else:
            n=1
            while f'Модпак {n}' in self.packs:n+=1
            name=simpledialog.askstring('Сохранить модпак','Название набора',initialvalue=f'Модпак {n}',parent=self)
            if not name:return
            name=name.strip()
            name=next((k for k in self.packs if k.casefold()==name.casefold()),name)
        if name in self.packs and not mb.askyesno('Обновить модпак',f'Заменить набор «{name}» текущим выбором?',parent=self):return
        self.store.save_pack(name,self.data['repo'],self.wanted,self.data.get('level'))
        self.refresh_packs(name)
        self.pack_level=self.packs[name].get('level') or ''
        self.status.config(text=f'Сохранено • {len(self.wanted)} модов')
    def load_pack(self,event=None):
        name=self.pack_box.get()
        try:wanted,extra,level=self.store.load_pack(name,self.data['repo'])
        except (KeyError,ValueError,OSError,zipfile.BadZipFile) as exc:
            self.show_pack_name()
            mb.showwarning('Модпак недоступен',str(exc),parent=self)
            return
        self.data['repo'].extend(extra)
        self.wanted=wanted
        self.active_pack=name
        self.pack_level=level or ''
        self.autosave()
        self.show_pack_name()
        self.query.set('')
    def delete_pack(self):
        name=self.active_pack
        if not name:return
        if not mb.askyesno('Удалить модпак',f'Удалить «{name}» из списка? ZIP и выбор на сервере сохранятся.',parent=self):return
        self.store.delete_pack(name)
        self.refresh_packs()
    def submit(self):
        if (self.wanted==self.initial_wanted and self.pack_level is None) or self.accept(self.wanted,self.pack_level):self.finish()
    def draw(self,keep=False):
        self.seq+=1
        c=self.c;old=c.yview()[0];c.delete('all');self.images={}
        repo=self.mode=='repo'
        w=max(750,c.winfo_width())-32
        cols=max(1,(w+8)//(435 if repo else 197))
        width=(w+8)//cols-8
        h=115 if repo else int(width*.51)+40
        if self.model:
            default=Item('Заводская комплектация','','По умолчанию',self.model.pic,self.model.needs)
            default.model=self.model
            items=[default]+self.model.configs;title=self.model.name
        else:
            items=self.data[self.mode]
            title=dict(maps='Карты',cars='Все машины',repo='Моды сервера',mine='Мои конфиги')[self.mode]
        self.titlebar.config(text=' /  '+title[:20])
        groups={};query=self.query.get().strip().casefold()
        for i in items:
            if query not in (i.name+' '+i.key+' '+i.note+' '+getattr(getattr(i,'model',None),'name','')).casefold():continue
            group=i.group
            if self.mode=='mine':group=i.model.name if i.enabled else 'Модель не установлена'
            if self.mode=='cars' and i.note.lower() in ('prop','trailer','utility'):group='Прицепы и объекты'
            if repo:
                category='Карты' if getattr(i,'is_map',False) else 'Контент и машины'
                group=('Выбрано  /  ' if i.key in self.wanted else 'Не выбрано  /  ')+category
            elif self.recent and self.mode!='maps':group='Недавние'
            groups.setdefault(group,[]).append(i)
        y=6
        order=[prefix+kind for prefix in ('Выбрано  /  ','Не выбрано  /  ') for kind in ('Карты','Контент и машины')]+['С диска','По умолчанию','Мои конфиги','На сервере','Игра','Локальные моды','Из BeamNG.drive']
        for group in sorted(groups,key=lambda g:order.index(g) if g in order else 99):
            entries=sorted(groups[group],key=lambda i:self.hist.rank(self.kind,i) if self.recent else i.name.lower())
            c.create_polygon(18,y+28,25,y+9,34,y+9,27,y+28,fill=orange)
            text=c.create_text(41,y+18,text=f'{group}   ({len(entries)})',anchor='w',fill=white,font=('Segoe UI',12,'bold italic'))
            c.create_line(c.bbox(text)[2]+14,y+20,w+16,y+20,fill='#607080')
            y+=38
            for j,i in enumerate(entries):
                x=16+(j%cols)*(width+8);t=y+(j//cols)*(h+8)
                tag='card'+str(id(i));selected=repo and i.key in self.wanted
                edge=c.create_rectangle(x,t,x+width,t+h,fill=grey if repo else dark,outline=orange if selected else '#263441',width=2,tags=tag)
                iw,ih=(h,h) if repo else (width,h-40)
                c.create_rectangle(x+1,t+1,x+iw-1,t+ih-1,fill='#416581',outline='',tags=tag)
                c.create_text(x+iw//2,t+ih//2,text='◇' if i.enabled else '!',fill=white,font=('Segoe UI',28,'bold'),tags=tag)
                if i.pic:
                    image=c.create_image(x+1,t+1,anchor='nw',tags=tag)
                    self.tasks.put((self.seq,image,i.pic,(iw-2,ih-2)))
                def caption(left,cy,s,color=white,bold=True,limit=width-16):
                    obj=c.create_text(left,cy,text=s,fill=color,font=('Segoe UI',10 if bold else 9,'bold' if bold else 'normal'),anchor='w',tags=tag)
                    while s and c.bbox(obj)[2]>left+limit:
                        s=s[:-2];c.itemconfig(obj,text=s+'…')
                if repo:
                    for dy,s,color,bold in [(19,i.name,white,True),(47,getattr(i,'desc',i.key),soft,False),(90,i.note if i.enabled else ('Нет файла' if not i.source else 'Повреждённый архив'),orange if selected else soft,False)]:
                        caption(x+h+13,t+dy,s,color,bold,width-h-60)
                    c.create_rectangle(x+width-36,t+46,x+width-15,t+67,fill=orange if selected else dark,outline=orange if selected else soft,tags=tag)
                    if selected:c.create_text(x+width-25,t+56,text='✓',fill=dark,font=('Segoe UI',13,'bold'),tags=tag)
                else:
                    caption(x+8,t+h-20,i.name,white if i.enabled else soft)
                    badge='Нет модели' if not i.enabled else str(len(i.configs)) if i.configs else 'Мой' if i.personal else ''
                    if badge:
                        c.create_rectangle(x+width-16-9*len(badge),t+1,x+width-1,t+25,fill=dark,outline='',tags=tag)
                        c.create_text(x+width-8,t+12,text=badge,fill=white,anchor='e',tags=tag)
                c.tag_bind(tag,'<Button-3>',lambda e,i=i:self.context(e,i))
                c.tag_bind(tag,'<Button-1>',lambda e,i=i:self.select(i))
                c.tag_bind(tag,'<Enter>',lambda e,k=edge:(c.config(cursor='hand2'),c.itemconfig(k,outline=orange)))
                c.tag_bind(tag,'<Leave>',lambda e,k=edge,s=selected:(c.config(cursor=''),c.itemconfig(k,outline=orange if s else '#263441')))
            y+=((len(entries)+cols-1)//cols)*(h+8)+4
        if not groups:c.create_text(25,40,text='Ничего не найдено',fill=white,anchor='w')
        c.config(scrollregion=(0,0,w,max(y+10,c.winfo_height())))
        c.yview_moveto(old if keep else 0)
        self.status.config(text=f'На сервере после применения  •  {len(self.wanted)}' if repo else f'Найдено  •  {sum(map(len,groups.values()))}')
