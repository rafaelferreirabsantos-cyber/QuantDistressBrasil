# Sprint 04 — Protocolo de integração temporal

ImpactUFSCar — Área de Pesquisa & Mercado. Protocolo experimental para o recorte anual de 2019 a 2025.

## Perguntas separadas

1. **Ocorrência.** Na população efetivamente observável e em risco no corte, a pressão financeira se associa à primeira divulgação elegível de pedido de recuperação judicial? Quality acrescenta informação à comparação de referência?
2. **Trajetória.** Entre companhias sob pressão financeira ou num episódio documentalmente identificado, Quality acrescenta informação sobre continuidade, recuperação ou deterioração? A entrada nessa população depende de regra fixada antes do estudo. O seguimento de cada transição começa no marco adequado à pergunta e usa o estado conhecido nesse momento.

As duas perguntas têm populações, tempos de origem e desfechos próprios. O ingresso em recuperação judicial e a recuperação econômica posterior são acontecimentos distintos. O encerramento judicial também não certifica recuperação operacional.

## Formação da base antes de observar desfechos

1. Defina a data de corte em Brasília, o exercício elegível e a regra de seleção da última referência anual. Para dados com dia público confirmado e hora desconhecida, a versão passa a ser elegível às 00:00 do dia seguinte. Guarde o instante de corte e a revisão do conjunto de evidências.
2. Identifique a companhia por código CVM e CNPJ. Uma divergência, mudança de CNPJ ou código, incorporação ou reorganização requer vínculo histórico documentado. Nomes, grupo econômico e similaridade de identificadores ajudam a localizar documentos. O vínculo entre pessoas jurídicas só entra após diligência explícita.
3. Selecione DFP e classificação FCA disponíveis no corte, com versão e evidência próprias. Preserve classe, papel do formulário, versão, escopo, data de referência, períodos, data de recebimento, data pública, instante de elegibilidade, identificador da evidência, URL e SHA-256. Mantenha CAD atual como diagnóstico. Um emissor inativo ou cancelado hoje pode ter sido elegível no corte.
4. Valide contas dentro da mesma entrega e do mesmo escopo com as regras contábeis vigentes. Comparativos herdam disponibilidade da edição que os publicou. A ausência de consolidado precisa de evidência na referência, e o escopo individual tem referência própria. Falta de versão, contas, classificação, evidência, divulgação ou disponibilidade de consolidação produz diagnóstico de cobertura. A saída de uma fonte ou interrupção de demonstrações exige documentação contemporânea para separar a perda de observação do estado da empresa.
5. Congele cada coorte de referência e os dados de todos os pares com disponibilidade até o mesmo corte. O benchmark conserva setor FCA exato, mesmo ano, escopo e componente, elegibilidade contábil e setorial, exclusão do CVM do alvo, 30 pares distintos e pelo menos dois valores distintos. Conserve IDs e hashes dos pares. A referência revisada pode ser explorada no seu próprio modo. A insuficiência em um eixo temporal mantém o eixo indisponível. [Benchmark 03b.1](sprint-03b-resultados.md)

Publique a cobertura de versões, contas, setor e pares antes de anexar rótulos. Nenhum documento futuro de eventos ou busca por casos pode determinar versão contábil, elegibilidade, imputação, extremos, pesos ou composição de pares.

## População em risco e observabilidade

Use a mesma identidade jurídica para histórico e evento. O protocolo distingue ausência de recuperação identificada com janela prévia verificada, recuperação já em curso, episódio anterior indeterminado, episódio encerrado, falência anterior identificada e histórico insuficiente. O marcador de múltiplos episódios usa identificadores verificados e fica à parte. Candidatos anteriores ainda em diligência devem bloquear a alegação de histórico completo para a identidade. Um pedido antigo sem estado processual verificável não estabelece que a empresa continua em recuperação. Recorrência após encerramento forma coorte separada. A população observada no fim do painel não substitui o cadastro histórico.

O protocolo trata o dia civil de corte como zona de ambiguidade para evidência de eventos sem horário. O estado prévio usa divulgações estritamente anteriores ao dia de corte. Um marco relevante no próprio dia recebe `evento_no_dia_do_corte`. Valide antes de qualquer aplicação qual janela documental prévia satisfaz a pergunta de primeira ocorrência, inclusive fontes e evidências anteriores a 2019. A ausência identificada expressa o escopo consultado.

## Ocorrência, horizonte e censura

O evento primário proposto é a primeira divulgação pública verificável, no escopo documentado, de um pedido elegível de recuperação judicial diretamente ligado à companhia. Mantenha data do pedido, protocolo, decisão e divulgação separadas. O deferimento do processamento e a concessão da recuperação têm papéis próprios. Use processo e episódio verificados para distinguir o pedido inaugural de comunicados de acompanhamento e múltiplos processos. Datas retrospectivas, nomes de grupo, menções de terceiros e classificações pendentes seguem para curadoria. [Taxonomia](sprint-04b-taxonomia-eventos.md)

| Situação | Condição operacional |
| --- | --- |
| Dentro do horizonte | Primeira divulgação primária admissível após o dia do corte e até o fim da janela, com episódio confirmado e sem concorrência anterior observada. |
| Fora do horizonte | Primeira divulgação admissível observada depois da janela e acompanhamento suficiente até o fim da janela. |
| Ausência observada | Cobertura documental contínua e verificável da identidade até o fim da janela, sem evento elegível identificado ou diligência pendente relevante. |
| Acompanhamento insuficiente | Acesso, janela, identidade ou evidência de observação inadequados para uma classificação. |
| Censura à direita | A cobertura contínua começou até o corte e termina dentro da janela sem desfecho admissível antes desse fim. Preserve a última data e o motivo. Cancelamento, fechamento de capital ou interrupção documental podem causar perda de observação. |
| Evento concorrente | Decretação de falência ou conversão documentada que antecede e impede a ocorrência primária na análise adotada. A adjudicação jurídica e a validade da ordem exigem fontes próprias. |
| Empate ou ambiguidade | Eventos relevantes no mesmo dia sem ordem temporal demonstrada, episódio indeterminado ou revisão aberta que pode mudar a classificação. |
| Estado anterior | Recuperação em curso, episódio anterior encerrado e histórico insuficiente permanecem separados da incidência inicial. |

O horizonte inicial de ocorrência tem 12 meses civis. Os horizontes de 6 e 24 meses são sensibilidades pré-especificadas. Uma data final inexistente no mês de destino cai no último dia daquele mês. A classificação registra o último acompanhamento efetivamente observado. O piloto de notícias e referências do IPE documenta a cobertura de descoberta e de fontes. Cobertura de descoberta não demonstra cobertura contínua por companhia.

Para a trajetória, examine separadamente continuidade operacional, encerramento judicial e falência, com transições registradas a partir de pedido, deferimento ou outro marco pré-especificado. O acompanhamento proposto é de 24 meses após a entrada nessa coorte, com 36 meses como extensão sujeita à maturação dos dados. [Plano da Sprint 05](sprint-05-plano.md)

## Saídas e revisão

As consultas experimentais e os testes ficam em `quantdistress.data.point_in_time` e `quantdistress.evaluation.integration04`. O contrato separa os insumos temporais do corte, a evidência da observação prévia, o inventário de marcos e a classificação da janela futura. Exemplos sintéticos exercitam a seleção sem vazamento. A admissibilidade empírica depende da cobertura comprovada. O protocolo permanece sujeito à aprovação da Pesquisa & Mercado.
