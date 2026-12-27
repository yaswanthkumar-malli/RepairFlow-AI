"""Bounded replay of direct scalar assertions. Never import project modules."""
import ast
import difflib
from engine import process, scalar

def assertions(tree, path):
    for fn in tree.body:
        if not isinstance(fn,ast.FunctionDef) or not fn.name.startswith('test_'):
            continue
        if fn.args.args or fn.decorator_list:
            continue
        for stmt in fn.body:
            if not isinstance(stmt,ast.Assert):
                continue
            expr=stmt.test
            if not isinstance(expr,ast.Compare) or len(expr.ops)!=1 or not isinstance(expr.ops[0],ast.Eq):
                continue
            call=expr.left
            if not isinstance(call,ast.Call) or not isinstance(call.func,ast.Name) or call.keywords or not 1<=len(call.args)<=6:
                continue
            try:
                row=[scalar(ast.literal_eval(x)) for x in [*call.args,expr.comparators[0]]]
            except (ValueError,TypeError,RecursionError):
                continue
            yield call.func.id,row,f'{path}:{stmt.lineno}'

def replay(entries):
    if not isinstance(entries,list) or not 1<=len(entries)<=8:
        raise ValueError('Select 1 to 8 functions.')
    results=[]
    changes=[]
    seen=set()
    for entry in entries:
        label=entry['label']
        rows=entry['rows']
        if not isinstance(label,str) or len(label)>400 or label in seen or not 2<=len(rows)<=24:
            raise ValueError('Use distinct functions with 2 to 24 assertions each.')
        seen.add(label)
        code=entry['code']
        lang=entry.get('language','python')
        if lang not in ('java','python','javascript'):raise ValueError('Unknown suite language.')
        report=process(dict(language=lang,code=code,tests=rows[:-1],hidden=rows[-1:]))
        before=report['before']
        status=report.get('decision','unresolved')
        if all(r['ok'] for r in before):
            status='unchanged' if all(r['ok'] for r in report['checks']) else 'holdout failed'
        if status=='passed':
            changes.append(dict(label=label,language=lang,code=report['patch'],diff=''.join(
                difflib.unified_diff(code.splitlines(True),report['patch'].splitlines(True),
                                     'original','candidate'))))
        results.append(dict(label=label,status=status,cases=len(rows),
                            failed=sum(not r['ok'] for r in before),
                            attempts=report['attempts']))
    passed=all(x['status'] in ('passed','unchanged') for x in results)
    return dict(results=results,passed=passed,changes=changes if passed else [])


def sample():
    from io import BytesIO
    from zipfile import ZipFile
    from projects import scan
    buf=BytesIO()
    with ZipFile(buf,'w') as z:
        z.writestr('tickets.py','def adult(age): return age > 18')
        z.writestr('orders.py','def bulk(count): return count > 10')
        z.writestr('test_prices.py','''from tickets import adult
from orders import bulk

def test_prices():
    assert adult(17) == False
    assert adult(18) == True
    assert adult(19) == True
    assert bulk(9) == False
    assert bulk(10) == True
    assert bulk(11) == True
''')
    return scan(buf.getvalue())
