"""Stateless Vercel entrypoint. No user data is stored on the server."""
import json
import os
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse,JSONResponse
from starlette.concurrency import run_in_threadpool
from engine import process
from projects import scan,github

app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
page=Path(__file__).with_name("index.html").read_text(encoding='utf8')
examples=json.loads(Path(__file__).with_name('algorithm_examples.json').read_text(encoding='utf8'))
page=page.replace('/*algorithmExamples*/[]',json.dumps(examples).replace('<',r'\u003c'))
methods=json.loads(Path(__file__).with_name('method_examples.json').read_text(encoding='utf8'))
page=page.replace('/*methodExamples*/[]',json.dumps(methods).replace('<',r'\u003c'))
enabled=bool(os.getenv('REPAIRFLOW_MODEL') and os.getenv('REPAIRFLOW_AI_URL') and os.getenv('REPAIRFLOW_KEY'))

from authentication import install
install(app)
@app.get('/')
def homepage(request:Request):
    if not app.state.providers or not request.scope.get('session',{}).get('identity'):
        public=page.split('<nav>')[0]+'''<script>
fetch('/auth/session',{cache:'no-store'}).then(r=>r.json()).then(s=>{
  for(const provider of s.providers)document.getElementById(provider+'Login').hidden=false
  document.getElementById('authError').textContent=s.providers.length?'':'Sign-in is being configured. Processing is disabled.'
}).catch(()=>document.getElementById('authError').textContent='Sign-in unavailable. Please reload.')
</script></html>'''
        return HTMLResponse(public,headers={'X-Frame-Options':'DENY'})

    return HTMLResponse(page.replace('const hosted=false,cloud=false','const hosted=true,cloud='+json.dumps(enabled)),
                        headers={'Cache-Control':'no-store','X-Frame-Options':'DENY'})

@app.get('/health')
def health():
    return {'status':'ok','ai':enabled,'revision':os.getenv('VERCEL_GIT_COMMIT_SHA','development')[:10]}

@app.get('/ranking')
def model_report():
    from ranking import report
    return report()


@app.get('/comparison')
def comparison_report():
    from benchmark import comparison
    return comparison()


@app.post('/{action}')
async def endpoint(action:str,request:Request):
    if action not in ('run','suite','sample','github','archive','snapshot','restore'):
        return JSONResponse({'error':'Unknown action'},404)
    try:
        limit=4000000 if action=='archive' else 65000 if action=='restore' else 50000
        raw=bytearray()
        async for chunk in request.stream():
            if len(raw)+len(chunk)>limit:raise ValueError('Input too large')
            raw.extend(chunk)
        if action=='archive':return await run_in_threadpool(scan,raw)
        data=json.loads(raw)
        if action in ('snapshot','restore'):
            from snapshots import snapshot
            return snapshot(action,request.session['identity'],data)
        if action=='sample':
            from suite import sample
            return sample()
        if action=='suite':
            from suite import replay
            return await run_in_threadpool(replay,data['entries'])
        if action=='github':
            return await run_in_threadpool(scan,await run_in_threadpool(github,data['repo'],data['ref']))
        if data.get('ai') or data.get('action')=='generate':
            if data.get('aiConsent') is not True:raise ValueError('Consent is required before sending data to hosted AI.')
            if not enabled:raise ValueError('Hosted AI is not configured. Choose rule search.')
            data['model']=os.environ['REPAIRFLOW_MODEL']
        return await run_in_threadpool(process,data)
    except (ValueError,SyntaxError) as exc:
        return JSONResponse({'error':str(exc)[:240]},400)
    except Exception:
        return JSONResponse({'error':'Check your inputs, file or public repository and try again.'},400)

