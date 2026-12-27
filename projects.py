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


def resolved_paths(label,reverse):
    queue=[(label,[label])]
    seen={label}
    result=[]
    for target,path in queue:
        if len(path)>4:continue
        for caller in reverse.get(target,[]):
            if caller in seen:continue
            seen.add(caller)
            chain=[caller,*path]
            result.append(dict(caller=caller,target=target.split(' / ')[-1],depth=len(path),path=chain))
            if len(result)==32:return result
            queue.append((caller,chain))
    return result


def scan(raw):
    if len(raw)>4000000:raise ValueError('Choose an archive under 4 MB.')
    items=[]
    inspect_only=[]
    calls={}
    definitions={}
    pending=[]
    discovered={}
    method_counts={}
    snapshot=hashlib.sha256(raw).hexdigest()
    def finish():
        for caller,module,target in pending:
            matches=definitions.get(target,[])
            bare=module.startswith('@')
            module=module.removeprefix('@')
            local=[label for mod,label in matches if mod==module or mod.endswith('.'+module)]
            labels=local or ([matches[0][1]] if bare and len(matches)==1 else [])
            if len(labels)==1:
                calls.setdefault(labels[0],set()).add(caller)
        reverse={key:sorted(values) for key,values in calls.items()}
        for item in items:
            item['impact']=resolved_paths(item['label'],reverse)
            item['snapshot']=snapshot
            if item.get('language'):
                item.update(impact=[],callers=[])
                key=(item['language'],item['name'])
                group=discovered.get(key,{})
                if method_counts.get(key)==1 and None not in group.values():
                    item['assertions']=list(group.values())[:24]
                continue
            tests=discovered.get(item['name'],{})
            if not item['inspectOnly'] and len(definitions[item['name']])==1 and None not in tests.values():
                item['assertions']=list(tests.values())[:24]
            item['callers']=reverse.get(item['label'],[])[:12]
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
            if not f.filename.endswith(('.py','.java','.js')) or f.file_size>80000:continue
            total+=f.file_size
            if total>1000000:raise ValueError('Source files exceed 1 MB.')
            try:
                src=archive.read(f).decode('utf-8-sig')
                if path.suffix!='.py':
                    for lang,name,row,location in method_cases(src,path):
                        group=discovered.setdefault((lang,name),{})
                        key=json.dumps(row[:-1],sort_keys=True)
                        if key in group and (group[key] is None or repr(group[key]['row'])!=repr(row)):
                            group[key]=None
                        elif len(group)<24:group[key]=dict(row=row,location=location)
                    for item in scalar_methods(src,path):
                        key=(item['language'],item['name'])
                        method_counts[key]=method_counts.get(key,0)+1
                        if len(items)<60:items.append(item)
                    continue
                tree=ast.parse(src)
            except (SyntaxError,UnicodeError,RecursionError):continue
            from suite import assertions
            if path.name.startswith('test_') or path.name.endswith('_test.py'):
                for name,row,location in assertions(tree,path):
                    group=discovered.setdefault(name,{})
                    key=repr(row[:-1])
                    if key in group and (group[key] is None or repr(group[key]['row'])!=repr(row)):
                        group[key]=None
                    elif len(group)<24:
                        group[key]=dict(row=row,location=location)
            module='.'.join(path.with_suffix('').parts)
            aliases={}
            for node in tree.body:
                if isinstance(node,(ast.ImportFrom,ast.Import)):
                    for alias in node.names:
                        if isinstance(node,ast.ImportFrom):
                            aliases[alias.asname or alias.name]=(node.module or '',alias.name)
                        else:
                            aliases[alias.asname or alias.name]=(alias.name,None)
            for node in tree.body:
                if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):continue
                label=f'{f.filename} / {node.name}'
                definitions.setdefault(node.name,[]).append((module,label))
                for call in ast.walk(node):
                    if not isinstance(call,ast.Call):continue
                    func=call.func
                    if isinstance(func,ast.Name):
                        mod,name=aliases.get(func.id,(module,func.id))
                        if name:
                            pending.append((label,mod if func.id in aliases else '',name))
                            if func.id not in aliases:pending[-1]=(label,'@'+module,name)
                    elif isinstance(func,ast.Attribute) and isinstance(func.value,ast.Name):
                        mod,name=aliases.get(func.value.id,('',None))
                        if mod and not name:pending.append((label,mod,func.attr))
            for fn in tree.body:
                if len(items)>=60 and len(inspect_only)>=60:break
                if not isinstance(fn,ast.FunctionDef):continue
                source='\n'.join(src.splitlines()[fn.lineno-1:fn.end_lineno])
                try:
                    limit=''
                    if len(source)>6000:raise ValueError('Function exceeds the editor limit.')
                    if fn.decorator_list:raise ValueError('Decorators require external behavior.')
                    try:parse(source)
                    except ValueError:
                        from algorithms import parse as parse_algorithm
                        parse_algorithm(source)
                    target=items
                except (SyntaxError,ValueError,RecursionError) as exc:
                    limit=str(exc)[:160] if isinstance(exc,ValueError) else "Unsupported syntax or nesting."
                    target=inspect_only
                if len(target)<60:
                    target.append(dict(limit=limit,name=fn.name,label=f'{f.filename} / {fn.name}',code=source[:6000],
                        spec=(ast.get_docstring(fn) or '')[:500],inspectOnly=target is inspect_only))

    items.extend(inspect_only[:60-len(items)])
    if not items:raise ValueError('No matching functions. Try a smaller project with top-level Python functions, named JS functions or scalar Java methods.')
    return finish()


