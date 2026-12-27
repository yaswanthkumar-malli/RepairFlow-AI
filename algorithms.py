"""Bounded algorithms interpreter. Source is only parsed, never compiled for execution."""
import ast
import copy
import json
import math
import operator
import re
import sqlite3
from itertools import islice

BINARY = {ast.Add:operator.add, ast.Sub:operator.sub, ast.Mult:operator.mul,
          ast.Div:operator.truediv, ast.FloorDiv:operator.floordiv, ast.Mod:operator.mod,
          ast.Pow:operator.pow}
COMPARE = {ast.Eq:operator.eq, ast.NotEq:operator.ne, ast.Lt:operator.lt,
           ast.Gt:operator.gt, ast.LtE:operator.le, ast.GtE:operator.ge,
           ast.In:lambda a,b:a in b, ast.NotIn:lambda a,b:a not in b}
FUNCTIONS = dict(floor=math.floor,len=len, sorted=sorted, sum=sum, min=min, max=max, abs=abs, round=round,
                 range=range, list=list, str=str, int=int, reversed=lambda a:list(reversed(a)))
METHODS = {str:('upper','lower','strip','replace','split','join','startswith','endswith','count','find'),
           list:('append','pop','sort','reverse','count','index'),dict:('get',)}
NODES = (ast.FunctionDef,ast.arguments,ast.arg,ast.Return,ast.If,ast.IfExp,ast.For,ast.While,
         ast.Break,ast.Continue,ast.Assign,ast.AugAssign,ast.Name,ast.Store,ast.Load,ast.Constant,
         ast.List,ast.Tuple,ast.Dict,ast.Subscript,ast.Slice,ast.Expr,ast.Call,ast.Attribute,
         ast.Compare,ast.BinOp,ast.UnaryOp,ast.USub,ast.UAdd,ast.Not,ast.BoolOp,ast.And,ast.Or,
         *BINARY,*COMPARE)

def scalar(v):
    if type(v) in (bool,int,float) and abs(v)<=10**12:return v
    if type(v) is str and len(v)<=256:return v
    raise ValueError('Use bounded numbers, booleans or strings up to 256 characters.')

def value(v):
    if type(v) in (list,tuple,dict):
        if len(v)>64:raise ValueError('Maximum 64 entries.')
        if isinstance(v,dict):
            for k,x in v.items():
                if type(k)!=str:raise ValueError('Dictionary keys must be strings.')
                scalar(k)
                scalar(x)
        else:
            for x in v:scalar(x)
        return v
    if isinstance(v,range) and len(v)<=64 and max(abs(v.start),abs(v.step),abs(v.stop))<=10**12:return v
    return scalar(v)

def parse(code):
    if len(code)>6000:raise ValueError('Function too long.')
    tree=ast.parse(code)
    if len(tree.body)!=1 or not isinstance(tree.body[0],ast.FunctionDef):
        raise ValueError('Provide one Python function.')
    fn=tree.body[0]
    a=fn.args
    if (not 1<=len(a.args)<=6 or a.defaults or a.kwonlyargs or a.posonlyargs or a.vararg or a.kwarg
        or fn.decorator_list or fn.returns or any(x.annotation for x in a.args)
        or len({x.arg for x in a.args})!=len(a.args)):
        raise ValueError('Use 1 to 6 plain arguments.')
    nodes=list(ast.walk(fn))
    if len(nodes)>300:raise ValueError('Function too complex.')
    for node in nodes:
        if type(node) not in NODES or isinstance(node,ast.FunctionDef) and node is not fn:
            raise ValueError('Unsupported syntax: '+type(node).__name__)
        if isinstance(node,ast.Constant):scalar(node.value)
        if isinstance(node,ast.Attribute) and node.attr not in sum(METHODS.values(),()):
            raise ValueError('Unsupported method.')
        if isinstance(node,ast.Call):
            if not isinstance(node.func,ast.Attribute) and not (isinstance(node.func,ast.Name) and node.func.id in FUNCTIONS):
                raise ValueError('Only approved built-ins and collection methods are available.')
        if isinstance(node,(ast.While,ast.For)) and node.orelse:raise ValueError('Loop else is unsupported.')
    return fn

def binary(op,a,b):
    if op==ast.Pow and (type(b)!=int or abs(b)>12):raise ValueError()
    if op==ast.Mult:
        for x,y in ((a,b),(b,a)):
            if isinstance(x,(str,list,tuple)) and (type(y)!=int or abs(y)>256):raise ValueError()
    if op==ast.Mod and type(a)==str:raise ValueError()
    return value(BINARY[op](a,b))

