# Plano científico da Sprint 05

ImpactUFSCar — Área de Pesquisa & Mercado. Protocolo proposto para decisão futura da equipe.

## Critérios de entrada

1. Homologar o significado da primeira divulgação, a janela documental anterior à entrada no painel, o tratamento de episódios recorrentes e os marcos de trajetória. Registrar divergências de dois revisores humanos independentes quando disponíveis. Revisar amostras de candidatos descartados e de resultados negativos da busca.
2. Confirmar que DFP e FCA têm identidade, versão, valores e disponibilidade demonstráveis no corte, inclusive para os pares. Medir cobertura das duas dimensões na mesma população, por ano, setor, escopo, situação cadastral e emissor distinto. Investigar seleção em razão de perda de divulgação, exclusão de grupos pequenos e documentação mais farta em empresas sobreviventes.
3. Verificar a maturação de cada horizonte, o número de eventos e de emissores distintos, a cobertura prévia, censura e incidência concorrente. Examine se existe suporte em todos os blocos cronológicos antes de escolher o número de parâmetros. Se a cobertura, os eventos ou a representatividade forem insuficientes, faça estudo de casos auditáveis ou análise descritiva de disponibilidade e transições observadas.

## Perguntas, coortes e desfechos

| Análise | Entrada na coorte | Desfecho e janela |
| --- | --- | --- |
| Ocorrência de distress | Emissor observável e elegível no corte, sem episódio identificado na janela histórica coberta. Recuperações anteriores encerradas formam uma coorte de recorrência separada. | Primeira divulgação pública verificável de pedido diretamente atribuível, em 12 meses. Sensibilidades em 6 e 24 meses. Falência concorrente, censura e acompanhamento indeterminado têm registros próprios. |
| Trajetória após distress | Entrada fixada por um marco documental ou por um critério de pressão fixado no desenvolvimento, com ativos e indicadores disponíveis antes da entrada. | Continuidade operacional, recuperação e deterioração definidas como desfechos distintos. Proposta de 24 meses, com extensão a 36 meses somente onde o seguimento estiver maduro. |

Para continuidade operacional, testar uma série de demonstrações e métricas econômicas verificáveis, com regras explícitas para suspensão ou falta de reporte. Para recuperação, separar encerramento judicial de evidências econômicas como retorno a geração de caixa e continuidade. Para deterioração, registrar conversão em falência e interrupção operacional documentada como transições distintas. Fixar a definição de cada desfecho antes de ver o desempenho comparativo.

## Comparação incremental

- **Referência.** Financial Distress Score `03b.1` com controles comuns pré-especificados. Candidatos a homologação são logaritmo do ativo total positivo, antiguidade observada de registro e efeitos de período, setor e escopo. Só entram controles cuja disponibilidade no corte e suporte estatístico estejam demonstrados.
- **Ampliado.** Mesmos controles e Financial Distress com o Quality Score `03b.1`. Comparar os dois modelos na interseção com ambos os eixos e controles admissíveis, com mesmos cortes, população, horizontes, eventos e políticas de censura. Relatar à parte a cobertura adicional de um modelo que use somente Distress e a seleção induzida pelo caso completo.
- Congelar contas, pesos, orientação, piso de pares, regras de referência temporal, seleção de outliers e definições de eventos antes da validação final. A ausência de score é uma restrição de universo, sem substituição implícita. Preservar separação entre os dois eixos.

## Desenvolvimento, validação e teste

1. Ordenar cortes cronologicamente e definir três blocos com datas e maturação registradas após a auditoria de cobertura. O último horizonte de desenvolvimento precisa ter maturado antes de começar a validação. Faça o mesmo entre a janela de validação e o teste final. A data final verificável por fonte e emissor limita o último corte de cada horizonte.
2. No desenvolvimento, testar regressão logística interpretável para rótulos binários comparáveis e especificações simples de sobrevivência quando houver tempos, censura e eventos suficientes. Estimar separadamente incidência acumulada sob concorrência e modelos de associação por causa, conforme o estimando adotado. Definir tratamento das repetições por emissor e das sobreposições de horizontes. Congelar o modelo e quaisquer transformações ou etapas de calibração ao terminar a validação. [Riscos concorrentes em análise de sobrevivência](https://pmc.ncbi.nlm.nih.gov/articles/PMC4741409/)
3. No teste final reservado, avaliar uma vez os pares referência/ampliado na mesma amostra. Reportar política para censura, taxas observadas, curvas precisão-revocação e PR-AUC com método de integração declarado, ROC-AUC como medida complementar e diferenças pareadas. Para modelos probabilísticos, conferir calibração no horizonte compatível, intercepto, inclinação e erro de probabilidade com método para dados censurados quando aplicável. Ao avaliar modelos de tempo, usar estimadores de incidência e métricas adequadas ao horizonte e à censura. [Precisão-revocação para classes desbalanceadas](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0118432)
4. Quantificar a incerteza com reamostragem por emissor, mantendo todas as suas observações e comparando as previsões pareadas. Reportar resultados por período e setor apenas com suporte suficiente, incluindo incidência basal, tamanho, perdas de cobertura e eventos. Registrar sensibilidades para definição de população, recorrência e censura, sem escolher a variante pelo teste final.

## Entrega esperada se autorizada

Relatório pré-registrado com corte, coortes, horizonte, fontes, versões de código, critérios de inclusão, configuração de referências e estimandos. Tabelas reprodutíveis de cobertura, censura e desfechos, métricas comparativas e limitações para generalização. Caso a validação seja inviável, entregar a investigação das lacunas e um conjunto auditado de casos para aprofundamento.
