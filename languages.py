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
    # Deliberately exclude arithmetic and coercion semantics that differ by runtime.
    if re.search(r'[^\w\s{}();,<>=!\-]',body) or re.search(r'\b(?:while|for|new|this|throw|class|var|let|const)\b',body):
        raise ValueError('Supported subset: braced if/else, scalar return, comparisons, integer literals. No calls or arithmetic.')
    lines=['def '+name+'('+','.join(args)+'):']; depth=1
    for part in re.split(r'([{};])',body):
        part=part.strip()
        if not part: continue
        if part=='{': depth+=1; continue
        if part=='}': depth-=1; continue
        if part==';': continue
        condition=re.fullmatch(r'if\s*\(([^()]*)\)',part)
        if condition: text='if '+condition[1]+':'
        elif part=='else': text='else:'
        elif re.fullmatch(r'return\s+(?:-?\d+|true|false|[A-Za-z_]\w*)',part): text=part
        else: raise ValueError('Unsupported statement. Use braced if/else and scalar returns.')
        text=text.replace('===','==').replace('!==','!=')
        text=re.sub(r'\btrue\b','True',text); text=re.sub(r'\bfalse\b','False',text)
        lines.append('    '*depth+text)
    if depth!=1: raise ValueError('Unbalanced braces')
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
    result=engine(dict(data,code=normalized,language='python'))
    # Return a repair in the original language by verifying each single comparison edit.
    if result.get('patch'):
        original=data['code']; result['patch']=None
        for token in re.finditer(r'===|!==|<=|>=|==|!=|<|>',original):
            for replacement in ('<','<=','>','>=','==','!='):
                candidate=original[:token.start()]+replacement+original[token.end():]
                checked=engine(dict(data,code=normalize(candidate,language),preview=True))
                if all(row['ok'] for row in checked['before']):
                    result['patch']=candidate
                    result['after']=checked['before']
                    result['checks']=engine(dict(data,code=normalize(candidate,language),tests=data.get('hidden') or data['tests'],hidden=[],preview=True))['before'] if data.get('hidden') else []
                    result['reason']='Single comparison repair verified against visible tests.'
                    return result
    return result
