from decimal import Decimal
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from quantdistress.data.document_history import ANTERIOR, Documento, _url_publica, recuperar, selecionar_amostra
from quantdistress.data.historical_dfe import _comparar, _contas_online, _controles, avaliar_conteudo


URL = "http://www.rad.cvm.gov.br/ENETCONSULTA/frmDownloadDocumento.aspx?CodigoInstituicao=1&NumeroSequencialDocumento=123"
XML = b"""<XmlDemonstracoesFinanceiras>
  <DadosEmpresa><CodigoCvm>987</CodigoCvm><CnpjEmpresa>01234567000145</CnpjEmpresa></DadosEmpresa>
  <Documento><TipoDocumento>4</TipoDocumento><VersaoDocumento>1</VersaoDocumento></Documento>
  <DadosDFP><DataReferencia>31/12/2024</DataReferencia><Moeda>1</Moeda><EscalaMoeda>2</EscalaMoeda>
    <DtInicioUltimoExercicioSocial>01/01/2024</DtInicioUltimoExercicioSocial>
    <DtFimUltimoExercicioSocial>31/12/2024</DtFimUltimoExercicioSocial>
    <Formulario><DfIndividuais>
      <BalancoPatrimonialAtivo><Conta><CodigoConta>1</CodigoConta><UltimoExercicio>12.345,50</UltimoExercicio></Conta></BalancoPatrimonialAtivo>
      <BalancoPatrimonialPassivo><Conta><CodigoConta>2</CodigoConta><UltimoExercicio>12.345</UltimoExercicio></Conta></BalancoPatrimonialPassivo>
      <DemonstracaoFluxoCaixa><Conta><Metodo>Direto</Metodo><CodigoConta>6.01</CodigoConta><UltimoExercicio>11</UltimoExercicio></Conta></DemonstracaoFluxoCaixa>
    </DfIndividuais><DfConsolidadas>
      <DemonstracaoFluxoCaixa><Conta><Metodo>Indireto</Metodo><CodigoConta>6.01</CodigoConta><UltimoExercicio>-15</UltimoExercicio></Conta></DemonstracaoFluxoCaixa>
    </DfConsolidadas></Formulario>
  </DadosDFP>
</XmlDemonstracoesFinanceiras>"""


def _documento(ano=2024, tipo="DFP", id_doc="123"):
    return Documento(
        ano, tipo, "01234567000145", "000987", f"{ano}-12-31", 1,
        id_doc, URL, "2025-03-25", "Serviços médicos", 3, False, ANTERIOR, "a" * 64,
    )


def _arquivo(xml=XML):
    saida = BytesIO()
    with ZipFile(saida, "w", compression=ZIP_DEFLATED) as pacote:
        pacote.writestr("dfp.xml", xml)
        pacote.writestr("anexo.pdf", b"%PDF-1.7" + b"0" * 200)
    return saida.getvalue()


def test_validacao_separa_resposta_http_integridade_e_identidade():
    doc = _documento()
    dados = avaliar_conteudo(_arquivo(), doc, {"transporte": "completo", "http": 200})
    assert dados["recuperacao"] == "pacote_com_identidade"
    assert dados["identidade_verificada"] and dados["pacote_integro"]
    divergente = _arquivo(XML.replace(b"<VersaoDocumento>1", b"<VersaoDocumento>2"))
    assert avaliar_conteudo(divergente, doc, {"transporte": "completo"})["recuperacao"] == "identidade_divergente_ou_ambigua"
    imprevisto = avaliar_conteudo(b"<html>HTTP 200: acesso indisponivel</html>", doc, {"transporte": "completo", "http": 200})
    assert imprevisto["recuperacao"] == "resposta_sem_documento"


def test_arquivo_parcial_so_admite_membro_com_crc_valido():
    doc = _documento()
    inteiro = _arquivo()
    parcial = inteiro[:inteiro.rfind(b"PK\x03\x04") + 8]
    resultado = avaliar_conteudo(parcial, doc, {"transporte": "tempo_total_excedido"})
    assert resultado["identidade_verificada"] and not resultado["pacote_integro"]
    assert resultado["recuperacao"] == "membro_integro"
    assert avaliar_conteudo(parcial, doc, {"transporte": "completo"})["recuperacao"] == "pacote_invalido"
    adulterado = parcial[:80] + bytes([parcial[80] ^ 0x01]) + parcial[81:]
    assert not avaliar_conteudo(adulterado, doc, {"transporte": "tempo_total_excedido"}).get("identidade_verificada")


@pytest.mark.parametrize("url", [
    URL.replace("gov.br", "gov.br.example.com"),
    URL + "&NumeroSequencialDocumento=124",
    URL.replace("Documento=123", "Documento=124"),
    URL + "#outro",
])
def test_url_exige_link_cvm_exato_do_indice(url):
    with pytest.raises(ValueError, match="LINK_DOC"):
        _url_publica(url, "123")


def test_cache_idempotente_divergencia_e_retentar_rede(tmp_path):
    chamadas = []
    corpo = _arquivo()

    def transferir(url):
        chamadas.append(url)
        if len(chamadas) == 1:
            return b"", {"transporte": "erro_de_rede", "http": None, "DT_COLETA": "2026-12-02T00:00:00Z"}
        return corpo, {"transporte": "completo", "http": 200, "DT_COLETA": "2026-12-02T00:01:00Z"}

    doc = _documento()
    primeira = recuperar(doc, tmp_path, transferir, lambda: None)
    assert primeira["identidade_verificada"]
    assert len(primeira["tentativas"]) == 2
    assert primeira == recuperar(doc, tmp_path, transferir, lambda: None)
    assert chamadas == ["https" + URL[4:]] * 2
    next(tmp_path.glob("*/resposta.bin")).write_bytes(b"bytes alterados")
    with pytest.raises(ValueError, match="Cache documental divergente"):
        recuperar(doc, tmp_path, transferir, lambda: None)


def test_extracao_mantem_escalas_metodos_periodos_e_escopos():
    contas = _contas_online(XML)
    assert len(contas) == 4
    ativo = next(conta for conta in contas if conta.codigo == "1")
    assert ativo.valor == Decimal("12345.50") and ativo.escala == 1000
    assert ativo.inicio == "" and ativo.fim == "2024-12-31"
    assert {(conta.familia, conta.escopo, conta.inicio) for conta in contas if conta.codigo == "6.01"} == {
        ("DFC_MD", "ind", "2024-01-01"), ("DFC_MI", "con", "2024-01-01"),
    }
    assert _controles(contas, "123")[0]["status"] == "dentro_da_tolerancia"
    doc = {"ID_DOC": "123", "VERSAO": 1}
    comparacao = _comparar(contas, contas, doc, 2)
    assert all(linha["tipo_comparacao"] == "entre_versoes" for linha in comparacao)
    assert all(linha["status"] == "concordante" for linha in comparacao)


def test_falha_na_extracao_de_escala_nao_mapeada():
    with pytest.raises(ValueError, match="escala XML"):
        _contas_online(XML.replace(b"<EscalaMoeda>2", b"<EscalaMoeda>9"))


def test_amostragem_documental_deterministica_e_anual():
    docs = [_documento(ano, tipo, str(ano) + tipo) for ano in range(2021, 2025) for tipo in ("DFP", "FCA")]
    ordem = selecionar_amostra(docs)
    assert ordem == selecionar_amostra(list(reversed(docs)))
    assert {doc.ano for doc in ordem} == {2021, 2022, 2023, 2024}
    assert {doc.formulario for doc in ordem} == {"DFP", "FCA"}
