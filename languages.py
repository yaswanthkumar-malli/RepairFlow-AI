"""Strict decision-function subset. Source is parsed, never executed."""
import re

def normalize(source, language):
    if language == 'python':
        return source
    if language not in ('java','javascript') or len(source)>6000:
        raise ValueError('Unsupported language or source size')
    signature = (r'\s*function\s+(\w+)\s*\(([^)]*)\)\s*\{(.*)\}\s*' if language=='javascript' else
                 r'\s*(?:public\s+)?(?:static\s+)?(?:int|boolean)\s+(\w+)\s*\(([^)]*)\)\s*\{(.*)\}\s*')
    match=re.fullmatch(signature,source,re.S)
    if not match: raise ValueError('Use one named JavaScript function or Java int/boolean method without a class wrapper.')
    name,params,body=match.groups()
    args=[]
    for param in params.split(','):
        pattern=r'(?:int|boolean)\s+([A-Za-z_]\w*)' if language=='java' else r'([A-Za-z_]\w*)'
        found=re.fullmatch(pattern,param.strip())
        if not found: raise ValueError('Use plain scalar parameters')
        args.append(found[1])
    if len(set(args))!=len(args):raise ValueError('Duplicate argument')
    atom=r'(?:-?(?:0|[1-9][0-9]*)|true|false|[A-Za-z_]\w*)'
    op=r'(?:===|!==|<=|>=|==|!=|<|>)' if language=='javascript' else r'(?:<=|>=|==|!=|<|>)'
    token=re.compile(rf'if\s*\(\s*({atom})\s*({op})\s*({atom})\s*\)\s*\{{|else\s*\{{|return[ \t]+({atom})\s*;|\}}')
    def value(x):
        if x in ('true','false'):return x.title()
        if x in args or re.fullmatch('-?[0-9]+',x):return x
        raise ValueError('Use a parameter or scalar literal.')
    lines=['def '+name+'('+','.join(args)+'):']
    pos=0
    depth=1
    while pos<len(body):
        if body[pos].isspace():
            pos+=1
            continue
        m=token.match(body,pos)
        if not m:raise ValueError('Use braced comparisons and scalar returns ending in semicolons.')
        pos=m.end()
        if m[0]=='}':
            depth-=1
            if depth<1:raise ValueError('Unbalanced braces')
            continue
        if m[4]:text='return '+value(m[4])
        elif m[1]:text='if '+value(m[1])+' '+m[2][:2]+' '+value(m[3])+':'
        else:text='else:'
        lines.append('    '*depth+text)
        if text.endswith(':'):depth+=1
        if depth>24:raise ValueError('Too much nesting')
    if depth!=1:raise ValueError('Unbalanced braces')
    return '\n'.join(lines)+'\n'

def process(data, engine):
    language=data.get('language','python')
    if language=='python': return engine(data)
    normalized=normalize(data['code'],language)
    if data.get('action')=='generate':
        return engine(dict(data,code=normalized,language='python'))
    if data.get('ai') or data.get('browserAI'):
        import ast
        from engine import ask, parse
        proposal=data.get('proposal')
        if data.get('ai'):
            if data.get('aiConsent') is not True:
                raise ValueError('Explicit consent is required before sending code to an AI service.')
            import json
            reply=ask('Repair this '+language+' scalar decision function. Preserve the exact signature. Use only braced if/else, comparisons and scalar returns. Return JSON with a code string. '+json.dumps({'source':data['code'],'requirement':data.get('spec',''),'visible_tests':data['tests']}),data.get('model','qwen2.5-coder:1.5b'))
            proposal=reply.get('code')
        if not isinstance(proposal,str): raise ValueError('AI returned no usable code')
        if proposal.split('{',1)[0].split()!=data['code'].split('{',1)[0].split():
            raise ValueError('AI changed the function signature')
        candidate=normalize(proposal,language)
        original_fn=parse(normalized); candidate_fn=parse(candidate)
        if original_fn.name!=candidate_fn.name or ast.dump(original_fn.args)!=ast.dump(candidate_fn.args):
            raise ValueError('AI changed the function signature')
        result=engine(dict(data,code=normalized,proposal=candidate,ai=False,browserAI=True,language='python'))
        if result.get('patch'): result['patch']=proposal
        result['language']=language
        result['independentPassed']=bool(result.get('checks')) and all(row['ok'] for row in result['checks'])
        return result
    result=engine(dict(data,code=normalized,preview=True))
    if data.get('preview'):return result
    if not result['ranking']:return engine(dict(data,code=normalized))
    audit=result['regression']=[]
    original=data['code']
    choices=['<','<=','>','>=']+(['===','!=='] if language=='javascript' else ['==','!='])
    for token in re.finditer(r'===|!==|<=|>=|==|!=|<|>',original):
        for replacement in choices:
            if replacement==token[0]:continue
            proposal=original[:token.start()]+replacement+original[token.end():]
            candidate=normalize(proposal,language)
            result['attempts']+=1
            trial=engine(dict(data,code=normalized,proposal=candidate,browserAI=True))
            audit.extend(trial.get('regression',[]))
            trial['regression']=audit
            if trial['patch']:
                trial.update(patch=proposal,attempts=result['attempts'],reason=f'Changed {token[0]} to {replacement}. Line numbers refer to the normalized function.')
                return trial
            if result['attempts']>=60:break
        if result['attempts']>=60:break
    result['reason']='No single comparison change passed the visible tests.'
    return result
