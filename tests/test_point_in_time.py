from dataclasses import replace
from datetime import date, datetime, timezone

import pytest

from quantdistress.data.point_in_time import (
    BRASILIA,
    DocumentoTemporal,
    EvidenciaTemporal,
    Identidade,
    StatusTemporal,
    ValorTemporal,
    avaliar_disponibilidade,
    selecionar_as_of,
    selecionar_pares_as_of,
    setores_as_of,
)


REFERENCIA = date(2021, 12, 31)
CORTE = date(2022, 4, 1)


def _emitente(numero):
    return Identidade(str(numero), f"{numero:014}")


def _prova(identificador, data, tipo=StatusTemporal.COMPROVADA, *, etiqueta="evidencia"):
    return EvidenciaTemporal(
        tipo, etiqueta, identificador, "https://exemplo.invalid/comunicado", "b" * 64, data,
    )


def _documento(
    emissor=1, *, formulario="DFP", referencia=REFERENCIA, versao=1, identificador=None,
    divulgado=date(2022, 3, 1), setor=None, escopos=("con", "ind"),
):
    identificador = identificador or f"{emissor}-{formulario}-{referencia}-{versao}"
    return DocumentoTemporal(
        _emitente(emissor), formulario, referencia, versao, identificador,
        dt_receb=date(2022, 2, 28), dt_coleta=datetime(2026, 12, 2, tzinfo=timezone.utc),
        sha256="a" * 64, evidencias=(_prova(identificador, divulgado),),
        setor=setor, escopos=frozenset(escopos) if formulario == "DFP" else frozenset(),
    )


def _fca(emissor=1, **kwargs):
    return _documento(formulario="FCA", emissor=emissor, **{
        "referencia": date(2021, 6, 1), "divulgado": date(2021, 6, 15),
        "setor": "Alimentos", **kwargs,
    })


def _componente(emissor, valor, **kwargs):
    return ValorTemporal(
        kwargs.get("dfp", _documento(emissor)), kwargs.get("fca", _fca(emissor)),
        kwargs.get("componente", "D1"), kwargs.get("escopo", "con"), valor,
    )


def _consultar_pares(alvo, pares, outros_documentos=()):
    documentos = [doc for obs in [alvo, *pares] for doc in (obs.dfp, obs.fca)]
    selecao = selecionar_as_of([*documentos, *outros_documentos], CORTE)
    return selecionar_pares_as_of(alvo, pares, selecao)


def test_publicacao_com_precisao_diaria_admite_apenas_no_dia_seguinte():
    doc = _documento()
    disp = avaliar_disponibilidade(doc)
    assert disp.status_temporal == StatusTemporal.COMPROVADA
    assert disp.dt_divulgacao == date(2022, 3, 1)
    assert disp.dt_disponivel == datetime(2022, 3, 2, 0, 0, tzinfo=BRASILIA)
    anterior = datetime(2022, 3, 2, 2, 59, 59, tzinfo=timezone.utc)
    limite = datetime(2022, 3, 2, 3, 0, tzinfo=timezone.utc)
    assert selecionar_as_of([doc], anterior).bloqueios[0].motivo == "posterior_ao_corte"
    assert selecionar_as_of([doc], limite).documentos == (doc,)


def test_hora_publica_comprovada_e_admitida_no_instante_e_corte_ingenuo_falha():
    hora = datetime(2022, 3, 1, 20, 17, tzinfo=timezone.utc)
    doc = _documento(divulgado=hora)
    assert selecionar_as_of([doc], hora).documentos == (doc,)
    assert avaliar_disponibilidade(doc).dt_disponivel.hour == 17
    with pytest.raises(ValueError, match="fuso horário"):
        selecionar_as_of([doc], datetime(2022, 3, 1, 17))


