"""Evidência do ADR de fallback: compara large e mini direto no provider-fake, numa amostra de tickets.

Uso: python3 tests/mini_vs_large.py [N]   (N tickets, padrão 50; usa SIM_PORT como os outros ensaios)
Chama o simulador sem passar pelo gateway para isolar a diferença de qualidade entre os modelos.
As chaves são as do .env.example (aceitas só pelo simulador); o ambiente tem precedência.
"""
import json
import os
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
SIM = 'http://127.0.0.1:' + os.getenv('SIM_PORT', '8090')
example = dict(line.split('=', 1) for line in (ROOT/'.env.example').read_text(encoding='utf8').splitlines()
               if '=' in line and not line.startswith('#'))
KEY = {name: os.getenv(name, example.get(name, '')).strip() for name in ('FAKE_OPENAI_KEY', 'FAKE_ANTHROPIC_KEY')}
TICKETS = [json.loads(line) for line in (ROOT/'data'/'tickets.jsonl').read_text(encoding='utf8').splitlines()]


def ask(model, task, content):
    prompt = f'TASK: {task}\n{content}'
    if model.startswith('gpt-'):
        url, headers = SIM+'/openai/v1/chat/completions', {'Authorization': 'Bearer '+KEY['FAKE_OPENAI_KEY']}
        body = dict(model=model, messages=[dict(role='user', content=prompt)], max_tokens=2000)
    else:
        url, headers = SIM+'/anthropic/v1/messages', {'x-api-key': KEY['FAKE_ANTHROPIC_KEY'], 'anthropic-version': '2023-06-01'}
        body = dict(model=model, max_tokens=2000, messages=[dict(role='user', content=prompt)])
    req = Request(url, data=json.dumps(body).encode(), headers={**headers, 'Content-Type': 'application/json'})
    with urlopen(req, timeout=60) as res:
        data = json.load(res)
    return data['choices'][0]['message']['content'] if 'choices' in data else data['content'][0]['text']


def pairs(task, large, mini, contents):
    with ThreadPoolExecutor(16) as pool:
        big = list(pool.map(lambda c: ask(large, task, c), contents))
        small = list(pool.map(lambda c: ask(mini, task, c), contents))
    return big, small


def main(n):
    texts = [t['text'] for t in TICKETS[:n]]

    big, small = pairs('classify', 'gpt-fake-large', 'gpt-fake-mini', texts)
    big, small = [json.loads(x) for x in big], [json.loads(x) for x in small]
    same = Counter()
    for b, s in zip(big, small):
        same['category'] += b['category'] == s['category']
        same['priority'] += b['priority'] == s['priority']
        same['ambos'] += b == s
    print(f'classify ({n} tickets, gpt-fake-large x gpt-fake-mini): categoria igual {same["category"]}/{n}, '
          f'prioridade igual {same["priority"]}/{n}, resposta idêntica {same["ambos"]}/{n}')

    big, small = pairs('extract', 'gpt-fake-large', 'gpt-fake-mini', texts)
    big, small = [json.loads(x) for x in big], [json.loads(x) for x in small]
    same, cited = Counter(), sum(b['order_number'] is not None for b in big)
    for b, s in zip(big, small):
        same['order'] += b['order_number'] == s['order_number']
        same['product'] += b['product'] == s['product']
        same['ambos'] += b == s
        same['pedido_errado'] += s['order_number'] is not None and s['order_number'] != b['order_number']
    print(f'extract ({n} tickets, gpt-fake-large x gpt-fake-mini): pedido igual {same["order"]}/{n}, '
          f'produto igual {same["product"]}/{n}, resposta idêntica {same["ambos"]}/{n}; '
          f'mini devolveu número de pedido diferente do large em {same["pedido_errado"]} (large citou pedido em {cited})')

    sample = texts[:10]
    big, small = pairs('suggest', 'claude-fake-large', 'claude-fake-mini', sample)
    ratio = sum(len(s) for s in small) / sum(len(b) for b in big)
    print(f'suggest ({len(sample)} tickets, claude-fake-large x claude-fake-mini): idênticas '
          f'{sum(b == s for b, s in zip(big, small))}/{len(sample)}, tamanho do texto do mini = {ratio:.0%} do large')

    days = sorted({t['created_at'][:10] for t in TICKETS})[:7]
    batches = ['\n'.join([f"[{t['id']}] {t['text']}" for t in TICKETS if t['created_at'][:10] == d][:150]) for d in days]
    big, small = pairs('topics', 'claude-fake-large', 'claude-fake-mini', batches)
    equal = sum(json.loads(b) == json.loads(s) for b, s in zip(big, small))
    print(f'topics ({len(days)} lotes diários {days[0]}..{days[-1]}, claude-fake-large x claude-fake-mini): '
          f'relatório idêntico {equal}/{len(days)}')


if __name__ == '__main__':
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 50)
