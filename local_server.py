import os
import sys
import threading
import webbrowser
import uvicorn

if __name__ == '__main__':
    port=int(os.environ.get('REPAIRFLOW_PORT',8765))
    origin=f'http://127.0.0.1:{port}'
    os.environ['REPAIRFLOW_ORIGIN']=origin
    if '--open' in sys.argv:
        threading.Timer(1,webbrowser.open,args=[origin]).start()
    uvicorn.run('app:app',host='127.0.0.1',port=port,access_log=False)
