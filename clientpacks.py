"""Client manifests reference BeamMP's shared cache, never server configuration."""
import json
from engine import APP
from preferences import write
from session import endpoint, check_manifest


def server_key(address):
    host,port=endpoint(address)
    return f'{host.lower()}:{port}'


def combine(previous,added):
    new={name.casefold() for name in added}
    return {n:h for n,h in previous.items() if n.casefold() not in new} | added


def difference(saved,server):
    known={n.casefold():h for n,h in saved.items()}
    required={n.casefold() for n in server}
    changes={}
    for name,h in server.items():
        key=name.casefold()
        if key not in known:changes[name]='Нет в наборе'
        elif known[key]!=h:changes[name]='Новая версия'
    for name in saved:
        if name.casefold() not in required:changes[name]='Не нужен серверу'
    return changes


class Packs:
    def __init__(self,path=APP/'BeamDesk'/'client-packs.json'):
        self.path=path
        self.reload()

    def reload(self):
        data=json.loads(self.path.read_text('utf8')) if self.path.exists() else {}
        self.items=data.get('packs',{})
        self.links=data.get('servers',{})

    def linked(self,address):
        try:return self.links.get(server_key(address),'')
        except ValueError:return ''

    def suggest(self,base):
        name=base=base.strip()[:54] or 'Модпак'
        i=1
        used={n.casefold() for n in self.items}
        while name.casefold() in used:
            i+=1
            name=f'{base} ({i})'
        return name

    def save(self,name,files,address='',replace=False):
        self.reload()
        if not name.strip() or len(name)>60 or not name.isprintable():
            raise ValueError('Введите название от 1 до 60 символов.')
        if not replace and any(n.casefold()==name.casefold() for n in self.items):
            raise ValueError('Название занято. Выберите другое имя.')
        if len({n.casefold() for n in files})!=len(files):raise ValueError('Повторяющиеся имена модов')
        items={**self.items,name:check_manifest(files)}
        links=self.links.copy()
        if address:links[server_key(address)]=name
        write(self.path,dict(packs=items,servers=links))
        self.items,self.links=items,links

    def link(self,address,name):
        links=self.links.copy()
        if name:links[server_key(address)]=name
        else:links.pop(server_key(address),None)
        write(self.path,dict(packs=self.items,servers=links))
        self.links=links
