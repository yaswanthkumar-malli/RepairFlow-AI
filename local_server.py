import json,sqlite3,webbrowser,threading,os
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from engine import process
from contextlib import closing
from projects import scan,github

ROOT=Path(__file__).resolve().parent
PORT=int(os.environ.get("REPAIRFLOW_PORT",8765))
URL=f"http://127.0.0.1:{PORT}"

class Handler(BaseHTTPRequestHandler):
    def send(self,data,status=200):
        raw=data if isinstance(data,bytes) else json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type","text/html; charset=utf-8" if isinstance(data,bytes) else "application/json")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Length",str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
    def do_GET(self):
        if self.path=='/':return self.send((ROOT/'index.html').read_bytes())
        self.send_error(404)
    def do_POST(self):
        if self.headers.get('Origin')!=URL or self.headers.get('Content-Type')!='application/json':
            return self.send({'error':'Open '+URL},403)
        try:
            n=int(self.headers['Content-Length'])
            if self.path=='/archive' and 0<n<=5000000:
                return self.send(scan(self.rfile.read(n)))
            if not 0<n<=50000:raise ValueError("Input too large")
            d=json.loads(self.rfile.read(n))
            if self.path=='/ollama':
                import urllib.request
                try:
                    with urllib.request.urlopen('http://127.0.0.1:11434/api/tags',timeout=2) as response:
                        ready=any(m.get('name')==d.get('model') for m in json.load(response)['models'])
                except (OSError,ValueError,KeyError):
                    ready=False
                return self.send({'ready':ready})
            if self.path=='/github':
                return self.send(scan(github(d['repo'],d['ref'])))
            with closing(sqlite3.connect(ROOT/'runs.sqlite')) as db, db:
                db.execute("CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY,stamp TEXT DEFAULT CURRENT_TIMESTAMP, data TEXT)")
                if self.path=='/history':
                    result=[dict(id=i,date=s,data=json.loads(v)) for i,s,v in db.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 10")]
                elif self.path=='/clear':
                    db.execute("DELETE FROM runs")
                    result={}
                elif self.path=='/run':result=process(d)
                else:raise ValueError("Unknown endpoint")
                if self.path=='/run' and d.get('action')!='generate' and not d.get('preview') and not d.get('privateSession'):
                    db.execute("INSERT INTO runs(data) VALUES (?)",(json.dumps(dict(input=d,result=result)),))
                    db.execute("DELETE FROM runs WHERE id NOT IN (SELECT id FROM runs ORDER BY id DESC LIMIT 10)")
            self.send(result)
        except Exception as e:self.send({'error':str(e)},400)

if __name__=='__main__':
    server=ThreadingHTTPServer(('127.0.0.1',PORT),Handler)
    print("RepairFlow AI running at",URL,flush=True)
    if '--open' in __import__('sys').argv:threading.Timer(.5,webbrowser.open,args=[URL]).start()
    server.serve_forever()
