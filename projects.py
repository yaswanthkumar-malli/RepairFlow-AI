"""Read supported functions from source archives without extracting or running files."""
import ast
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
    req=Request(f'https://api.github.com/repos/{repo}/zipball/{ref}',headers={'User-Agent':'RepairFlow'})
    with urlopen(req,timeout=25) as response:return response.read(5000001)


def scan(raw):
    if len(raw)>5000000:raise ValueError('Choose an archive under 5 MB.')
    items=[]
    total=0
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for f in archive.infolist()[:500]:
            if not f.filename.endswith('.py') or f.file_size>80000:continue
            total+=f.file_size
            if total>1000000:break
            try:
                src=archive.read(f).decode('utf-8-sig')
                tree=ast.parse(src)
            except (SyntaxError,UnicodeError,RecursionError):continue
            for fn in tree.body:
                if not isinstance(fn,ast.FunctionDef) or fn.decorator_list:continue
                source='\n'.join(src.splitlines()[fn.lineno-1:fn.end_lineno])
                try:parse(source)
                except (SyntaxError,ValueError,RecursionError):continue
                items.append(dict(label=f'{f.filename} / {fn.name}',code=source,spec=ast.get_docstring(fn) or ''))
                if len(items)>=60:return items
    if not items:raise ValueError('No supported top-level functions found. Check supported syntax.')
    return items
