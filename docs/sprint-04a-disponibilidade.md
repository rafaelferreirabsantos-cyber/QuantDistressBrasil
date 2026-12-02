# Dicionário de disponibilidade e consultas as-of

O recorte estrito preserva o par código CVM e CNPJ por formulário e referência. O código recebe zeros à esquerda e o CNPJ perde pontuação para a comparação. Alterações de código ou CNPJ exigem evidência explícita de continuidade antes de qualquer vínculo entre os pares. Na referência estatística, colisões anuais de código ou CNPJ retiram os pares ambíguos da coorte. [Conceitos da ingestão DFP](dicionario-dados.md)

| Campo lógico | Evidência e uso |
| --- | --- |
| `DT_REFER` | Data de referência do formulário. Define o exercício anual e integra a chave do documento com identidade e versão. |
| `DT_INI_EXERC`, `DT_FIM_EXERC` | Intervalo do fluxo ou data do saldo nas linhas contábeis. Pertencem à extração de fatos, na versão original de cada documento. |
| `DT_RECEB` | Data de recebimento indicada pela CVM. Sustenta a categoria de data informada quando é a única indicação temporal. |
| `DT_DIVULGACAO` | Dia ou instante público vinculado a uma prova da versão exata, preenchido apenas na categoria comprovada. O instante exige fuso explícito. |
| `DT_COLETA` | Instante da aquisição dos bytes do conteúdo, com fuso. Uma coleta recente admite uso histórico somente com prova independente da disponibilidade histórica daqueles valores. |
| `VERSAO`, `ID_DOC` | Número da versão e identificador documental. Um documento novo pode aparecer no mesmo exercício e altera a seleção a partir de sua disponibilidade. |
| `DT_DISPONIVEL` | Instante mínimo elegível no protocolo estrito. Para prova com precisão de dia, o limite é 00h do dia seguinte em `America/Sao_Paulo`. Quando a hora é comprovada, usa-se o instante correspondente. |
| `EVIDENCIA_TEMPORAL` | Identificador da prova, vinculada ao ID do documento e acompanhada de URL e SHA-256 próprios. A prova e o conteúdo contábil têm hashes separados. |
| `STATUS_TEMPORAL` | Categoria de evidência descrita abaixo. A seleção também indica bloqueios por ausência de hash do conteúdo, data posterior e incompatibilidade documental. |

| Categoria | Tratamento no recorte estrito |
| --- | --- |
| `comprovada` | Prova rastreável de divulgação da versão exata, com dia ou instante válido. Pode entrar no corte quando a data de referência e a disponibilidade respeitam o limite e o conteúdo recuperado possui hash próprio. |
| `aproximacao` | Estimativa fundamentada, indicada por evidência identificada e rastreável. Permanece fora do recorte estrito e sem `DT_DISPONIVEL` estrita. |
| `informada_nao_verificada` | Recebimento ou outra data sem confirmação de divulgação ou sem vínculo verificável à versão. |
| `ausente` | Nenhuma data conhecida. |
| `conflito` | Evidências comprovadas apontam para momentos incompatíveis, há declaração explícita de conflito com fonte rastreável ou a publicação da DFP precede sua própria referência. |

## Consulta documental

`avaliar_disponibilidade(documento)` classifica evidências fornecidas pelo pipeline ou pela curadoria. A função verifica os vínculos e metadados necessários. A validação dos bytes e a interpretação da prova pertencem às etapas de recuperação e curadoria.

`selecionar_as_of(documentos, corte)` aceita um `datetime` com fuso ou uma data que representa o início do dia em Brasília. A consulta examina os documentos comprovadamente divulgados até o corte e escolhe a maior versão admissível em cada referência. Empate na maior versão, identificador compartilhado por versões ou identidades incompatíveis e inversão demonstrada na ordem das publicações bloqueiam a referência. Se a versão mais recente cuja divulgação está comprovada carece de conteúdo identificado por hash, a referência fica indisponível. O resultado diferencia bloqueios de documentos selecionados.

`setores_as_of(selecao, referencia_dfp)` usa a classificação FCA mais recente disponível no corte e com referência no mesmo ano da DFP, até a referência contábil inclusive. O vínculo exige o mesmo par CVM e CNPJ. Uma FCA posterior ao corte ou a classificação cadastral corrente ficam fora do recorte. Um empate documental ou a falta de conteúdo na referência FCA mais recente comprovadamente pública bloqueia o vínculo.

## Referência estatística

`selecionar_pares_as_of(alvo, observacoes, selecao)` exige que o alvo e cada par apontem para os documentos DFP e FCA escolhidos no mesmo corte. As observações precisam pertencer ao rótulo FCA exato, ano, componente e escopo do alvo. Preservam-se o universo não financeiro, a exclusão de holdings individuais e a exclusão do alvo. Para o escopo individual, `consolidado_ausente_verificado` exige confirmação na DFP completa. Uma extração que só encontrou o individual deixa essa condição pendente. Componentes ausentes ou divergentes para o mesmo emissor ficam fora da referência. Os valores recebidos pela função precisam ter passado pelos controles contábeis do indicador. A medida de suporte reutiliza a regra `03b.1` de 30 pares e dois valores distintos. A saída registra a situação e os pares admitidos, sem calcular um score histórico. [Benchmark experimental](sprint-03b-resultados.md#benchmark)