@pytest.mark.parametrize("caso, status", [
    ("recebimento", StatusTemporal.INFORMADA), ("sem_datas", StatusTemporal.AUSENTE),
    ("aproximacao", StatusTemporal.APROXIMACAO), ("prova_de_outro_doc", StatusTemporal.INFORMADA),
    ("prova_sem_hash", StatusTemporal.INFORMADA), ("hora_sem_fuso", StatusTemporal.INFORMADA),
])
def test_status_sem_prova_de_divulgacao_excluidos(caso, status):
    doc = _documento()
    prova = doc.evidencias[0]
    alternativas = {
        "recebimento": {"evidencias": ()}, "sem_datas": {"evidencias": (), "dt_receb": None},
        "aproximacao": {"evidencias": (replace(prova, tipo=StatusTemporal.APROXIMACAO),)},
        "prova_de_outro_doc": {"evidencias": (replace(prova, id_documento="outro"),)},
        "prova_sem_hash": {"evidencias": (replace(prova, sha256=""),)},
        "hora_sem_fuso": {"evidencias": (replace(prova, data=datetime(2022, 3, 1)),)},
    }
    doc = replace(doc, **alternativas[caso])
    disp = avaliar_disponibilidade(doc)
    assert disp.status_temporal == status
    assert disp.dt_disponivel is None and disp.dt_divulgacao is None
    assert not selecionar_as_of([doc], CORTE).documentos


def test_evidencias_de_datas_contraditorias_bloqueiam_o_documento():
    doc = _documento()
    extra = _prova(doc.id_documento, date(2022, 3, 25), etiqueta="outra_prova")
    doc = replace(doc, evidencias=(*doc.evidencias, extra))
    disp = avaliar_disponibilidade(doc)
    assert disp.status_temporal == StatusTemporal.CONFLITO
    assert disp.evidencia_temporal == ("evidencia", "outra_prova")
    assert selecionar_as_of([doc], CORTE).bloqueios[0].motivo == "conflito"


def test_divulgacao_dfp_anterior_ao_fim_do_exercicio_e_conflito():
    doc = _documento(divulgado=date(2021, 12, 30))
    assert avaliar_disponibilidade(doc).status_temporal == StatusTemporal.CONFLITO


def test_reapresentacao_nao_retroage_e_divulgacao_tardia_nao_usa_recebimento():
    v1 = _documento()
    v2 = _documento(versao=2, divulgado=date(2022, 8, 1))
    v3 = _documento(versao=3, divulgado=date(2023, 1, 15))
    documentos = [v3, v2, v1, v1]
    assert selecionar_as_of(documentos, CORTE).documentos == (v1,)
    assert selecionar_as_of(documentos, date(2022, 10, 1)).documentos == (v2,)
    assert selecionar_as_of(documentos, date(2023, 2, 1)).documentos == (v3,)
    assert selecionar_as_of([v2], CORTE).documentos == ()


def test_empate_da_ultima_versao_bloqueia_a_referencia_sem_fallback():
    v1 = _documento()
    v2a = _documento(versao=2, divulgado=date(2022, 3, 2), identificador="2a")
    v2b = _documento(versao=2, divulgado=date(2022, 3, 3), identificador="2b")
    resultado = selecionar_as_of([v1, v2a, v2b], CORTE)
    assert not resultado.documentos
    assert {item.motivo for item in resultado.bloqueios} == {"empate_documental"}


@pytest.mark.parametrize("motivo", ["conteudo_sem_hash", "id_documento_incompativel", "versoes_incompativeis"])
def test_ultima_versao_nao_e_trocada_por_conteudo_incompativel(motivo):
    v1 = _documento()
    if motivo == "conteudo_sem_hash":
        v2 = replace(_documento(versao=2, divulgado=date(2022, 3, 2)), sha256=None)
    elif motivo == "id_documento_incompativel":
        v2 = _documento(versao=2, divulgado=date(2022, 3, 2), identificador=v1.id_documento)
    else:
        v2 = _documento(versao=2, divulgado=date(2022, 2, 27))
    resultado = selecionar_as_of([v1, v2], CORTE)
    assert not resultado.documentos
    assert {item.motivo for item in resultado.bloqueios} == {motivo}


def test_diferenca_na_precisao_das_datas_nao_cria_conflito_de_ordem():
    v1 = _documento()
    v2 = _documento(versao=2, divulgado=datetime(2022, 3, 1, 20, 17, tzinfo=timezone.utc))
    assert selecionar_as_of([v1, v2], CORTE).documentos == (v2,)


def test_fca_respeita_referencia_dfp_corte_e_alteracoes_de_setor():
    antiga = _fca()
    nova = _fca(versao=2, divulgado=date(2022, 5, 1), setor="Energia Elétrica")
    proximo_exercicio = _fca(referencia=date(2022, 1, 1), divulgado=date(2022, 1, 5), setor="Educação")
    documentos = [antiga, nova, proximo_exercicio]
    abril = selecionar_as_of(documentos, CORTE)
    junho = selecionar_as_of(documentos, date(2022, 6, 1))
    assert setores_as_of(abril)[antiga.identidade] == proximo_exercicio
    assert setores_as_of(abril, REFERENCIA)[antiga.identidade] == antiga
    assert setores_as_of(junho, REFERENCIA)[antiga.identidade] == nova


