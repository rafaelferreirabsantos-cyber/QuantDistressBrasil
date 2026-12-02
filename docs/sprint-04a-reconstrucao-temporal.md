# Sprint 04A — Recuperação documental e reconciliação

ImpactUFSCar — Área de Pesquisa & Mercado.

## Inventário de fontes

| Fonte | Formato, acesso e uso efetivo |
| --- | --- |
| DFP CVM | Sete ZIPs de CSV anuais arquivados com hash, de 2019 a 2025. O índice traz chaves de versões e links por documento. Nas capturas, os fatos disponíveis correspondem às versões máximas. A captura anual atual pode diferir do arquivo arquivado. [CVM DFP](https://dados.cvm.gov.br/dataset/cia_aberta-doc-dfp) · [Hashes do recorte](historico-dfp.md#reprodução-da-captura) |
| FCA CVM | Sete ZIPs arquivados de 2019 a 2025. A seção geral fornece o setor cadastral e o índice contém metadados de versões. O setor usado para estratificar o piloto é descritivo. [CVM FCA](https://dados.cvm.gov.br/dataset/cia_aberta-doc-fca) |
| Empresas.NET | Consulta pública de formulários e links do próprio índice da CVM. Os documentos arquivados examinados incluem ZIP legado com tabelas internas e XML de demonstrações. A nota de download múltiplo descreve serviço distinto com cadastro. O piloto usou somente URLs públicas dos índices. [Consulta pública](https://www.rad.cvm.gov.br/enetconsulta/frmGerenciaPaginaFRE.aspx) · [Nota técnica](https://www.gov.br/cvm/pt-br/assuntos/regulados/consultas-por-participante/companhias/download-multiplo-de-documentos-periodicos-e-eventuais/nota-tecnica-sobre-o-download-multiplo-de-informacoes-sobre-companhias) |
| ITR CVM | Catálogo de formulários trimestrais, com arquivos CSV em ZIP. Revisado como fonte complementar. O piloto contábil permanece anual. [CVM ITR](https://dados.cvm.gov.br/dataset/cia_aberta-doc-itr) |
| IPE CVM | Índice CSV de documentos não estruturados, com categorias documentais e links. Os arquivos anuais de 2016 a 2026 foram lidos para a frente de eventos. Datas do índice são de entrega. [CVM IPE](https://dados.cvm.gov.br/dataset/cia_aberta-doc-ipe) |
| Cadastro de companhias abertas | CSV de situação cadastral consultado na Sprint 02. A captura atual auxilia a diligência de identidade e cancelamentos. Estados históricos exigem evidência datada própria. [CVM Cadastro](https://dados.cvm.gov.br/dataset/cia_aberta-cad) |

## Amostra e acesso observado

O inventário reproduziu as **1.094 chaves DFP anteriores sem fatos** da Sprint 02 e identificou **4.505 chaves de versões FCA anteriores sem a seção geral** nas capturas utilizadas. A amostragem determinística combina ano, formulário, setor FCA descritivo, versão e número de versões, evita repetir emissor dentro de cada estrato de seleção e alterna a ordem dos anos. As 91 seleções contêm 56 DFP anteriores sem fatos, 14 controles DFP de versão única, 7 reapresentações DFP com fatos, 7 FCA anteriores sem seção geral e 7 controles FCA. Os arquivos arquivados foram examinados como uma amostra adicional de conveniência.

Na execução de 2 de dezembro de 2026, houve **30 tentativas HTTP em 15 documentos**, com pelo menos duas seleções tentadas em cada ano de 2019 a 2025. O piloto parou após 15 documentos consecutivos sem conexão útil depois das retentativas. As 76 seleções restantes ficam marcadas como pendentes. O resultado depende do serviço e da rota de acesso observados. Documentos inacessíveis continuam no inventário.

O coletor preserva cache local identificável, valida URL e ID do índice, limita volume da resposta e frequência a uma abertura por 1,25 segundo ou mais, usa timeout e no máximo duas tentativas por documento, para após sinais de restrição e separa erro de rede, erro HTTP e payload inválido. A verificação lê a estrutura e confere o conteúdo. Os testes abrangem HTTP 200 com HTML inválido, bytes corrompidos, hash divergente e cache. Os parâmetros são convenções operacionais do piloto. Nenhuma credencial foi usada.

## O que pôde ser verificado

Nove respostas arquivadas de uma diligência anterior foram reexaminadas. Nenhum pacote completo foi observado. **Seis membros internos íntegros** permitiram verificar identidade, referência, versão e formulário. Quatro correspondem a versões DFP anteriores com fatos ausentes no ZIP anual. Dois correspondem à versão com fatos oficiais no ZIP. Dois arquivos careciam de documento contábil e um não permitiu validar a identidade. Hashes e situação de cada tentativa constam no manifesto. A data de modificação de um arquivo antigo fica identificada como metadado local, com data de coleta mantida ausente se não foi registrada.

O extrator lê as famílias BPA, BPP, DRE e DFC direta ou indireta quando identificáveis, incluindo contas centrais e datas correntes e comparativas. A chave de reconciliação separa família, escopo, período e código de conta. Comparações com a própria versão e com uma versão posterior saem identificadas separadamente. As verificações usam valores decimais e a escala declarada, com diferenças em reais e materialidade relativa ao valor inicial não nulo.

| Comparação | Resultados do piloto |
| --- | --- |
| Mesma versão, 2 documentos | 64 chaves conjuntas com coincidência em reais e 32 chaves extraídas sem correspondência no ZIP. |
| Versões diferentes, 4 documentos | 88 chaves conjuntas com coincidência, 22 diferenças em reais, 55 chaves sem correspondência no ZIP e 20 sem correspondência no membro extraído. |
| Controle de totais patrimoniais | 24 pares de totais BPA e BPP dentro da tolerância de uma unidade da maior escala do par. |

As 22 diferenças monetárias concentram-se no documento legado `92092`, versão 1 contra versão 2. A versão inicial traz escala unitária e a versão posterior, mil. Os valores numéricos em ambas as escalas são iguais nas 22 chaves. O padrão é compatível com mudança declarada de escala ou mapeamento do legado. A interpretação econômica dessas diferenças fica pendente de conferência independente. Nos pares comparáveis, o detector de alteração de rótulo não sinalizou divergência. As lacunas refletem também diferenças de escopo ou período, conteúdo incompleto e limitações de compatibilidade do extrator. Contagens por chave não representam documentos completos.

## Elegibilidade temporal e reprodução

O piloto identificou **zero versões DFP/FCA com divulgação pública comprovada**. O recebimento da CVM e a disponibilidade atual do link permanecem como evidências de natureza distinta. A cobertura por ano, formulário, setor descritivo e emissor está em `cobertura_temporal.csv`. As consultas as-of e a convenção de dia seguinte em Brasília estão no dicionário. [Dicionário de disponibilidade](sprint-04a-disponibilidade.md)

Com as capturas congeladas e o painel da Sprint 02 na raiz do projeto:

```powershell
uv run --locked python -m quantdistress.data.document_history
```

Use `--arquivo-preexistente` com os arquivos arquivados do piloto e `--saida` para outro diretório. A fonte de cada byte recuperado fica no cache ignorado em `data/raw/sprint04/documentos/`. As saídas publicadas em `outputs/sprint04/documentos/` incluem `resumo.json`, `manifesto_documentos.csv`, `lacunas_dfp.csv`, `reconciliacao_contas.csv` e `controles_patrimoniais.csv`. Para repetir os resultados observados, preserve também o cache original. Novas tentativas precisam ser tratadas como outra coleta.
