"""Roteiro de aceitação. Não execute em paralelo com outro teste do simulador."""
import json
import os
import sys
from pathlib import Path
from time import monotonic
from urllib.request import urlopen, Request
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).parent/'characterization'))
from run import EDGE, SIM, ticket, day, month, routes, fixture, call
from flows import stream, report

expected = json.loads(fixture.read_text(encoding='utf8'))
gateway = 'http://127.0.0.1:'+os.getenv('GW_PORT','8700')
large = ('gpt-fake-large','claude-fake-large')


def reset():
    assert call('/admin/reset',{},SIM)[0] == 200


def calls():
    return list(reversed(call('/admin/calls?last=500',base=SIM)[1]))


def fail(provider,mode='error_500',model=None):
    data = dict(provider=provider,mode=mode)
    if model:
        data['model']=model
    assert call('/admin/failures',data,SIM)[0]==200


def direct(key,capability='classify',prompt='TASK: classify\nMeu pedido não chegou'):
    """Chama o gateway como a aplicação chama: API OpenAI-like, chave virtual no Authorization."""
    body = dict(model=capability,messages=[dict(role='user',content=prompt)],max_tokens=64)
    req = Request(gateway+'/v1/chat/completions',data=json.dumps(body).encode(),
                  headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
    try:
        with urlopen(req,timeout=15) as res:
            return res.status,json.load(res),res.headers.get('x-budget-remaining-usd')
    except HTTPError as error:
        return error.code,json.load(error),None


def governance():
    """Orçamento: consome até a recusa; limite: a 2ª chamada no minuto. Recusas não chegam ao provider."""
    reset()
    status, accepted = 200, 0
    while status == 200 and accepted < 20:
        before = len(calls())
        status,body,left = direct('demo-budget')
        after = len(calls())
        if status == 200:
            accepted += 1
            print('demo-budget',status,'saldo US$',left,'chamadas',before,'->',after)
    print('demo-budget',status,body,'chamadas',before,'->',after,'aceitas antes da recusa:',accepted)
    assert status==402 and before==after and accepted>=1, 'reinicie o gateway antes do ensaio'
    assert direct('demo-rate')[0]==200, 'reinicie o gateway antes do ensaio'
    before = len(calls())
    status,body,_ = direct('demo-rate')
    after = len(calls())
    print('demo-rate',status,body,'chamadas',before,'->',after)
    assert status==429 and before==after


def exercise():
    reset()
    result = report(EDGE,routes[2],month)[1]
    assert result['total_tickets']==5000 == sum(t['count'] for t in result['topics'])
    assert len([c for c in calls() if c['task']=='topics' and c['status']==200])==34
    print('34 lotes / 5000 tickets')
    for mode in ('error_500','timeout'):
        reset()
        fail('openai',mode)
        t = monotonic()
        assert call(routes[0],ticket)==expected['F1']
        elapsed = monotonic()-t
        models = [c['model'] for c in calls()]
        print('F1',mode,models,round(elapsed,3))
        assert models==[large[0],large[0],large[1]] and elapsed < 15
    reset()
    fail('anthropic','midstream_error')
    stream(EDGE,routes[1],ticket,True)
    assert len(calls())==1

    reset()
    for provider,model in zip(['openai','anthropic'],large):
        fail(provider,model=model)
    assert call(routes[0],ticket)==expected['F1']
    assert [c['model'] for c in calls()]==[large[0]]*2+[large[1]]*2+['gpt-fake-mini']
    stream(EDGE,routes[1],ticket)
    assert calls()[-1]['model']=='claude-fake-mini'
    assert report(EDGE,routes[2],day)==expected['F3']
    assert calls()[-1]['model']=='claude-fake-mini'
    assert call(routes[3],ticket)==[503,{'detail':'Capacidade de IA indisponível'}]
    print('Sem large: F1/F2/F3 mini, F4 503')
    reset()
    fail('openai')
    fail('anthropic')
    report(EDGE,routes[2],month,True)


if __name__ == '__main__':
    try:
        if '--governance' in sys.argv:
            governance()
        else:
            exercise()
    finally:
        reset()
