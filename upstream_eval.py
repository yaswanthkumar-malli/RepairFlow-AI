"""Reproduce two upstream defects with bounded, task-specific AST semantics."""
import ast
import io
import json
import zipfile
from projects import github

REVISION = '4257f44b0ff1181dedaedee6a447e133219fcebf'

def evaluate(name, fn, args):
    # Only interpret the varying operation. Reject changes elsewhere via template check.
    if name == 'bitcount':
        n, = args
        op = fn.body[1].body[0].op
        for count in range(128):
            if not n:
                return count
            n = n ^ (n-1) if isinstance(op, ast.BitXor) else n & (n-1)
    else:
        a,b = args
        first = fn.body[0].orelse[0].value.args[0]
        for _ in range(128):
            if b == 0:
                return a
            a,b = (a%b,b) if isinstance(first, ast.BinOp) else (b,a%b)
    return None

def measure(name, original, corrected, tests):
    fn=ast.parse(original).body[0]
    src=ast.unparse(fn)
    if name=='bitcount':
        template='def bitcount(n):\n count=0\n while n:\n  n ^= n-1\n  count+=1\n return count'
        patch=src.replace('^=', '&=')
    else:
        template='def gcd(a,b):\n if b==0: return a\n else: return gcd(a%b,b)'
        patch=src.replace('a % b, b','b, a % b')
    if src!=ast.unparse(ast.parse(template)):
        raise ValueError('Unexpected upstream structure')
    candidate=ast.parse(patch).body[0]
    def passed(node):
        return sum(evaluate(name,node,x)==expected for x,expected in tests)
    return dict(task=name,total=len(tests),before=passed(fn),after=passed(candidate),
                reference_match=patch==ast.unparse(ast.parse(corrected).body[0]))

def main():
    archive=zipfile.ZipFile(io.BytesIO(github('jkoppel/QuixBugs',REVISION)))
    def read(path):
        return archive.read('QuixBugs-'+REVISION+'/'+path).decode()
    for name in ('bitcount','gcd'):
        tests=[json.loads(line) for line in read('json_testcases/'+name+'.json').splitlines()]
        print(measure(name,read('python_programs/'+name+'.py'),
                      read('correct_python_programs/'+name+'.py'),tests))

if __name__=='__main__':
    main()
