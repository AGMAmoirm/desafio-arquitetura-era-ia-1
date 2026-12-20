import json
import os
import time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

EDGE = 'http://127.0.0.1:' + os.getenv('EDGE_PORT', '8000')
SIM = 'http://127.0.0.1:' + os.getenv('SIM_PORT', '8090')
ticket = dict(ticket_id="TK-00042", text="Meu pedido #481516 não chegou e já passou do prazo, urgente")
day = dict(start='2026-08-01', end='2026-08-01')
month = dict(day, end='2026-08-31')
routes = ['/tickets/classification','/tickets/reply-suggestion','/reports/topics','/tickets/extraction']
fixture = Path(__file__).with_name('responses.json')


def call(path, body=None, base=EDGE):
    req = Request(base+path, data=json.dumps(body).encode() if body is not None else None,
                  headers={'Content-Type':'application/json'})
    try:
        res = urlopen(req,timeout=40)
    except HTTPError as exc:
        res = exc
    with res:
        raw = res.read()
        return [res.status, json.loads(raw) if 'json' in res.headers.get_content_type() else raw.decode()]


def cases():
    for n, route in enumerate(routes,1):
        yield f'F{n}-invalid',route,dict(day,start='2026-08-02') if n==3 else dict(ticket,text='')
        yield f'F{n}',route,day if n==3 else ticket


if __name__ == '__main__':
    expected = json.loads(fixture.read_text(encoding='utf8'))
    for name,route,body in cases():
        from flows import stream, report
        t = time.monotonic()
        if name=='F2':
            actual = stream(EDGE,route,body)
        elif name=='F3':
            actual = report(EDGE,route,body)
        else:
            actual = call(route,body)
        if name in ('F1','F4'):
            elapsed = time.monotonic()-t
            print(name, round(elapsed,3))
            assert elapsed < (3 if name=='F1' else 15)
        if actual != expected[name]:
            raise AssertionError((name,actual))
        print(name,actual[0],'OK')
