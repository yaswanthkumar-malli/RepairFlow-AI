"""Read supported functions from source archives without extracting or running files."""
import ast
import hashlib
import io
import json
import re
import zipfile
from pathlib import PurePosixPath
from urllib.request import Request,urlopen
from engine import parse


def github(repo,ref):
    if not re.fullmatch(r'[a-zA-Z0-9_-]+/[a-zA-Z0-9_.-]+',repo) or not re.fullmatch(r'[a-zA-Z0-9_.-]+',ref):
        raise ValueError("Use owner/repo and a plain branch name or commit.")
    req=Request(f'https://api.github.com/repos/{repo}/zipball/{ref}',headers={'User-Agent':'Asterline'})
    with urlopen(req,timeout=25) as response:return response.read(4000001)


def scan(raw):
    if len(raw)>4000000:raise ValueError('Choose an archive under 4 MB.')
    items=[]
    calls={}
    snapshot=hashlib.sha256(raw).hexdigest()
    def finish():
        for item in items:
            item['snapshot']=snapshot
            item['callers']=calls.get(item['name'],[])[:12]
        return items
    total=0
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if len(archive.infolist())>500:raise ValueError('Maximum 500 entries.')
        seen=set()
        for f in archive.infolist():
            path=PurePosixPath(f.filename.replace(chr(92),'/'))
            if path.is_absolute() or '..' in path.parts or ':' in f.filename or path in seen or (f.external_attr>>16)&0o170000==0o120000:
                raise ValueError('Unsafe or duplicate archive path.')
            seen.add(path)
            if not f.filename.endswith('.py') or f.file_size>80000:continue
            total+=f.file_size
            if total>1000000:raise ValueError('Python sources exceed 1 MB.')
            try:
                src=archive.read(f).decode('utf-8-sig')
                tree=ast.parse(src)
            except (SyntaxError,UnicodeError,RecursionError):continue
            for node in tree.body:
                if isinstance(node,ast.FunctionDef):
                    for name in {x.func.id for x in ast.walk(node) if isinstance(x,ast.Call) and isinstance(x.func,ast.Name)}:
                        calls.setdefault(name,[]).append(f'{f.filename} / {node.name}')
            for fn in tree.body:
                if len(items)>=60:break
                if not isinstance(fn,ast.FunctionDef) or fn.decorator_list:continue
                source='\n'.join(src.splitlines()[fn.lineno-1:fn.end_lineno])
                try:parse(source)
                except (SyntaxError,ValueError,RecursionError):continue
                items.append(dict(name=fn.name,label=f'{f.filename} / {fn.name}',code=source,spec=ast.get_docstring(fn) or ''))

    if not items:raise ValueError('No supported top-level functions found. Check supported syntax.')
    return finish()