def run(fn,args,budget=None):
    env=dict(zip([a.arg for a in fn.args.args],copy.deepcopy(args),strict=True))
    hits=set()
    fuel=12000
    def tick(node):
        nonlocal fuel
        if budget is not None:
            budget[0]-=1
            if budget[0]<0:raise ValueError('Batch operation limit reached.')
        fuel-=1
        if fuel<0:raise TimeoutError()
        hits.add(node.lineno)
    def expr(n):
        tick(n)
        if isinstance(n,ast.Name):return env[n.id]
        if isinstance(n,ast.Constant):return scalar(n.value)
        if isinstance(n,(ast.List,ast.Tuple)):
            seq=[expr(x) for x in n.elts]
            if isinstance(n,ast.Tuple):return value(tuple(seq))
            return value(seq)
        if isinstance(n,ast.Dict):return value({expr(k):expr(v) for k,v in zip(n.keys,n.values)})
        if isinstance(n,ast.BinOp):return binary(type(n.op),expr(n.left),expr(n.right))
        if isinstance(n,ast.UnaryOp):
            return value({ast.Not:operator.not_,ast.USub:operator.neg,ast.UAdd:operator.pos}[type(n.op)](expr(n.operand)))
        if isinstance(n,ast.IfExp):return expr(n.body if expr(n.test) else n.orelse)
        if isinstance(n,ast.Compare):
            a=expr(n.left)
            for op,x in zip(n.ops,n.comparators):
                b=expr(x)
                if not COMPARE[type(op)](a,b):return False
                a=b
            return True
        if isinstance(n,ast.BoolOp):
            for child in n.values:
                x=expr(child)
                if bool(x)==isinstance(n.op,ast.Or):break
            return x
        if isinstance(n,ast.Slice):
            return slice(*(expr(x) if x else None for x in (n.lower,n.upper,n.step)))
        if isinstance(n,ast.Subscript):return value(expr(n.value)[expr(n.slice)])
        if isinstance(n,ast.Call):
            target=expr(n.func.value) if isinstance(n.func,ast.Attribute) else None
            args=[expr(x) for x in n.args]
            if target is None:
                name=n.func.id
                if name=='round' and len(args)>1 and abs(args[1])>12:raise ValueError()
                if name=='str' and len(args)>1:raise ValueError()
                if name=='int' and any(isinstance(x,str) and len(x)>15 for x in args):raise ValueError()
                return value(FUNCTIONS[name](*args))
            method=n.func.attr
            if method not in METHODS.get(type(target),()):raise ValueError()
            if method=='append':scalar(args[0])
            if method=='join' and len(target)*len(args[0])>512:raise ValueError()
            result=getattr(target,method)(*args)
            value(target)
            return value(result) if result is not None else None
        raise ValueError()
    def assign(n,x):
        if isinstance(n,ast.Name):env[n.id]=value(x)
        elif isinstance(n,ast.Tuple):
            for key,v in zip(n.elts,x,strict=True):assign(key,v)
        elif isinstance(n,ast.Subscript):
            obj=expr(n.value)
            obj[expr(n.slice)]=scalar(x)
            value(obj)
        else:raise ValueError()
    def block(stmts):
        for n in stmts:
            tick(n)
            if isinstance(n,ast.Return):return 'return',value(expr(n.value))
            elif isinstance(n,ast.Assign):
                x=expr(n.value)
                for t in n.targets:assign(t,x)
            elif isinstance(n,ast.AugAssign):assign(n.target,binary(type(n.op),expr(n.target),expr(n.value)))
            elif isinstance(n,ast.Expr):expr(n.value)
            elif isinstance(n,ast.If):
                signal=block(n.body if expr(n.test) else n.orelse)
                if signal:return signal
            elif isinstance(n,ast.Break):return 'break',None
            elif isinstance(n,ast.Continue):return 'continue',None
            elif isinstance(n,(ast.For,ast.While)):
                iterator=iter(expr(n.iter)) if isinstance(n,ast.For) else None
                while True:
                    tick(n)
                    if iterator is None:
                        if not expr(n.test):break
                    else:
                        try:x=next(iterator)
                        except StopIteration:break
                        assign(n.target,x)
                    signal=block(n.body)
                    if signal and signal[0]=='return':return signal
                    if signal and signal[0]=='break':break
            else:raise ValueError()
    try:
        signal=block(fn.body)
        if not signal or signal[0]!='return' or type(signal[1]) in (range,tuple):raise ValueError()
        return signal[1],hits,None
    except (ArithmeticError,LookupError,ValueError,TypeError,TimeoutError,AttributeError,RecursionError) as exc:
        return None,hits,type(exc).__name__

def variants(fn,ranking):
    groups=[tuple(COMPARE)[:6],tuple(BINARY)[:-1],(ast.In,ast.NotIn),
            ('upper','lower'),('min','max','sum','len'),('sort','reverse')]
    for line,_ in ranking:
        for i,node in enumerate(ast.walk(fn)):
            if getattr(node,'lineno',0)!=line:continue
            if isinstance(node,ast.Compare):field='ops';key=type(node.ops[0])
            elif isinstance(node,(ast.BinOp,ast.AugAssign)):field='op';key=type(node.op)
            elif isinstance(node,ast.Attribute):field='attr';key=node.attr
            elif isinstance(node,ast.Call) and isinstance(node.func,ast.Name):field='func';key=node.func.id
            elif isinstance(node,ast.Constant) and type(node.value)==int:field='value';key=node.value
            else:continue
            options=[key-1,key+1] if field=='value' else next((g for g in groups if key in g),[])
            for choice in options:
                if choice==key:continue
                alt=copy.deepcopy(fn)
                n=list(ast.walk(alt))[i]
                if field=='ops':n.ops[0]=choice()
                elif field=='op':n.op=choice()
                elif field=='func':n.func.id=choice
                else:setattr(n,field,choice)
                yield alt

