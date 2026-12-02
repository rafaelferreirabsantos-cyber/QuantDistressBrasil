"""Testes offline de descoberta, curadoria e integridade da base de eventos."""

import csv
from io import StringIO
from zipfile import ZipFile

import pytest

from quantdistress.data._snapshot import gravar_json, ler_json
from quantdistress.events.discovery import CAMPOS_IPE, descoberta_ipe, triar_texto
from quantdistress.events.pilot04b import executar
from quantdistress.events.taxonomy import EVENTO_PRIMARIO, consolidar_evidencias


def _evento(**mudancas):
    return {
        "CD_CVM": "000111", "CNPJ_CIA": "12345678000199", "TIPO_EVENTO": EVENTO_PRIMARIO,
        "DT_OCORRENCIA": "2023-01-19", "DT_COLETA": "2026-12-02T13:00:00+00:00",
        "STATUS_CONFIRMACAO": "confirmado", "VINCULO_COMPANHIA": "direto",
        "STATUS_EPISODIO": "confirmado", "EPISODE_ID": "piloto-2023", "ID_PROCESSO": "0803087-20.2023.8.19.0001",
        "STATUS_PRIMEIRA_DIVULGACAO": "primeira_verificavel_no_escopo",
        "ESCOPO_PRIMEIRA_DIVULGACAO": "Arquivo público de fatos relevantes do emissor.",
        "EVIDENCIA_TEMPORAL": "comprovada", "DT_DIVULGACAO_PUBLICA": "2023-01-19",
        "EVIDENCIA_DIVULGACAO": "Ato datado e associado à publicação no arquivo do emissor.",
        "URL": "https://dados.cvm.gov.br/piloto-teste", "TIPO_FONTE": "cvm_ipe",
        "ID_DOCUMENTO": "doc-original", "SHA256": "a" * 64, "LOCALIZADOR_EVIDENCIA": "p. 1",
        "STATUS_REVISAO_HUMANA": "pendente", **mudancas,
    }


@pytest.mark.parametrize(("texto", "tag", "contexto"), [
    ("Não protocolou pedido de recuperação judicial", "pedido_rj", "possivel_negacao"),
    ("Hipótese de recuperação judicial", "recuperacao_judicial", "possivel_hipotese"),
    ("Atualização sobre o pedido de recuperação judicial de subsidiária", "pedido_rj", "possivel_terceiro"),
    ("Ratificação do pedido de recuperação judicial", "pedido_rj", "possivel_acompanhamento"),
    ("Histórico de Falência e alienação de bens", "falencia", "possivel_retrospectivo"),
])
def test_triagem_destaca_contexto_sem_confirmar_evento(texto, tag, contexto):
    tags, contextos = triar_texto(texto)
    assert tag in tags
    assert contexto in contextos


def _escrever_ipe(caminho):
    saida = StringIO()
    escritor = csv.DictWriter(saida, CAMPOS_IPE, delimiter=";")
    escritor.writeheader()
    escritor.writerow({
        "CNPJ_Companhia": "12.345.678/0001-99", "Codigo_CVM": "111", "Nome_Companhia": "Companhia Teste",
        "Categoria": "Fato Relevante", "Assunto": "Recuperação judicial", "Data_Entrega": "2023-01-19",
        "Protocolo_Entrega": "p1", "Link_Download": "https://dados.cvm.gov.br/teste",
    })
    escritor.writerow({"Assunto": "Eleição do Conselho de Administração", "Data_Entrega": "2023-02-01"})
    with ZipFile(caminho, "w") as arquivo:
        arquivo.writestr("ipe_cia_aberta_2023.csv", saida.getvalue().encode("latin-1"))


