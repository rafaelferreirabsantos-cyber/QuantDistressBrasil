# Sprint 04B — Descoberta, curadoria e cobertura dos eventos

ImpactUFSCar — Área de Pesquisa & Mercado. Capturas coletadas em 2 de dezembro de 2026.

## Procedimento e fontes

A busca leu integralmente 11 índices anuais IPE de 2016 a 2026, incluindo períodos anteriores e posteriores ao painel contábil. O índice fornece nome empresarial, CVM, CNPJ, referência, categoria, assunto, protocolo, URL e data de entrega. Normalização de acentos e padrões combinam assunto, tipo, espécie e categoria. O classificador sinaliza hipótese, negação, terceiro, acompanhamento e retrospectiva. A triagem conserva dados de origem e nunca confirma a ocorrência pelo texto indexado. [Catálogo IPE](https://dados.cvm.gov.br/dataset/cia_aberta-doc-ipe) · [Arquivos anuais IPE](https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/IPE/DADOS/)

O piloto seleciona registros de interesse e controles sem usar scores. A curadoria assistida usa documentos oficiais do emissor, decisões e publicações de tribunais, atas públicas da CVM e metadados IPE. Links históricos de PDF apresentaram respostas interrompidas ou arquivos incompletos. Onde o conteúdo íntegro faltou, a classificação ficou pendente ou foi limitada ao papel do índice. O acesso público a alguns arquivos de RI via cliente automatizado também retornou HTTP 403. Essas páginas podem ser consultadas por seus próprios canais públicos. O piloto conserva a URL, data de aquisição, hash e localizador dos documentos coletados que sustentam confirmações. Referências complementares de divulgação vêm registradas à parte.

Nenhuma autenticação nem coleta automatizada em sistemas judiciais restritos foi usada. O piloto consultou publicações oficiais pontuais. A cobertura sistemática do CNJ e dos tribunais por identidade e processo fica em diligência. Só os metadados empresariais e localizadores necessários entram na curadoria versionada. PDFs e demais documentos originais permanecem locais.

## Casos e controles

- O RI da Americanas e os documentos do processo distinguem ajuizamento, processamento e concessão. O prospecto oficial identifica os dois números de estabelecimento da mesma companhia. O registro conserva o CNPJ declarado no documento e o CNPJ do índice. A integração usa o par exato e não transfere marcos de forma automática entre os dois pares históricos. [Cronologia do RI](https://ri.americanas.io/recuperacao-judicial/timeline/) · [Prospecto arquivado na CVM](https://sistemas.cvm.gov.br/dados/ofeanal/RJ-2022-03270/20220809_Prospecto%20Preliminar.pdf#page=273)
- O histórico da Oi documenta encerramento do episódio iniciado em 2016 e outro pedido em 2023. O material consultado permite separar os episódios. As datas públicas iniciais e o vínculo dos processos para esse conjunto continuam pendentes. A menção a tutela no exterior ficou ambígua. [Histórico da Oi](https://ri.oi.com.br/historico/) · [FAQ do encerramento](https://ri.oi.com.br/faq-saida-recuperacao-judicial/)
- O informe do TJSP confirma a conversão da recuperação da Saraiva em falência em 6 de outubro de 2023. O pedido de 2018 permanece candidato pela falta de vínculo temporal estrito da primeira divulgação. [Informe do TJSP](https://portal.tjsp.jus.br/Noticias/Noticia?codigoNoticia=95199)
- A ata da CVM confirma ajuizamento da AgroGalaxy em 2024 como fato retrospectivo. O relato de 2025 corrobora o ato mas não data a primeira divulgação de 2024. [Ata do Colegiado](https://conteudo.cvm.gov.br/decisoes/2025/20250826_R1.html)
- O pedido de agosto de 2026 do Grupo Casas Bahia está no arquivo público do RI e no fato relevante da CVM. A revisão do vínculo do processo está pendente. A informação posterior ao painel fica identificada. [Arquivo do RI](https://ri.grupocasasbahia.com.br/servicos-aos-investidores/central-de-downloads/) · [Fato relevante na CVM](https://www.rad.cvm.gov.br/ENETCONSULTA/frmDownloadDocumento.aspx?CodigoInstituicao=1&Tela=99&descTipo=IPE&numProtocolo=1558381&numSequencia=1083087&numVersao=1)
- Os controles incluem Chapter 11 no exterior, publicação de uma companhia sobre terceira, aviso mensal de companhia em recuperação e ratificação de pedido anterior. Uma decisão da CVM sobre convocação de assembleia da OSX contém a expressão de interesse, mas trata de objeto distinto. [Decisão da CVM sobre a assembleia](https://conteudo.cvm.gov.br/decisoes/2020/20201006_R1/20201006_D1940.html)

## Cobertura observada e fluxo de revisão

| Medida | Resultado |
| --- | ---: |
| Capturas anuais IPE processadas | 11 |
| Registros lidos no índice | 483.090 |
| Sugestões de triagem textual | 5.200 |
| Registros selecionados para a curadoria piloto | 31 |
| Códigos CVM distintos examinados | 17 |
| Pares CVM/CNPJ | 18 |
| Registros confirmados documentalmente | 15 |
| Candidatos à revisão | 8 |
| Ambíguos | 1 |
| Excluídos como evidência do evento proposto | 7 |
| Duplicatas definitivas e casos de evidência insuficiente marcados | 0 |
| Pedidos confirmados com episódio verificado e primeira divulgação no escopo consultado | 1 |

O último recebimento no índice foi 28 de novembro de 2026. A última divulgação comprovada na amostra curada foi 16 de agosto de 2026. A maior data do índice ou da amostra não define a data de acompanhamento por companhia. Essa cobertura contínua segue indeterminada no piloto. Ausência na busca não equivale a ausência de evento.

Todos os 31 registros ficam com revisão humana pendente, inclusive as confirmações documentais da curadoria assistida. A fila conserva hipóteses, ambiguidades e exclusões para revisão da Pesquisa & Mercado. Nenhuma medida de concordância foi estimada. Na revisão, documente os critérios usados, confirme separadamente processo e momento público, resolva atribuição em grupo e guarde divergências de revisores independentes.

## Reexecução

Na raiz do repositório, aponte para os ZIPs oficiais preservados e execute a curadoria versionada de metadados.

```powershell
$ipe = @(Get-ChildItem -LiteralPath data/raw/ipe/sprint04 -Filter 'ipe_cia_aberta_*.zip' -File | Sort-Object Name | ForEach-Object FullName)
uv run --locked python -m quantdistress.events.pilot04b --ipe @ipe
```

O manifesto em `outputs/sprint04/eventos/` valida os hashes das saídas. O inventário de cobertura identifica as capturas IPE e seus hashes. A pasta também contém `eventos.json`, `eventos.csv`, `fila_revisao.csv`, `descoberta_ipe.csv` e `cobertura_eventos.json`. Use `--saida` para outra execução. A versão do portal pode mudar entre coletas.
