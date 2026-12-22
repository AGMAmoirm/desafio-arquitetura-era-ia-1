"""Prova da troca de modelo só por configuração do gateway. Executar sem outras avaliações simultâneas.

O ensaio não edita o gateway/config.json versionado: grava a variação em gateway/config.local.json
(ignorado pelo Git), que o gateway lê com precedência na inicialização, reinicia só o gateway e, no
finally, apaga a cópia e reinicia de novo. Ao final confere que o config.json versionado não mudou.
O roteiro manual do README edita o próprio config.json; o mecanismo é o mesmo (leitura no restart).
"""
import json
import subprocess
import time
from pathlib import Path

from resilience import routes, call, calls, reset, ticket, gateway, urlopen

ROOT = Path(__file__).resolve().parent.parent
VERSIONED = ROOT/'gateway'/'config.json'
LOCAL = ROOT/'gateway'/'config.local.json'


def compose(*args, **kw):
    return subprocess.run(['docker','compose',*args],cwd=ROOT,check=True,text=True,**kw)


def app_started():
    cid = compose('ps','-q','app',capture_output=True).stdout.strip()
    return subprocess.check_output(['docker','inspect','--format','{{.State.StartedAt}}',cid],text=True).strip()


def restart(expected):
    compose('restart','gateway')
    for _ in range(60):
        try:
            with urlopen(gateway+'/health',timeout=1) as response:
                if json.load(response).get('config')==expected:
                    return
        except OSError:
            pass
        time.sleep(.25)
    raise RuntimeError('Gateway indisponível ou com configuração inesperada')


if __name__ == '__main__':
    original = VERSIONED.read_bytes()
    config = json.loads(original)
    start = app_started()
    order = dict(ticket,text="Nota fiscal 123456, pedido #481516, produto smartwatch")
    reset()
    print('Original',call(routes[0],ticket),call(routes[3],order))
    print([c['model'] for c in calls()])
    try:
        route = config['routes']['classify']
        route[0],route[1] = route[1],route[0]
        config['routes']['extract'] = ['gpt-fake-mini']
        LOCAL.write_text(json.dumps(config,indent=2),encoding='utf8')
        restart('config.local.json')
        print('Troca',call(routes[0],ticket))
        assert calls()[-1]['model']=='claude-fake-large'
        result = call(routes[3],order)
        print('Extração com mini',result)
        print([c['model'] for c in calls()])
        assert result[1]['order_number']=='#123456' and result[1]['product'] is None
        assert start==app_started()
        print('App sem reinício',start)
    finally:
        LOCAL.unlink(missing_ok=True)
        restart('config.json')
        reset()
    assert VERSIONED.read_bytes()==original, 'gateway/config.json versionado foi alterado'
    print('gateway/config.json versionado intacto; config.local.json removido')