def test_descoberta_preserva_data_de_entrega_sem_criar_publicacao(tmp_path):
    arquivo = tmp_path / "ipe_cia_aberta_2023.zip"
    _escrever_ipe(arquivo)
    inventario, candidatos = descoberta_ipe(arquivo)
    assert inventario["registros"] == 2
    assert inventario["ultima_entrega"] == "2023-02-01"
    [candidato] = candidatos
    assert candidato["CD_CVM"] == "000111" and candidato["CNPJ_CIA"] == "12345678000199"
    assert candidato["DT_ENTREGA_IPE"] == "2023-01-19"
    assert "DT_DIVULGACAO_PUBLICA" not in candidato
    assert candidato["STATUS_CONFIRMACAO"] == "candidato_a_revisao"


@pytest.mark.parametrize("mudancas", [
    {"VINCULO_COMPANHIA": "terceiro"}, {"CD_CVM": None}, {"SHA256": "inválido"},
    {"TIPO_FONTE": "imprensa"}, {"DT_DIVULGACAO_PUBLICA": None},
    {"ID_PROCESSO": None}, {"ESCOPO_PRIMEIRA_DIVULGACAO": None},
])
def test_confirmacao_requer_identidade_evidencia_e_trilha(mudancas):
    with pytest.raises(ValueError):
        consolidar_evidencias([_evento(**mudancas)])


def test_pedido_deferimento_duplicata_e_outro_episodio_permanecem_distintos():
    original = _evento()
    mesmo_ato = _evento(
        ID_DOCUMENTO="doc-acompanhamento", STATUS_PRIMEIRA_DIVULGACAO="indeterminada",
        DT_DIVULGACAO_PUBLICA="2023-03-01",
    )
    deferimento = _evento(
        ID_DOCUMENTO="doc-deferimento", TIPO_EVENTO="deferimento_recuperacao_judicial",
        STATUS_PRIMEIRA_DIVULGACAO="indeterminada", DT_DECISAO="2023-01-19",
    )
    outro_episodio = _evento(
        ID_DOCUMENTO="outro-processo", ID_PROCESSO="0888087-21.2023.8.19.0001", EPISODE_ID="piloto-2023-2",
    )
    eventos = consolidar_evidencias([mesmo_ato, original, deferimento, outro_episodio])
    assert eventos == consolidar_evidencias([outro_episodio, deferimento, original, mesmo_ato])
    por_doc = {evento["ID_DOCUMENTO"]: evento for evento in eventos}
    assert por_doc["doc-acompanhamento"]["STATUS_CONFIRMACAO"] == "duplicado"
    assert por_doc["doc-acompanhamento"]["EVENT_ID_CANONICO"] == por_doc["doc-original"]["EVENT_ID"]
    assert all(por_doc[doc]["STATUS_CONFIRMACAO"] == "confirmado"
               for doc in ("doc-original", "doc-deferimento", "outro-processo"))


def test_candidato_e_episodio_provisorio_ficam_separados():
    candidato = _evento(
        ID_DOCUMENTO="candidato", STATUS_CONFIRMACAO="candidato_a_revisao",
        STATUS_PRIMEIRA_DIVULGACAO="indeterminada",
    )
    pendente = _evento(ID_DOCUMENTO="provisorio", STATUS_EPISODIO="provisorio", ID_PROCESSO=None)
    eventos = consolidar_evidencias([_evento(), candidato, pendente])
    assert all(evento["EVENT_ID_CANONICO"] is None for evento in eventos)


def test_publicacao_reproduzivel_e_fila_sem_revisao_inventada(tmp_path):
    base = tmp_path / "eventos.json"
    arquivo = tmp_path / "ipe_cia_aberta_2023.zip"
    gravar_json(base, {"eventos": [_evento()]})
    _escrever_ipe(arquivo)
    primeira = executar(base, [arquivo], tmp_path / "primeira")
    segunda = executar(base, [arquivo], tmp_path / "segunda")
    assert ler_json(primeira / "manifesto.json") == ler_json(segunda / "manifesto.json")
    assert "pendente" in (primeira / "fila_revisao.csv").read_text(encoding="utf-8")
    assert ler_json(primeira / "cobertura_eventos.json")["acompanhamento_por_emissor_comprovado_ate"] is None
