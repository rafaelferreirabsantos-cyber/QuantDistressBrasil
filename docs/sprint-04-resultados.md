# Sprint 04 — Resultados e parecer de viabilidade

ImpactUFSCar — Área de Pesquisa & Mercado. Execução documental de 2 de dezembro de 2026.

## Resultado observado

| Frente | Evidência produzida | Limite observado |
| --- | --- | --- |
| Versões financeiras | 1.094 chaves DFP anteriores sem fatos reproduzidas. Amostra planejada de 91 documentos, 15 consultados em 30 tentativas e 9 arquivos anteriores reexaminados. | A coleta ativa parou depois de 15 documentos consecutivos sem conexão útil. Nenhum pacote completo observado. |
| Contas entre versões | Seis membros internos íntegros e de identidade comprovada, quatro de versões anteriores ausentes do ZIP e dois de versões com fatos. Houve 64 coincidências na mesma versão e 88 em comparações entre versões. | Outras chaves ficaram sem correspondência. As 22 diferenças em reais concentram-se numa divergência de escala de uma demonstração legada. |
| Disponibilidade histórica | Executadas as consultas estritas em sete cortes, em 30 de junho do ano seguinte a cada exercício de 2019 a 2025. | Zero documentos DFP/FCA com prova suficiente de divulgação no piloto. Zero identidades com DFP e FCA no corte. Nenhuma referência histórica utilizável. |
| Eventos | 31 registros selecionados de 17 emissores. Quinze confirmados documentalmente, oito candidatos, um ambíguo e sete excluídos. Um pedido apresenta episódio verificado e primeira divulgação pública no escopo pesquisado. | As 31 revisões humanas seguem pendentes. Ausência de acompanhamento verificável por emissor impede classificação negativa e construção de coorte de incidência. |

Três marcos diretamente atribuíveis com data pública comprovada entram no diagnóstico temporal de eventos. A comparação com cortes é documental. Não se formou uma população de ocorrências e não ocorrências. Os quadros por recorte registram denominadores e motivos de bloqueio. O benchmark descritivo `03b.1` continua separado dos experimentos temporais. [Recuperação e reconciliação](sprint-04a-reconstrucao-temporal.md) · [Base de eventos](sprint-04b-curadoria-eventos.md) · [Protocolo de integração](sprint-04-integracao.md)

## Artefatos e verificações

| Pasta local | Conteúdo |
| --- | --- |
| `outputs/sprint04/documentos/` | Manifesto de tentativas e recuperação, inventário das lacunas DFP, cobertura por ano/setor/emissor, diferenças por versão e controles patrimoniais. |
| `outputs/sprint04/eventos/` | Curadoria, fila de revisão, sugestões textuais, cobertura do IPE e manifesto de integridade. |
| `outputs/sprint04/integracao/` | Cobertura DFP/FCA por corte, diagnóstico temporal separado dos eventos e manifesto das entradas e saídas. |

```powershell
uv run --locked python -m quantdistress.evaluation.audit04
uv run --locked python -m pytest -m 'not dados_oficiais'
```

A suíte de CI usa fixtures locais para seleção de versões e setores, bloqueio de dados futuros, encerramento e concorrência de eventos, identidade, falhas de recuperação, divergências de hash e reprodutibilidade. A reconciliação de ingestão com ZIP oficial 2024 tem execução própria em runner Linux e foi aprovada na revisão de reprodutibilidade do PR #3. [CI unitário da revisão 03B](https://github.com/rafaelferreirabsantos-cyber/QuantDistressBrasil/actions/runs/46939284746) · [Reconciliação oficial da revisão 03B](https://github.com/rafaelferreirabsantos-cyber/QuantDistressBrasil/actions/runs/46939284798)

A repetição com as capturas congeladas e o cache local reproduziu byte a byte os cinco arquivos do diagnóstico documental. Com os mesmos índices IPE e a mesma curadoria, cinco saídas substantivas de eventos e as duas tabelas por corte da integração também coincidiram byte a byte. Os hashes dos 13 arquivos listados nos manifestos finais foram verificados.

## Parecer científico

A entrega sustenta testes de infraestrutura e estudos de caso documentais. O recorte ainda carece de versões DFP e FCA publicamente datadas, coortes de pares admissíveis, revisão independente de eventos e acompanhamento contínuo mensurável. Os resultados de cobertura impedem qualquer validação preditiva neste recorte. O próximo passo científico exige demonstrar disponibilidade pública das versões e das referências, propor a cobertura mínima por população, homologar a curadoria e documentar a maturação dos rótulos. O plano separa ocorrência futura e trajetória posterior. Sua execução depende de aprovação da Pesquisa & Mercado. [Plano da Sprint 05](sprint-05-plano.md)
