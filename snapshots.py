"""Account-bound, user-held project files. No database or source logging."""
import base64
import json
import os
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


def cipher(identity):
    info=json.dumps(identity,separators=(',',':')).encode()
    key=HKDF(algorithm=hashes.SHA256(),length=32,salt=b'asterline-snapshot-v1',info=info).derive(
        os.environ['REPAIRFLOW_SESSION_SECRET'].encode())
    return Fernet(base64.urlsafe_b64encode(key))


def snapshot(action,identity,data):
    box=cipher(identity)
    if action=='restore':
        try:
            return json.loads(box.decrypt(data['token'].encode()))
        except (InvalidToken,AttributeError,KeyError,UnicodeError):
            raise ValueError('This file is invalid, changed, or belongs to a different account or key.') from None
    if data.get('language') not in ('python','java','javascript','sql'):
        raise ValueError('Choose a supported language.')
    payload={k:data[k] for k in ('language','code','spec','tests','hidden')}
    if not all(isinstance(payload[k],str) for k in ('code','spec')) or not all(
            isinstance(payload[k],list) and len(payload[k])<=100 and
            all(isinstance(row,list) and 2<=len(row)<=7 and all(valid_value(x) for x in row) for row in payload[k])
            for k in ('tests','hidden')):
        raise ValueError('Check the source and test rows.')
    raw=json.dumps(payload,ensure_ascii=False).encode()
    if len(raw)>40000:raise ValueError('Project exceeds the 40 KB file limit.')
    return {'token':box.encrypt(raw).decode()}


def valid_value(x):
    from algorithms import value
    try:value(x)
    except ValueError:return False
    return True
