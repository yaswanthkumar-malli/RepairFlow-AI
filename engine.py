"""Small, bounded interpreter for integer decision functions. Never execute uploads."""
import ast
import copy
import json
import math
import operator as op
import os
import urllib.request

OPS = {ast.Add:op.add, ast.Sub:op.sub, ast.Mult:op.mul, ast.FloorDiv:op.floordiv,
       ast.Mod:op.mod, ast.Lt:op.lt, ast.LtE:op.le, ast.Gt:op.gt, ast.GtE:op.ge,
       ast.Eq:op.eq, ast.NotEq:op.ne, ast.USub:op.neg, ast.UAdd:op.pos, ast.Not:op.not_}


def scalar(x):
    if type(x) not in (int, bool) or abs(x) > 10**12:
        raise ValueError("Use only integers up to 10^12 or booleans.")
    return x


def parse(source):
    if len(source)>6000:
        raise ValueError("Select one short function (up to 6000 characters).")
    tree=ast.parse(source)
    if len(tree.body)!=1 or not isinstance(tree.body[0],ast.FunctionDef):
        raise ValueError("Paste one Python function without imports or other statements.")
    fn=tree.body[0]
    a=fn.args
    if (fn.decorator_list or a.vararg or a.kwarg or a.kwonlyargs or a.defaults or
        a.posonlyargs or not 1<=len(a.args)<=6 or fn.returns or any(x.annotation for x in a.args)):
        raise ValueError("Use 1–6 plain arguments without annotations or decorators.")
    if ast.get_docstring(fn) is not None:
        fn.body.pop(0)
    nodes=list(ast.walk(fn))
    if len(nodes)>300 or not fn.body:
        raise ValueError("Use a smaller, nonempty function.")
    allowed=(ast.FunctionDef,ast.arguments,ast.arg,ast.If,ast.Return,ast.Name,ast.Load,
             ast.Store,ast.Constant,ast.Assign,ast.Compare,ast.BinOp,ast.UnaryOp,
             ast.IfExp,ast.BoolOp,ast.And,ast.Or,*OPS)
    for n in nodes:
        if type(n) not in allowed or isinstance(n,ast.FunctionDef) and n!=fn:
            raise ValueError("Unsupported syntax: "+type(n).__name__)
        if isinstance(n,ast.Constant):
            scalar(n.value)
    return fn


def run(fn,args):
    env=dict(zip([a.arg for a in fn.args.args],args,strict=True))
    hits=set()
    def expr(n):
        hits.add(n.lineno)
        if isinstance(n,ast.Name): return env[n.id]
        if isinstance(n,ast.Constant): return n.value
        if isinstance(n,ast.BinOp): return scalar(OPS[type(n.op)](expr(n.left),expr(n.right)))
        if isinstance(n,ast.UnaryOp): return OPS[type(n.op)](expr(n.operand))
        if isinstance(n,ast.IfExp): return expr(n.body if expr(n.test) else n.orelse)
        if isinstance(n,ast.Compare):
            x=expr(n.left)
            for sign,right in zip(n.ops,n.comparators):
                y=expr(right)
                if not OPS[type(sign)](x,y): return False
                x=y
            return True
        if isinstance(n,ast.BoolOp):
            for item in n.values:
                x=expr(item)
                if bool(x)==isinstance(n.op,ast.Or): break
            return x
        raise ValueError("Unsupported expression")
    def block(stmts):
        for stmt in stmts:
            hits.add(stmt.lineno)
            if isinstance(stmt,ast.Assign):
                val=expr(stmt.value)
                for target in stmt.targets: env[target.id]=val
            elif isinstance(stmt,ast.Return): return expr(stmt.value)
            else:
                result=block(stmt.body if expr(stmt.test) else stmt.orelse)
                if result is not None:return result
    try:
        return scalar(block(fn.body)),hits
    except (ArithmeticError,KeyError,ValueError,AttributeError) as e:
        return type(e).__name__,hits


