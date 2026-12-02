import csv

import pytest

from quantdistress.data._snapshot import gravar_json, ler_json, sha256
from quantdistress.evaluation.audit04 import auditar


@pytest.fixture
def pilotos(tmp_path):
    pasta = tmp_path / "documentos"
    pasta.mkdir()
    documentos = pasta / "manifesto_documentos.csv"
    doc = {
        "ano": 2020, "formulario": "DFP", "CD_CVM": "000111", "CNPJ_CIA": "12345678000199",
        "DT_REFER": "2020-12-31", "VERSAO": 1, "ID_DOC": "documento", "DT_RECEB": "2021-03-02",
        "STATUS_TEMPORAL": "informada_nao_verificada", "DT_DIVULGACAO": "", "DT_DISPONIVEL": "",
        "EVIDENCIA_TEMPORAL": "", "identidade_verificada": True, "sha256_membro": "a" * 64,
    }
    with documentos.open("w", encoding="utf-8-sig", newline="") as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=tuple(doc))
        escritor.writeheader()
        escritor.writerow(doc)
    gravar_json(pasta / "resumo.json", {"sha256_saidas": {documentos.name: sha256(documentos)}})
    pasta = tmp_path / "eventos"
    pasta.mkdir()
    eventos = pasta / "eventos.json"
    gravar_json(eventos, {"eventos": []})
    gravar_json(pasta / "manifesto.json", {"sha256_saidas": {eventos.name: sha256(eventos)}})
    return documentos, eventos


def test_integracao_reproduz_diagnosticos_sem_promover_datas_de_recebimento(pilotos, tmp_path):
    a = auditar(*pilotos, tmp_path / "a")
    b = auditar(*pilotos, tmp_path / "b")
    assert ler_json(a / "manifesto.json") == ler_json(b / "manifesto.json")
    resumo = ler_json(a / "resumo.json")
    assert resumo["documentos_por_status_temporal"] == {"informada_nao_verificada": 1}
    assert set(resumo["identidades_dfp_fca_as_of_por_corte"].values()) == {0}
    assert resumo["scores_historicos_gerados"] == resumo["rotulos_binarios_gerados"] == 0
    with (a / "cobertura_cortes.csv").open(encoding="utf-8-sig", newline="") as arquivo:
        recortes = list(csv.DictReader(arquivo))
    assert len(recortes) == 7
    assert next(r for r in recortes if r["ANO_EXERCICIO"] == "2020")["N_DFP_AMOSTRADOS"] == "1"


def test_hash_divergente_bloqueia_a_publicacao(pilotos, tmp_path):
    documentos, eventos = pilotos
    gravar_json(eventos, {"eventos": [], "alterado": True})
    saida = tmp_path / "a"
    with pytest.raises(ValueError, match="SHA-256 divergente"):
        auditar(documentos, eventos, saida)
    assert not saida.exists()
