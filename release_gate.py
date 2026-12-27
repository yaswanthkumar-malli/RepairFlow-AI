"""Offline maintainer tool. Never exposed as a web endpoint."""
import argparse
import ast
import base64
import difflib
import hashlib
import json
import re
import subprocess
import uuid
from pathlib import Path
from engine import parse, process
from projects import repository

def native(code, rows, image):
    if not re.fullmatch(r'sha256:[0-9a-f]{64}',image):
        raise ValueError('Use an audited local Python image ID')
    fn=parse(code)
    # Only re-emit accepted AST. No project mounts, original files or credentials.
    program=ast.unparse(fn)+'\n'
    for row in rows:
        program+=f'print({fn.name}(*{row[:-1]!r}))\n'
    name='asterline-'+uuid.uuid4().hex
    args=['docker','run','--rm','--pull=never','--name',name,'--runtime=runsc',
          '--network=none','--cap-drop=ALL','--security-opt=no-new-privileges',
          '--read-only','--user=65534:65534','--pids-limit=16','--memory=96m',
          '--memory-swap=96m','--cpus=0.5','--ulimit','cpu=2:2','--log-driver=none',
          '-i','--entrypoint=python3',image,'-I','-S','-B','-']
    try:
        out=subprocess.run(args,input=program,text=True,capture_output=True,timeout=10,check=True)
    except subprocess.TimeoutExpired:
        subprocess.run(['docker','rm','-f',name],capture_output=True,timeout=5)
        raise
    if out.stdout.splitlines()!=[str(row[-1]) for row in rows]:
        raise ValueError('Native regression mismatch')

def api(endpoint, payload=None):
    args=['gh','api','--hostname','github.com',endpoint]
    if payload is not None:
        args+=['--method',payload.pop('_method','POST'),'--input','-']
    out=subprocess.run(args,input=json.dumps(payload) if payload else None,
                       text=True,capture_output=True,timeout=30,check=True)
    return json.loads(out.stdout)

def publish(slug,path,base,old,new,approve):
    slug,_=repository(slug)
    if not re.fullmatch(r'[A-Za-z0-9_./-]+\.py',path) or any(x in ('','.','..') for x in path.split('/')):
        raise ValueError('Invalid Python path')
    if not re.fullmatch(r'[A-Za-z0-9_-]+',base):
        raise ValueError('Invalid base branch')
    root='repos/'+slug
    head=api(root+'/git/ref/heads/'+base)['object']['sha']
    endpoint=root+'/contents/'+path
    blob=api(endpoint+'?ref='+head)
    if blob.get('type')!='file' or blob.get('path')!=path or blob.get('encoding')!='base64':
        raise ValueError('Expected a regular file')
    source=base64.b64decode(blob['content']).decode()
    if source.count(old)!=1 or not any(ast.get_source_segment(source,n)==old and not n.decorator_list
            for n in ast.parse(source).body if isinstance(n,ast.FunctionDef)):
        raise ValueError('Expected exactly one matching top-level function')
    updated=source.replace(old,new,1)
    ast.parse(updated)
    diff=''.join(difflib.unified_diff(source.splitlines(True),updated.splitlines(True),path,path))
    key=hashlib.sha256(json.dumps([slug,base,head,path,updated]).encode()).hexdigest()[:16]
    print(slug,base,head,ascii(diff))
    if not approve or input('Type OPEN '+key+' to push a branch and open a draft PR: ')!='OPEN '+key:
        return
    if api(root+'/git/ref/heads/'+base)['object']['sha']!=head:
        raise ValueError('Base moved. Review again.')
    branch='asterline/'+uuid.uuid4().hex
    api(root+'/git/refs',dict(ref='refs/heads/'+branch,sha=head))
    title='Review verified function change in '+path
    api(endpoint,dict(_method='PUT',message=title,branch=branch,sha=blob['sha'],
                      content=base64.b64encode(updated.encode()).decode()))
    print(api(root+'/pulls',dict(title=title,base=base,head=branch,draft=True,
          body='Asterline scalar tests and isolated CPython replay passed. Review repository CI before merging.'))['html_url'])

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('case')
    parser.add_argument('--image',required=True)
    parser.add_argument('--pr',nargs=3,metavar=('OWNER/REPO','PATH','BASE'))
    parser.add_argument('--approve',action='store_true')
    args=parser.parse_args()
    case=json.loads(Path(args.case).read_text(encoding='utf8'))
    data={k:case[k] for k in ('code','tests','hidden')}
    if 'proposal' in case:
        data.update(browserAI=True,proposal=case['proposal'])
    result=process(data)
    if result.get('decision')!='passed':
        raise ValueError('Require visible and independent checks')
    native(result['patch'],data['tests']+data['hidden'],args.image)
    print('Isolated native replay passed')
    if args.pr:
        publish(*args.pr,data['code'].strip(),result['patch'].strip(),args.approve)

if __name__=='__main__':
    main()
