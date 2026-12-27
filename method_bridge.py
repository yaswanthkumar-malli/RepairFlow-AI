"""Translate a restricted, braced Java/JS subset into the bounded algorithm AST."""
import ast
import re
import algorithms

TYPE=r'(?:int\[\]|double\[\]|int|boolean|double|String|Map\s*<\s*String\s*,\s*Integer\s*>)'
IDENT=r'[A-Za-z_]\w*'

def signature(code,lang):
    if len(code)>6000 or lang not in ('java','javascript'):raise ValueError('Invalid method.')
    prefix=rf'(?:public\s+)?(?:static\s+)?({TYPE})' if lang=='java' else '(function)'
    m=re.fullmatch(rf'\s*{prefix}\s+({IDENT})\s*\(([^()]*)\)\s*\{{(.*)\}}\s*',code,re.S)
    if not m:raise ValueError('Use one named method with braces and no class wrapper.')
    params=re.sub(r'Map\s*<\s*String\s*,\s*Integer\s*>','Map',m[3])
    args=[]
    for p in params.split(','):
        prefix=rf'(?:{TYPE}|Map)\s+' if lang=='java' else ''
        a=re.fullmatch(prefix+rf'({IDENT})',p.strip())
        if not a:raise ValueError('Unsupported argument type.')
        args.append(a[1])
    return m,args

def translate(code,lang):
    m,args=signature(code,lang)
    integer=lang=='java' and not re.search(r'\bdouble\b',code)
    def expr(x):
        x=x.strip()
        if re.search(r'["\']',x):
            if not re.fullmatch(r'''(?:"[^"\\]*"|'[^'\\]*')''',x):raise ValueError('Use text parameters or simple string literals.')
            return x
        if re.search(r'[^a-zA-Z0-9_ .,+*/%<>=!()\[\]?&|\-]',x) or '//' in x:
            raise ValueError('Unsupported expression.')
        if x.count('[')>32:raise ValueError('Too many indexes.')
        x=re.sub(r'new int\[(\w+)\]',r'[0] * \1',x)
        x=re.sub(r'(\w+)\.length(?:\(\))?',r'len(\1)',x)
        x=re.sub(r'(\w+)\[(\w+)\]\s*\?\?\s*(\d+)',r'\1.get(\2, \3)',x)
        x=re.sub(r'\b(true|false)\b',lambda a:a[0].title(),x)
        x=x.replace('===','==').replace('!==','!=').replace('&&',' and ').replace('||',' or ')
        x=re.sub(r'!(?!=)',' not ',x).strip()
        for src,dst in [('trim','strip'),('toUpperCase','upper'),('toLowerCase','lower'),
                        ('getOrDefault','get'),('push','append'),('startsWith','startswith'),('endsWith','endswith')]:
            x=x.replace('.'+src+'(','.'+dst+'(')
        x=x.replace('Math.abs(','abs(').replace('Math.max(','max(').replace('Math.min(','min(')
        x=x.replace('Math.floor(','floor(')

        return x
    lines=['def '+m[2]+'('+','.join(args)+'):']
    depth=1
    buf=''
    parens=0
    quote=None
    tokens=[]
    for char in m[4]:
        if quote:
            if char==quote:quote=None
        elif char in ('"',"'"):quote=char
        elif char=='(':parens+=1
        elif char==')':parens-=1
        elif char in ';{}' and not parens:
            tokens.append((buf.strip(),char))
            buf=''
            continue
        buf+=char
    if buf.strip() or parens or quote:raise ValueError('Close each statement with a semicolon.')
    for text,delimiter in tokens:
        if delimiter=='}':
            if text or depth<=1:raise ValueError('Check braces and semicolons.')
            depth-=1
            continue
        if delimiter=='{':
            cond=re.fullmatch(r'(if|while)\s*\((.*)\)',text,re.S)
            loop=re.fullmatch(r'for\s*\(\s*(?:int|let|var)\s+(\w+)\s*=\s*(\d+)\s*;\s*\1\s*<\s*([^;]+);\s*(?:\1\+\+|\+\+\1)\s*\)',text)
            if cond:line=cond[1]+' '+expr(cond[2])+':'
            elif loop:line=f'for {loop[1]} in range({loop[2]}, {expr(loop[3])}):'
            elif text=='else':line='else:'
            else:raise ValueError('Use braced if, while or ascending for loops.')
        elif text.startswith('return '):line='return '+expr(text[7:])
        else:
            text=re.sub(rf'^(?:{TYPE}|let|const|var)\s+','',text)
            text=re.sub(r'^(\w+)\+\+$',r'\1 += 1',text)
            text=re.sub(r'^(\w+)--$',r'\1 -= 1',text)
            line=expr(text)
        lines.append('    '*depth+line)
        depth+=delimiter=='{'
        if depth>20:raise ValueError('Too many nested blocks.')
    if depth!=1:raise ValueError('Unbalanced braces.')
    fn=algorithms.parse('\n'.join(lines))
    class Semantics(ast.NodeTransformer):
        def visit_BinOp(self,node):
            self.generic_visit(node)
            if integer and isinstance(node.op,ast.Div):
                return ast.copy_location(ast.Call(func=ast.Name(id='int',ctx=ast.Load()),args=[node],keywords=[]),node)
            return node
    fn=ast.fix_missing_locations(Semantics().visit(fn))
    for node in ast.walk(fn):
        if isinstance(node,ast.Compare) and len(node.ops)>1:raise ValueError('Chained comparisons are unsupported.')
    return fn

def mutations(code,lang):
    start=code.index('{')
    comparisons=['>=','<=','>','<']+(['===','!=='] if lang=='javascript' else ['==','!='])
    groups=[comparisons,['+','-','*','/','%'],['toLowerCase','toUpperCase']]
    pattern=r'===|!==|==|!=|>=|<=|\+\+|--|\?\?|[<>+*/%-]|toLowerCase|toUpperCase|\b[01]\b'
    matches=list(re.finditer(pattern,code[start:]))
    for match in sorted(matches,key=lambda m:m[0].isdigit()):
        token=match[0]
        choices=['0','1'] if token.isdigit() else next((g for g in groups if token in g),[])
        for replacement in choices:
            if replacement!=token:
                yield code[:start+match.start()]+replacement+code[start+match.end():]

def process(data):
    lang=data['language']
    code=data['code']
    original=translate(code,lang)
    if data.get('ai'):raise ValueError('Use rule search or Browser AI for extended methods.')
    def candidates():
        if data.get('browserAI'):
            proposed=data['proposal']
            if code.split('{',1)[0].strip()!=proposed.split('{',1)[0].strip():
                raise ValueError('Keep the original method signature.')
            yield translate(proposed,lang),proposed
            return
        for proposal in mutations(code,lang):
            try:fn=translate(proposal,lang)
            except (ValueError,SyntaxError,RecursionError):continue
            yield fn,proposal
    return algorithms.process(data,translated=(original,candidates()))