def cases(data,fn):
    if not isinstance(data,list) or not 1<=len(data)<=100:
        raise ValueError("Provide 1–100 cases as [[input, expected], ...].")
    for row in data:
        if not isinstance(row,list) or len(row)!=len(fn.args.args)+1:
            raise ValueError("Each row needs one value per argument, then the expected result.")
        for x in row:scalar(x)
    return data


def score(fn,rows):
    out=[]
    for row in rows:
        got,hits=run(fn,row[:-1])
        out.append(dict(args=row[:-1],expected=row[-1],actual=got,
                        ok=type(got)==type(row[-1]) and got==row[-1],lines=sorted(hits)))
    return out


def rank(rows):
    failed=sum(not r['ok'] for r in rows)
    if not failed:return []
    scores=[]
    for line in sorted({i for r in rows for i in r['lines']}):
        ran=[r for r in rows if line in r['lines']]
        value=sum(not r['ok'] for r in ran)/math.sqrt(failed*len(ran))
        if value:scores.append([line,round(value,3)])
    return sorted(scores,key=lambda x:-x[1])


def variants(fn,ranking):
    choices=[(ast.Lt,ast.LtE,ast.Gt,ast.GtE,ast.Eq,ast.NotEq),(ast.Add,ast.Sub,ast.Mult,ast.FloorDiv,ast.Mod)]
    nodes=list(ast.walk(fn))
    for line,_ in ranking:
        for i,n in enumerate(nodes):
            if getattr(n,'lineno',0)!=line:continue
            for j,sign in enumerate(n.ops if isinstance(n,ast.Compare) else [n.op] if isinstance(n,ast.BinOp) else []):
                for cls in next(g for g in choices if type(sign) in g):
                    if cls==type(sign):continue
                    alt=copy.deepcopy(fn)
                    target=list(ast.walk(alt))[i]
                    if isinstance(target,ast.Compare):target.ops[j]=cls()
                    else:target.op=cls()
                    yield alt,f"Line {line}: replace {type(sign).__name__} with {cls.__name__}."


