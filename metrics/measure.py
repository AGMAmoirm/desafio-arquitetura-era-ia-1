"""AST estática dos módulos do pacote fornecido. Sem dependências externas."""
import ast
import csv
import sys
from pathlib import Path
from collections import defaultdict
from html import escape


def analyze(root):
    trees = {'.'.join(p.relative_to(root).with_suffix('').parts):
             ast.parse(p.read_text(encoding='utf-8-sig'))
             for p in root.rglob('*.py') if p.name != '__init__.py'}
    edges, ratios = {}, {}
    for name, tree in trees.items():
        deps, aliases, classes = set(), {}, []
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                classes.append(node)
            if isinstance(node, ast.Import):
                for arg in node.names:
                    aliases[arg.asname or arg.name.split('.')[0]] = arg.name if arg.asname else arg.name.split('.')[0]
                    if arg.name.startswith(root.name+'.'):
                        deps.add(arg.name[len(root.name)+1:])
            if isinstance(node, ast.ImportFrom):
                prefix = node.module or ''
                if node.level:
                    package = [root.name]+name.split('.')[:-node.level]
                    prefix = '.'.join(package+([prefix] if prefix else []))
                for arg in node.names:
                    aliases[arg.asname or arg.name] = prefix+'.'+arg.name
                    for target in [prefix, prefix+'.'+arg.name]:
                        if target.startswith(root.name+'.'):
                            deps.add(target[len(root.name)+1:])
        edges[name] = (deps & trees.keys())-{name}

        def abstract(base):
            if isinstance(base, ast.Subscript):
                base = base.value
            first, dot, tail = ast.unparse(base).partition('.')
            return aliases.get(first,first)+dot+tail in ('typing.Protocol','abc.ABC')

        ratios[name] = sum(any(map(abstract,c.bases)) for c in classes)/len(classes) if classes else 0

    for name in sorted(trees):
        ca = sum(name in deps for deps in edges.values())
        ce = len(edges[name])
        i, a = ce/(ce+ca or 1), ratios[name]
        yield [name,ca,ce,*[f'{x:.2f}' for x in (i,a,abs(a+i-1))]]


def plot(rows, title):
    items = defaultdict(list)
    for name,_,_,i,a,_ in rows:
        items[float(i),float(a)].append(name)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="960" height="570" font-family="sans-serif" fill="#173453">',
           '<rect width="100%" height="100%" fill="#fafbfd"/>',
           f'<text x="40" y="38" font-size="21">Main Sequence · {escape(title)}</text>',
           '<path d="M80 80V480H480" fill="none" stroke="#789"/>',
           '<path d="M80 80L480 480" stroke="#078279" stroke-width="3" stroke-dasharray="8 5"/>',
           '<text x="180" y="550">Instabilidade (I)</text><text transform="translate(25 330) rotate(-90)">Abstração (A)</text>']
    for step in range(5):
        svg.append(f'<text x="{70+100*step}" y="518">{step/4:g}</text><text x="42" y="{485-100*step}">{step/4:g}</text>')
    y = 75
    for n, ((i,a),names) in enumerate(sorted(items.items()),1):
        x, cy = 80+400*i, 480-400*a
        svg.append(f'<circle cx="{x}" cy="{cy}" r="11" fill="#1d4398"/><text x="{x}" y="{cy+4}" text-anchor="middle" fill="white" font-size="12">{n}</text>')
        svg.append(f'<text x="535" y="{y}" font-weight="bold">{n} · I {i:.2f} / A {a:.2f}</text>')
        for name in names:
            y += 19
            svg.append(f'<text x="555" y="{y}" font-size="14">{escape(name)}</text>')
        y += 30
    return '\n'.join(svg+['</svg>'])


if __name__ == '__main__':
    root, version = Path(sys.argv[1]), sys.argv[2]
    out = Path(__file__).parent/'results'
    out.mkdir(exist_ok=True)
    rows = list(analyze(root))
    with (out/f'{version}.csv').open('w',newline='',encoding='utf8') as f:
        writer = csv.writer(f,lineterminator='\n')
        writer.writerow(['component','ca','ce','i','a','d'])
        writer.writerows(rows)
    (out/f'{version}.svg').write_text(plot(rows,version),encoding='utf8')
