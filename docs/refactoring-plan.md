# Plano de refatoração incremental

## Ponto de partida
A v1 tem quatro consumidores de llm e D=0,80. A classificação tem Ca=1, Ce=3, I=0,75 e D=0,25. A regra é retirar o conhecimento de fornecedores das quatro features e de config, mantendo os validadores e algoritmos locais. O piloto é só a classificação. Inverter a dependência por um Protocol em ports, passar a chamada no ponto de composição e inicialmente tentar reduzir D também na feature. Comparar a métrica e executar os oito casos antes de escalar.

## Critério de aceite
Nenhum componente volátil com A e I abaixo de 0,50 e D de pelo menos 0,50. Apenas main conhece o adaptador concreto. Nenhuma mudança de corpo ou status entre as duas tags. Calcular com o mesmo analisador em cada etapa. Na fase seguinte, manter a extração e a classificação síncronas, avaliar fluxo incremental na sugestão e separar o ciclo do relatório da requisição HTTP.