def scalar_methods(src,path):
    # Conservative lexical discovery only. Revalidate each snippet in the bounded grammar.
    from method_bridge import TYPE,translate
    lang='java' if path.suffix=='.java' else 'javascript'
    header=(rf'(?:public\s+)?(?:static\s+)?{TYPE}\s+' if lang=='java' else r'(?:export\s+)?function\s+')
    pattern=re.compile(r'(?m)^[ \t]*'+header+r'([A-Za-z_]\w*)\s*\([^(){}]{1,240}\)\s*\{')
    masked=re.sub(r'''//[^\n]*|/\*[\s\S]*?(?:\*/|\Z)|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`''',
                  lambda m:' '*len(m[0]),src)
    for match in pattern.finditer(masked):
        depth=1
        for i in range(match.end(),min(len(src),match.start()+6000)):
            depth+=(masked[i]=='{')-(masked[i]=='}')
            if depth:continue
            code=src[match.start():i+1].strip()
            if lang=='javascript':code=re.sub(r'^export\s+','',code)
            try:translate(code,lang)
            except (SyntaxError,ValueError,RecursionError):break
            yield dict(language=lang,code=code,name=match[1],spec='',limit='',inspectOnly=False,
                       label=f'{path} / {match[1]}')
            break


def method_cases(src,path):
    """Conservative single-line test extraction. Never execute a test framework."""
    from algorithms import value
    java=path.suffix=='.java'
    if java and not path.name.endswith(('Test.java','Tests.java')):return
    if not java and not path.name.endswith(('.test.js','.spec.js')):return
    if '/*' in src or chr(96) in src:return
    pattern=(r'(?:Assertions\.)?assertEquals\(\s*([^,()]+),\s*(?:\w+\.)?(\w+)\(([^()]*)\)\s*\);'
             if java else r'assert\.(?:strictEqual|deepStrictEqual)\(\s*(\w+)\(([^()]*)\)\s*,\s*([^()]+)\);?')
    for i,line in enumerate(src.splitlines(),1):
        if len(line)>500:continue
        match=re.fullmatch(pattern,line.strip())
        if not match:continue
        if java:expected,name,args=match.groups()
        else:name,args,expected=match.groups()
        try:
            row=json.loads('['+args+','+expected+']')
            if not 2<=len(row)<=7:continue
            for x in row:value(x)
        except (ValueError,RecursionError,TypeError):continue
        yield ('java' if java else 'javascript'),name,row,f'{path}:{i}'