QUERY=re.compile(r'\s*SELECT\s+(COUNT\(\*\)|SUM\(amount\)|AVG\(amount\)|MAX\(amount\)|MIN\(amount\))\s+FROM\s+orders\s+WHERE\s+(amount|id)\s*(>=|<=|!=|=|>|<)\s*\?\s*;?\s*',re.I)
def query(code):
    m=QUERY.fullmatch(code)
    if not m:raise ValueError('Use one aggregate query on orders with a single id or amount comparison against ?.')
    return m.groups()

def sql_variants(parts):
    for op in ('>=','<=','>','<','=','!='):
        if op!=parts[2]:yield (*parts[:2],op)
    for agg in ('COUNT(*)','SUM(amount)','AVG(amount)','MIN(amount)','MAX(amount)'):
        if agg!=parts[0]:yield (agg,*parts[1:])

def statement(parts):
    return 'SELECT %s FROM orders WHERE %s %s ?' % parts

def process(data,translated=None):
    from engine import rank
    sql=data.get('language')=='sql'
    original=translated[0] if translated else query(data['code']) if sql else parse(data['code'])
    rows=data['tests']
    hidden=data.get('hidden') or []
    if not rows or len(rows)+len(hidden)>24:raise ValueError('Use 1 to 24 total cases.')
    count=1 if sql else len(original.args.args)
    seen=set()
    for row in rows+hidden:
        if not isinstance(row,list) or len(row)!=count+1:raise ValueError(f'Enter {count} input(s) and one expected value per case.')
        for x in row:value(x)
        if sql and type(row[0]) not in (int,float):raise ValueError('Use a numeric query parameter.')
        key=json.dumps(row[:-1],sort_keys=True)
        if key in seen:raise ValueError('Use distinct inputs for each case.')
        seen.add(key)
    if sql:
        db=sqlite3.connect(':memory:')
        db.execute('CREATE TABLE orders(id INTEGER PRIMARY KEY,amount INTEGER)')
        db.executemany('INSERT INTO orders VALUES (?,?)',enumerate([10,20,20,40,70],1))
        db.execute('PRAGMA query_only=ON')
    budget=[400000]
    def score(fn,cases):
        out=[]
        for row in cases:
            if sql:
                actual=db.execute(statement(fn),row[:-1]).fetchone()[0]
                lines,error=[1],None
            else:
                actual,lines,error=run(fn,row[:-1],budget)
                if budget[0]<0:raise ValueError('Operation limit reached. Use fewer or smaller inputs.')
            ok=not error and (math.isclose(actual,row[-1],abs_tol=1e-9,rel_tol=1e-12)
                if type(actual) in (int,float) and type(row[-1]) in (int,float)
                else json.dumps(actual,sort_keys=True)==json.dumps(row[-1],sort_keys=True))
            out.append(dict(args=row[:-1],expected=row[-1],actual=error or actual,ok=ok,lines=sorted(lines)))
        return out
    try:
        before=score(original,rows)
        ranking=rank(before)
        result=dict(extended=True,before=before,ranking=ranking,attempts=0,after=[],checks=[],patch=None,regression=[],reason='')
        if data.get('preview'):return result
        if not ranking:
            result.update(checks=score(original,hidden),reason='All visible tests passed.')
            return result
        stream=sql_variants(original) if sql else variants(original,ranking)
        if translated:stream=translated[1]
        elif data.get('browserAI'):
            candidate=query(data['proposal']) if sql else parse(data['proposal'])
            if not sql and (candidate.name!=original.name or ast.dump(candidate.args)!=ast.dump(original.args)):
                raise ValueError('The candidate changed the signature.')
            stream=[candidate]
        for fn in islice(stream,24):
            if translated:fn,source=fn
            result['attempts']+=1
            after=score(fn,rows)
            baseline=sum(x['ok'] for x in before)
            preserved=sum(x['ok'] and y['ok'] for x,y in zip(before,after))
            result['regression'].append(dict(baseline=baseline,preserved=preserved,broken=baseline-preserved,
                                             fixed=sum(x['ok'] for x in after)-preserved))
            if not all(x['ok'] for x in after):continue
            checks=score(fn,hidden)
            result.update(after=after,checks=checks,patch=source if translated else statement(fn) if sql else ast.unparse(fn),
                          decision='unverified' if not hidden else 'passed' if all(x['ok'] for x in checks) else 'rejected',
                          reason='Candidate matched all visible cases. Check the independent results.')
            result['independentPassed']=result['decision']=='passed'
            break
        else:result['reason']='No candidate matched all visible tests within the search limit.'
        return result
    finally:
        if sql:db.close()
