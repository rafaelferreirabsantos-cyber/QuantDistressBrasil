# Sprint 04B — Taxonomia de Financial Distress

ImpactUFSCar — Área de Pesquisa & Mercado.

## Classes jurídicas

| Categoria canônica | Evidência de ocorrência e distinção operacional |
| --- | --- |
| `pedido_recuperacao_judicial` | Ajuizamento elegível, com peça ou comunicação contemporânea que identifique a companhia. Guarde pedido, protocolo e primeira divulgação como campos distintos. |
| `deferimento_recuperacao_judicial` | Decisão que defere o processamento do pedido. Liminar ou tutela cautelar exige interpretação própria. |
| `apresentacao_plano_recuperacao` | Apresentação ou protocolo do plano em episódio identificado. |
| `aprovacao_plano_recuperacao` | Aprovação do plano pelos credores, com órgão, deliberação e data documentados. |
| `concessao_recuperacao_judicial` | Concessão judicial da recuperação, incluindo homologação quando fundamentada na decisão. |
| `encerramento_recuperacao_judicial` | Sentença ou anúncio oficial do encerramento. Registre recursos e mudanças de estado em diligência. |
| `recuperacao_extrajudicial` | Plano ou pedido de homologação extrajudicial, com subtipo e decisão separados. |
| `pedido_falencia` | Pedido de falência com sujeito e requerente identificados. |
| `decretacao_falencia` | Decisão que decreta falência. A mera existência de pedido permanece separada. |
| `conversao_recuperacao_em_falencia` | Decisão que converte episódio de recuperação em falência. Preserve o vínculo com o episódio original. |

Estas categorias seguem a sequência documental de atos prevista na legislação brasileira, com palavras-chave usadas somente na descoberta. [Lei 11.101/2005, Presidência da República](https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2005/lei/l11101.htm)

## Classes financeiras

| Categoria canônica | Evidência mínima na curadoria |
| --- | --- |
| `inadimplencia_financeira` | Descumprimento de obrigação financeira identificável. Registre obrigação, data e eventual período de cura quando disponíveis. |
| `descumprimento_covenant` | Cláusula e fato documentados. Distinga descumprimento, renegociação, tolerância e aceleração. |
| `renegociacao_divida` | Tratativas ou acordo noticiados pelo emissor. Use subtipo para distinguir o estágio. |
| `reestruturacao_divida` | Modificação documentada da estrutura em contexto de reestruturação. Preserve condições e eficácia. |
| `standstill` | Acordo de suspensão ou tolerância documentado, com escopo e duração quando conhecidos. |
| `alongamento_material_passivos` | Prorrogação identificada e evidência de materialidade. O critério quantitativo exige homologação. |
| `conversao_divida_participacao` | Instrumento de dívida convertido em participação, com data e instrumento identificados. |
| `capitalizacao_reestruturacao` | Capitalização documentada e associada a plano ou negociação de reestruturação. |
| `venda_ativos_desalavancagem` | Venda de ativos com associação explícita a desalavancagem ou recuperação. |

Os registros de reestruturação jurídica no exterior, menção sem novo evento e evento indeterminado têm códigos de triagem próprios. Cancelamento de registro, fusão, fechamento de capital e ausência de demonstrações pertencem primeiro ao diagnóstico de população e seguimento. A gravidade, o efeito jurídico e a relação com a pergunta científica variam por classe.

## Evento primário proposto

A primeira divulgação pública verificável de pedido elegível de recuperação judicial da companhia é a proposta inicial para o estudo de ocorrência. A origem pública tem de ser identificada e a busca pela primeira divulgação precisa definir seu escopo. O evento pertence à pessoa jurídica diretamente afetada. Grupo econômico, CNPJ, código CVM, processo e episódio têm papéis independentes. O mesmo processo pode reunir várias empresas e nenhum evento deve ser transferido entre elas sem evidência.

Atribua `EVENT_ID` por identidade, tipo, documento, processo e ocorrência. A fase de deduplicação usa identidade, processo, episódio, tipo e data do ato quando esses vínculos foram confirmados. Marca repetições com `EVENT_ID_CANONICO` e preserva a proveniência, priorizando a primeira divulgação verificável do grupo. Um novo ato dentro do mesmo episódio guarda seu tipo próprio. Menções de terceiro, negativas, hipóteses, datas incompletas e seguimentos ficam na fila.
