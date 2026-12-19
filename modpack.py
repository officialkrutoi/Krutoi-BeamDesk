
import hashlib
import re
from contextlib import contextmanager
from pathlib import Path
import tempfile

PART_LIMIT = 1_999_000_000
BLOCK = 1024 * 1024
PART = re.compile(r'(?P<base>.+)\.(?P<fingerprint>[a-f0-9]{16})\.part(?P<i>[0-9]{3,5})-of-(?P<n>[0-9]{3,5})\.zip', re.I)

def publish(archive, output, cap, log):
    size = archive.stat().st_size
    if size <= cap:
        archive.rename(output)  # On Windows, never replace a file implicitly.
        return [output]
    from storage import space
    space((output.parent, size))
    count = (size + cap - 1) // cap
    if count > 10000:
        raise ValueError('Слишком много частей архива')
    with archive.open('rb') as src:
        fingerprint = hashlib.file_digest(src, 'sha256').hexdigest()[:16]
        src.seek(0)
        prefix = output.stem + '.' + fingerprint
        names = [f'{prefix}.part{i:03d}-of-{count:03d}.zip'
                 for i in range(1, count+1)]
        with tempfile.TemporaryDirectory(dir=output.parent, prefix='beamdesk-build-') as tmp:
            tmp = Path(tmp)
            for i, name in enumerate(names, 1):
                remaining = min(size - (i-1)*cap, cap)
                with (tmp/name).open('xb') as dst:
                    while remaining:
                        chunk = src.read(min(BLOCK, remaining))
                        if not chunk:
                            raise ValueError('Временный архив изменился во время упаковки')
                        dst.write(chunk)
                        remaining -= len(chunk)
                log(f'Подготовлена часть {i}/{count}  ·  {name}')
            paths = [output.parent/name for name in names]
            if any(path.exists() for path in paths):
                raise FileExistsError('Этот комплект уже существует. Выберите другое имя.')
            published = []
            try:
                for path in paths:
                    (tmp/path.name).rename(path)
                    published.append(path)
            except OSError:
                for path in published:
                    path.unlink(missing_ok=True)
                raise
            return paths

@contextmanager
def open_archive(source, target, log):
    match = PART.fullmatch(source.name)
    if not match:
        yield source
        return
    from storage import space
    base, fingerprint = match['base'], match['fingerprint'].lower()
    count = int(match['n'])
    if not 2 <= count <= 10000 or not 1 <= int(match['i']) <= count:
        raise ValueError('Неверный номер части архива')
    parts = [source.with_name(f'{base}.{fingerprint}.part{i:03d}-of-{count:03d}.zip')
             for i in range(1, count+1)]
    missing = [p.name for p in parts if not p.is_file()]
    if missing:
        raise ValueError('Скачайте все части в одну папку. Не хватает: ' + ', '.join(missing[:5]))
    sizes = [p.stat().st_size for p in parts]
    if not (0 < sizes[-1] <= sizes[0] <= PART_LIMIT) or any(s != sizes[0] for s in sizes[:-1]):
        raise ValueError('Не совпадают размеры частей архива')
    space((target, sum(sizes)))
    # Reassemble beside the cache so free-space checks include all temporary data.
    target.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target, prefix='beamdesk-join-') as tmp:
        archive = Path(tmp)/'bundle.zip'
        h = hashlib.sha256()
        with archive.open('xb') as dst:
            for i, p in enumerate(parts, 1):
                log(f'Проверка части {i}/{count}')
                size = 0
                with p.open('rb') as src:
                    while chunk := src.read(BLOCK):
                        size += len(chunk)
                        if size > sizes[i-1]:
                            raise ValueError(f'Часть {i} изменилась во время чтения')
                        dst.write(chunk)
                        h.update(chunk)
                if size != sizes[i-1]:
                    raise ValueError(f'Часть {i} изменилась во время чтения')
        if h.hexdigest()[:16] != fingerprint:
            raise ValueError('Комплект повреждён или содержит части от другого архива')
        yield archive