def ask(prompt,model):
    if os.getenv('REPAIRFLOW_AI_URL'):
        url=os.environ['REPAIRFLOW_AI_URL']
        if not url.startswith('https://'):raise ValueError('Hosted model URL requires HTTPS')
        body=dict(model=model,messages=[{'role':'user','content':prompt}],temperature=0,
                  max_tokens=1200,response_format={'type':'json_object'})
        req=urllib.request.Request(url,json.dumps(body).encode(),{'Content-Type':'application/json',
            'Authorization':'Bearer '+os.environ['REPAIRFLOW_KEY']})
        with urllib.request.urlopen(req,timeout=30) as r:
            return json.loads(json.load(r)['choices'][0]['message']['content'])
    payload=dict(model=model,prompt=prompt,format='json',stream=False,
                 options=dict(temperature=0,num_predict=1200))
    req=urllib.request.Request("http://127.0.0.1:11434/api/generate",json.dumps(payload).encode(),
                               {'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req,timeout=120) as r:
            return json.loads(json.load(r)['response'])
    except (OSError,ValueError,KeyError) as e:
        raise ValueError("Local AI unavailable or invalid response. Check Ollama and the model name. "+str(e)) from e


def process(d):
    if d.get('language','python') in ('python','sql') and d.get('action')!='generate':
        import algorithms
        if d.get('language')=='sql':
            return algorithms.process(d)
        try:parse(d['code'])
        except ValueError:return algorithms.process(d)
        if any(type(v) not in (bool,int) for row in d['tests']+(d.get('hidden') or []) for v in row):
            return algorithms.process(d)
    if d.get('language') in ('java','javascript'):
        from languages import normalize
        try:normalize(d['code'],d['language'])
        except ValueError:
            from method_bridge import process as bridge
            return bridge(d)
    from languages import process as multilingual
    result=multilingual(d, process_python)
    if result.get('patch'):
        from languages import normalize
        fn=parse(normalize(result['patch'],d.get('language','python')))
        from review import compare
        result['comparison']=compare(d,result)
        from ranking import rank as prioritize
        result['preferences']=prioritize(d,result['patch'],result['comparison']['options'])
        visible=d['tests']
        independent=d.get('hidden') or []
        # Measure sensitivity only after selection. Never rank using held-out data.
        from itertools import islice
        lines=sorted({i for row in score(fn,visible+independent) for i in row['lines']})
        tested=detected=extra=0
        for mutant,_ in islice(variants(fn,[(i,0) for i in lines]),24):
            tested+=1
            if any(not x['ok'] for x in score(mutant,visible)):
                detected+=1
            elif any(not x['ok'] for x in score(mutant,independent)):
                extra+=1
        result['decision']='unverified' if not independent else 'passed' if all(x['ok'] for x in result['checks']) else 'rejected'
        if result['decision']=='passed':
            result['mutation']=dict(total=tested,visible=detected,additional=extra,survived=tested-detected-extra)
    return result

def process_python(d):
    fn=parse(d['code'])
    spec=d.get('spec','')[:2000]
    model=d.get('model','qwen2.5-coder:1.5b')
    if d.get('action')=='generate':
        reply=ask('Generate 6 distinct boundary and normal tests for this function based ONLY on the requirement. Return JSON {"cases":[[arg1,...,expected],...]}. Integers or booleans only. Signature: '+ast.unparse(fn).split(':')[0]+' Requirement: '+spec,model)
        return dict(cases=cases(reply['cases'],fn))
    rows=cases(d['tests'],fn)
    hidden=cases(d['hidden'],fn) if d.get('hidden') else []
    keys=[json.dumps(r[:-1]) for r in rows+hidden]
    if len(set(keys))!=len(keys):raise ValueError("Use distinct inputs across visible and independent tests.")
    before=score(fn,rows)
    ranking=rank(before)
    result=dict(before=before,ranking=ranking,attempts=0,patch=None,after=[],checks=[],reason='')
    if d.get('preview'):
        return result
    if not ranking:
        result.update(reason='All visible checks passed. No changes proposed.',checks=score(fn,hidden))
        return result
    if d.get('browserAI'):
        proposed=parse(d['proposal'])
        if proposed.name!=fn.name or ast.dump(proposed.args)!=ast.dump(fn.args):
            raise ValueError("The model changed the signature. Please retry.")
        stream=[(proposed,'Browser AI suggestion checked against your expected outputs.')]
    elif d.get('ai'):
        def generate():
            feedback=before
            previous=d['code']
            for _ in range(3):
                reply=ask('Repair this Python function. Keep its signature. Use only if, return, assignments, integer arithmetic and comparisons. No calls. Return JSON with code and reason strings. '+json.dumps(dict(requirement=spec,source=previous,tests=feedback)),model)
                try:
                    candidate=parse(reply['code'])
                    if candidate.name!=fn.name or ast.dump(candidate.args)!=ast.dump(fn.args):continue
                    previous=ast.unparse(candidate)
                    feedback=score(candidate,rows)
                    yield candidate,str(reply.get('reason','Local model suggestion'))
                except (SyntaxError,ValueError,KeyError,TypeError):continue
        stream=generate()
    else:stream=variants(fn,ranking)
    audit=result['regression']=[]
    for candidate,reason in stream:
        result['attempts']+=1
        after=score(candidate,rows)
        preserved=sum(a['ok'] and b['ok'] for a,b in zip(before,after))
        baseline=sum(a['ok'] for a in before)
        audit.append(dict(baseline=baseline,preserved=preserved,broken=baseline-preserved,
                          fixed=sum(not a['ok'] and b['ok'] for a,b in zip(before,after))))
        if all(r['ok'] for r in after):
            checks=score(candidate,hidden)
            result.update(after=after,checks=checks,reason=reason,patch=ast.unparse(candidate)+'\n')
            if not d.get('ai') and not d.get('browserAI'):
                import difflib
                changes=[s for s in difflib.ndiff(ast.unparse(fn).splitlines(),result['patch'].splitlines()) if s.startswith(('- ','+ '))]
                result['reason']='Replace '+changes[0][2:].strip()+' with '+changes[1][2:].strip()+'.' if len(changes)==2 else reason
            return result
        if result['attempts']>=60:break
    result['reason']='No supported fix passed the visible tests. Review the ranked lines.'
    return result
