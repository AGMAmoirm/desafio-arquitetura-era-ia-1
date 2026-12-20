"""Executar apenas no compose de demonstração, sem outras avaliações simultâneas."""
import json
import subprocess
import time
from pathlib import Path

from resilience import routes, call, calls, reset, ticket, gateway, urlopen


def app_id():
    cid = subprocess.check_output(['docker','compose','ps','-q','app'],text=True).strip()
    return subprocess.check_output(['docker','inspect','--format','{{.State.StartedAt}}',cid],text=True).strip()


def restart():
    subprocess.run(['docker','compose','restart','gateway'],check=True)
    for _ in range(40):
        try:
            with urlopen(gateway+'/health',timeout=1) as response:
                if response.status==200:
                    return
        except OSError:
            time.sleep(.25)
    raise RuntimeError('Gateway indisponível')


if __name__ == '__main__':
    file = Path('gateway/config.json')
    original = file.read_bytes()
    config = json.loads(original)
    start = app_id()
    order = dict(ticket,text="Nota fiscal 123456, pedido #481516, produto smartwatch")
    reset()
    print('Original',call(routes[0],ticket),call(routes[3],order))
    print([c['model'] for c in calls()])
    try:
        route = config['routes']['classify']
        route[0],route[1] = route[1],route[0]
        config['routes']['extract'] = ['gpt-fake-mini']
        file.write_text(json.dumps(config),encoding='utf8')
        restart()
        print('Troca',call(routes[0],ticket))
        assert calls()[-1]['model']=='claude-fake-large'
        result = call(routes[3],order)
        print('Extração com mini',result)
        print([c['model'] for c in calls()])
        assert result[1]['order_number']=='#123456' and result[1]['product'] is None
        assert start==app_id()
        print('App sem reinício',start)
    finally:
        file.write_bytes(original)
        restart()
        reset()
