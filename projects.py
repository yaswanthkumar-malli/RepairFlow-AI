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


from urllib.error import HTTPError, URLError


def repository(repo,ref=''):
    match=re.fullmatch(r'(?:(?:https://)?(?:www\.)?github\.com/)?([\w-]+)/([\w.-]+?)(?:\.git)?(?:/tree/([\w.-]+))?/?(?:[?#].*)?',repo.strip(),re.ASCII)
    if not match:
        raise ValueError('Paste a public https://github.com/owner/repository link or owner/repository. For private code, use ZIP.')
    owner,name,branch=match.groups()
    ref=branch or ref.strip()
    if name in ('.','..') or ref in ('.','..') or not re.fullmatch(r'[a-zA-Z0-9_.-]*',ref):
        raise ValueError('Use a simple branch or commit, or leave it blank for the default branch.')
    return f'{owner}/{name}',ref


def github(repo,ref=''):
    slug,branch=repository(repo,ref)
    url=f'https://codeload.github.com/{slug}/zip/'+(branch or 'HEAD')
    try:
        with urlopen(Request(url,headers={'User-Agent':'Asterline'}),timeout=18) as response:
            return response.read(4000001)
    except HTTPError as exc:
        if exc.code in (403,429):raise ValueError('GitHub limited this request. Upload a ZIP instead.') from None
        raise ValueError('Repository or branch unavailable. Check the URL or upload a ZIP for private repositories.') from None
    except URLError:
        raise ValueError('GitHub unavailable. Retry or upload a ZIP.') from None


def impact(name,calls):
    frontier=[name]
    seen=set()
    edges=[]
    for depth in range(1,5):
        following=[]
        for target in frontier:
            for caller in calls.get(target,[]):
                if caller in seen:continue
                seen.add(caller)
                edges.append(dict(caller=caller,target=target,depth=depth))
                following.append(caller.rsplit(' / ',1)[-1])
                if len(edges)>=32:return edges
        frontier=following
    return edges


def scan(raw):
    if len(raw)>4000000:raise ValueError('Choose an archive under 4 MB.')
    items=[]
    inspect_only=[]
    calls={}
    snapshot=hashlib.sha256(raw).hexdigest()
    def finish():
        for item in items:
            item['impact']=impact(item['name'],calls)
            item['snapshot']=snapshot
            item['callers']=calls.get(item['name'],[])[:12]
        return items
    total=0
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if len(archive.infolist())>500:raise ValueError('Maximum 500 entries.')
        seen=set()
        for f in archive.infolist():
            path=PurePosixPath(f.filename.replace(chr(92),'/'))
            if len(f.filename)>240 or path.is_absolute() or '..' in path.parts or ':' in f.filename or path in seen:
                raise ValueError('Unsafe or duplicate archive path.')
            seen.add(path)
            if (f.external_attr>>16)&0o170000==0o120000:continue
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
                if len(items)>=60 and len(inspect_only)>=60:break
                if not isinstance(fn,ast.FunctionDef):continue
                source='\n'.join(src.splitlines()[fn.lineno-1:fn.end_lineno])
                try:
                    limit=''
                    if len(source)>6000:raise ValueError('Function exceeds the editor limit.')
                    if fn.decorator_list:raise ValueError('Decorators require external behavior.')
                    parse(source)
                    target=items
                except (SyntaxError,ValueError,RecursionError) as exc:
                    limit=str(exc)[:160] if isinstance(exc,ValueError) else "Unsupported syntax or nesting."
                    target=inspect_only
                if len(target)<60:
                    target.append(dict(limit=limit,name=fn.name,label=f'{f.filename} / {fn.name}',code=source[:6000],
                        spec=(ast.get_docstring(fn) or '')[:500],inspectOnly=target is inspect_only))

    items.extend(inspect_only[:60-len(items)])
    if not items:raise ValueError('No supported Python functions. ZIP scanning accepts small standalone .py functions without imports inside them, loops or calls. Open single Java or JS snippets with Import function.')
    return finish()
