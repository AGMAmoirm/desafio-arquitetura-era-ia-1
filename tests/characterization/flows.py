import json
import time
from urllib.request import HTTPRedirectHandler, build_opener, Request
from urllib.error import HTTPError

clock = time.monotonic


class ManualRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def stream(edge, route, ticket, failure=False):
    request = Request(edge+route, data=json.dumps(ticket).encode(),headers={"Content-Type":"application/json"})
    t = clock()
    chunks, event, first = [], None, None
    with build_opener().open(request,timeout=30) as res:
        assert res.status == 200 and res.headers.get_content_type()=='text/event-stream'
        for raw in res:
            line = raw.decode().strip()
            if line.startswith('event:'):
                event = line[6:].strip()
            elif line.startswith('data:'):
                obj = json.loads(line[5:])
                if event:
                    assert obj['ticket_id']==ticket['ticket_id']
                    if failure:
                        assert obj['message']=='A geração foi interrompida'
                elif obj['chunk']:
                    first = first or clock()-t
                    chunks.append(obj['chunk'])
    elapsed = clock()-t
    print(f'F2 {event} primeiro={first} total={elapsed:.3f}s caracteres={len("".join(chunks))}',flush=True)
    assert event == ('error' if failure else 'end') and len(chunks)>1
    assert first <= 1.5 and first < elapsed/2
    return [200,dict(ticket_id=ticket['ticket_id'],suggestion=''.join(chunks))]


def report(edge, route, period, failure=False):
    req = Request(edge+route,data=json.dumps(period).encode(),headers={"Content-Type":"application/json"})
    client = build_opener(ManualRedirect)
    t = clock()
    with client.open(req,timeout=3) as r:
        elapsed = clock()-t
        assert elapsed <= 1 and r.status == 202 and int(r.headers['Retry-After'])>0
        url = edge+r.headers['Location']
    print(f'F3 202 em {elapsed:.3f}s',flush=True)
    while clock()-t < 60:
        time.sleep(.5)
        try:
            with client.open(url,timeout=3) as status:
                data = json.load(status)
                assert status.status==200
                if data['state']=='failed':
                    assert failure and data['reason'],data
                    print('F3 falha visível',data,round(clock()-t,3),flush=True)
                    return
                assert data['state'] in ('pending','running')
        except HTTPError as error:
            assert not failure and error.code==303, error.code
            with client.open(edge+error.headers['Location'],timeout=3) as res:
                data = json.load(res)
                print('F3 303 →',res.status,data['total_tickets'],round(clock()-t,3),flush=True)
                return [res.status,data]
    raise AssertionError('relatório excedeu 60 s')
