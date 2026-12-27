"""Bounded comparison of alternatives against visible evidence only."""
import ast
import re
from itertools import islice
from engine import parse, variants, score, run
from languages import normalize


def alternatives(source, language, ranking):
    if language == 'python':
        for fn, reason in variants(parse(source), ranking):
            yield fn, ast.unparse(fn), reason
        return
    ops = ['<','<=','>','>='] + (['===','!=='] if language=='javascript' else ['==','!='])
    for match in re.finditer(r'===|!==|<=|>=|==|!=|<|>', source):
        for op in ops:
            if op == match[0]:
                continue
            candidate = source[:match.start()] + op + source[match.end():]
            yield parse(normalize(candidate, language)), candidate, f'{match[0]} → {op}'


def probes(fn, rows):
    constants = [n.value for n in ast.walk(fn) if isinstance(n,ast.Constant) and type(n.value) is int][:8]
    seen = {repr(row[:-1]) for row in rows}
    for row in rows[:8]:
        args = row[:-1]
        for i,x in enumerate(args):
            values = [not x] if type(x) is bool else [v+d for v in [x,*constants,0] for d in (-1,0,1)]
            for value in values:
                test = args.copy()
                test[i] = value
                if abs(value)<=10**12 and repr(test) not in seen:
                    seen.add(repr(test))
                    yield test


def compare(data, result):
    lang = data.get('language','python')
    rows = data['tests']
    primary = parse(normalize(result['patch'],lang))
    seen = {ast.dump(primary)}
    options = []
    examined = 0
    for fn, source, reason in islice(alternatives(data['code'],lang,result['ranking']),32):
        key = ast.dump(fn)
        if key in seen:
            continue
        seen.add(key)
        examined += 1
        checks = score(fn, rows)
        passed = sum(t['ok'] for t in checks)
        if passed != len(rows):
            continue
        witness = None
        for args in islice(probes(primary,rows),48):
            a,b = run(primary,args)[0],run(fn,args)[0]
            if type(a)!=type(b) or a!=b:
                witness = dict(inputs=args,selected=a,alternative=b)
                break
        options.append(dict(source=source,change=reason,witness=witness))
        if len(options)==3:
            break
    return dict(examined=examined,options=options)