@pytest.mark.parametrize("mudanca", ["cvm", "cnpj"])
def test_troca_de_identificador_nao_produz_vinculo_automatico(mudanca):
    dfp = _documento()
    identidade = replace(dfp.identidade, **{mudanca: getattr(_emitente(2), mudanca)})
    fca = replace(_fca(), identidade=identidade)
    selecao = selecionar_as_of([dfp, fca], CORTE)
    assert dfp.identidade not in setores_as_of(selecao, REFERENCIA)
    alvo = ValorTemporal(dfp, fca, "D1", "con", 1.0)
    assert selecionar_pares_as_of(alvo, (), selecao).situacao == "alvo_inadmissivel"


def test_emparelha_exclusivamente_alvo_e_pares_disponiveis_e_distintos():
    alvo = _componente(1, 1)
    pares = [_componente(i, i) for i in range(2, 32)]
    posterior = _componente(32, 90, dfp=_documento(32, divulgado=date(2022, 4, 2)))
    fca_posterior = _componente(33, 91, fca=_fca(33, divulgado=date(2022, 4, 2)))
    outro_setor = _componente(34, 92, fca=_fca(34, setor="Educação"))
    outro_escopo = _componente(
        35, 93, dfp=_documento(35, escopos=["ind"]), escopo="ind",
    )
    outro_ano = _componente(
        36, 94, dfp=_documento(36, referencia=date(2020, 12, 31)),
    )
    referencia = _consultar_pares(alvo, [
        alvo, *pares, posterior, fca_posterior, outro_setor, outro_escopo, outro_ano,
    ])
    assert referencia.situacao == "utilizavel"
    assert referencia.n_pares == 30 and referencia.pares == tuple(pares)
    assert _consultar_pares(alvo, [*pares[:-1], posterior]).situacao == "insuficiente"


def test_pares_rejeitam_versao_contabil_ou_fca_superada_no_corte():
    alvo = _componente(1, 1)
    antigo = _componente(2, 2)
    desatualizado = _componente(3, 3)
    atual = _documento(2, versao=2, divulgado=date(2022, 3, 10))
    nova_fca = _fca(3, versao=2, setor="Educação")
    assert _consultar_pares(alvo, [antigo, desatualizado], [atual, nova_fca]).n_pares == 0


def test_pares_sinalizam_referencia_constante_e_nao_contam_cadastro_duplo():
    alvo = _componente(1, 1)
    pares = [_componente(i, 0) for i in range(2, 32)]
    referencia = _consultar_pares(alvo, pares)
    assert (referencia.n_pares, referencia.situacao) == (30, "constante")
    duplicado = replace(pares[0], valor=42)
    referencia = _consultar_pares(alvo, [*pares, duplicado])
    assert (referencia.n_pares, referencia.situacao) == (29, "insuficiente")
    ambiguo = replace(pares[0].dfp, identidade=Identidade("2", _emitente(44).cnpj), id_documento="outro")
    ambiguo = replace(ambiguo, evidencias=(_prova("outro", date(2022, 3, 1)),))
    referencia = _consultar_pares(alvo, pares, [ambiguo])
    assert (referencia.n_pares, referencia.situacao) == (29, "insuficiente")


def test_pares_nao_usam_valor_ausente_nem_individual_com_consolidado():
    alvo = _componente(1, 1)
    ausente = _componente(2, None)
    assert _consultar_pares(alvo, [ausente]).n_pares == 0
    individual = _componente(1, 1, escopo="ind")
    assert _consultar_pares(individual, []).situacao == "alvo_inadmissivel"


def test_escopo_individual_exige_prova_positiva_da_ausencia_do_consolidado():
    dfp = _documento(1, escopos=("ind",))
    assert _consultar_pares(_componente(1, 1, dfp=dfp, escopo="ind"), []).situacao == "alvo_inadmissivel"
    verificado = replace(dfp, consolidado_ausente_verificado=True)
    assert _consultar_pares(_componente(1, 1, dfp=verificado, escopo="ind"), []).situacao == "insuficiente"
    with pytest.raises(ValueError, match="exclusivamente individual"):
        replace(_documento(1), consolidado_ausente_verificado=True)
