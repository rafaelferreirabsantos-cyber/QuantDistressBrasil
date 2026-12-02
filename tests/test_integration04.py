from dataclasses import replace
from datetime import date

import pytest

from quantdistress.data.point_in_time import Identidade
from quantdistress.evaluation.integration04 import (
    CONVERSAO,
    ENCERRAMENTO,
    PEDIDO,
    Acompanhamento,
    Marco,
    avaliar_ocorrencia,
    estado_no_corte,
    marcos_confirmados,
)


ALVO = Identidade("1", "00000000000191")
TERCEIRO = Identidade("2", "11222333000181")
CORTE = date(2022, 6, 30)
INICIO = date(2017, 1, 1)
FIM = date(2023, 6, 30)
HISTORICO = Acompanhamento(ALVO, INICIO, date(2022, 6, 29), "fonte-previa", True)
DIGEST = "a" * 64


def marco(evento, dia, tipo=PEDIDO, episodio="ep-1", identidade=ALVO, primeira=True):
    return Marco(identidade, evento, episodio, tipo, dia, "fato-" + evento, "https://dados.cvm.gov.br/", DIGEST, primeira)


def estado(eventos=(), historico=HISTORICO):
    return estado_no_corte(ALVO, CORTE, eventos, inicio_historico_exigido=INICIO, cobertura_previa=historico)


def cobertura(fim=FIM, *, continuo=True, motivo="fim_administrativo"):
    return Acompanhamento(ALVO, CORTE, fim, "fonte-seguimento", continuo, motivo)


def test_risco_no_corte_independe_de_eventos_futuros_e_outras_identidades():
    futuro = marco("futuro", date(2022, 8, 5))
    alheio = marco("alheio", date(2018, 5, 1), identidade=TERCEIRO)
    assert estado() == estado([futuro, alheio])
    assert estado().situacao == "sem_recuperacao_identificada"
    assert estado(historico=None).situacao == "historico_insuficiente"
    pendente = estado_no_corte(
        ALVO, CORTE, [], inicio_historico_exigido=INICIO, cobertura_previa=HISTORICO,
        revisao_pendente_no_historico=True,
    )
    assert pendente.situacao == "historico_insuficiente"
    with pytest.raises(ValueError, match="outra identidade"):
        estado(historico=replace(HISTORICO, identidade=TERCEIRO))


def test_pedido_standalone_difere_de_estado_ativo_e_multiplos_episodios():
    pedido = marco("pedido1", date(2018, 4, 22))
    abertura = marco("deferimento", date(2018, 5, 15), "deferimento_recuperacao_judicial")
    encerrou = marco("encerramento", date(2020, 5, 10), ENCERRAMENTO)
    segundo = marco("episodio2", date(2022, 1, 22), "concessao_recuperacao_judicial", "ep-2")
    assert estado([pedido]).situacao == "episodio_anterior_indeterminado"
    assert estado([pedido, abertura]).situacao == "ja_em_recuperacao"
    assert estado([encerrou, pedido, abertura]).situacao == "recuperacao_anterior_encerrada"
    multiplo = estado([encerrou, segundo, pedido, abertura])
    assert multiplo.multiplo and multiplo.situacao == "ja_em_recuperacao"
    assert avaliar_ocorrencia(multiplo, []).situacao == "ja_em_recuperacao"
    falencia = marco("falencia", date(2022, 6, 8), CONVERSAO, "ep-2")
    assert estado([pedido, abertura, encerrou, segundo, falencia]).situacao == "falencia_anterior_identificada"


@pytest.mark.parametrize(("dia", "esperado"), [
    (date(2022, 6, 30), "evento_no_dia_do_corte"),
    (date(2022, 7, 1), "evento_dentro_horizonte"),
    (date(2023, 6, 30), "evento_dentro_horizonte"),
    (date(2023, 7, 1), "evento_fora_horizonte"),
])
def test_limites_do_horizonte(dia, esperado):
    pedido = marco("pedido", dia)
    r = avaliar_ocorrencia(estado(), [pedido], acompanhamento=cobertura())
    assert r.situacao == esperado
    assert r.data_evento == dia


def test_ausencia_depende_de_seguimento_continuo_e_sem_diligencia_aberta():
    assert avaliar_ocorrencia(estado(), []).situacao == "acompanhamento_insuficiente"
    assert avaliar_ocorrencia(estado(), [], acompanhamento=cobertura(continuo=False)).situacao == "acompanhamento_insuficiente"
    assert avaliar_ocorrencia(estado(), [], acompanhamento=cobertura()).situacao == "ausencia_observada_com_acompanhamento_suficiente"
    assert avaliar_ocorrencia(
        estado(), [], acompanhamento=cobertura(), revisao_pendente_no_horizonte=True,
    ).situacao == "ordem_ou_evento_indeterminado"


def test_censura_prevalece_sobre_pedido_documentado_apos_perda_do_seguimento():
    acompanhamento = cobertura(date(2022, 10, 1), motivo="perda_acompanhamento")
    depois = marco("depois", date(2022, 11, 1))
    antes = marco("antes", date(2022, 9, 1))
    assert avaliar_ocorrencia(estado(), [depois], acompanhamento=acompanhamento).situacao == "censura"
    assert avaliar_ocorrencia(estado(), [antes], acompanhamento=acompanhamento).situacao == "evento_dentro_horizonte"
    assert avaliar_ocorrencia(estado(), [], acompanhamento=acompanhamento).acompanhamento_ate == date(2022, 10, 1)


def test_competicao_de_eventos_e_empate_preservam_ordem_documental():
    dia = date(2022, 10, 1)
    pedido = marco("pedido", dia)
    falencia = marco("falencia", dia, "decretacao_falencia")
    assert avaliar_ocorrencia(estado(), [pedido, falencia]).situacao == "ordem_ou_evento_indeterminado"
    falencia = replace(falencia, divulgacao=date(2022, 9, 30))
    assert avaliar_ocorrencia(estado(), [pedido, falencia]).situacao == "evento_concorrente"
    assert avaliar_ocorrencia(estado(), [replace(pedido, primeira_verificavel=False)]).situacao == "ordem_ou_evento_indeterminado"
    assert avaliar_ocorrencia(estado(), [replace(pedido, episodio=None)]).situacao == "ordem_ou_evento_indeterminado"


def registro(**alteracoes):
    return {
        "CD_CVM": "1", "CNPJ_CIA": "00000000000191", "EVENT_ID": "evento",
        "TIPO_EVENTO": PEDIDO, "DT_DIVULGACAO_PUBLICA": "2022-07-01",
        "ID_DOCUMENTO": "fato-relevante", "SHA256": DIGEST, "URL": "https://dados.cvm.gov.br/",
        "EPISODE_ID": "ep-1", "STATUS_CONFIRMACAO": "confirmado", "VINCULO_COMPANHIA": "direto",
        "EVIDENCIA_TEMPORAL": "comprovada", "STATUS_EPISODIO": "confirmado",
        "STATUS_PRIMEIRA_DIVULGACAO": "primeira_verificavel_no_escopo",
        "ESCOPO_PRIMEIRA_DIVULGACAO": "arquivo RI e CVM, 2016 a 2026",
        **alteracoes,
    }


@pytest.mark.parametrize("alteracoes", [
    {"STATUS_CONFIRMACAO": "candidato_a_revisao"}, {"VINCULO_COMPANHIA": "terceiro"},
    {"EVIDENCIA_TEMPORAL": "informada"}, {"EVENT_ID_CANONICO": "original"},
    {"SHA256": ""}, {"DT_DIVULGACAO_PUBLICA": ""}, {"TIPO_EVENTO": "renegociacao_divida"},
])
def test_adaptador_exclui_candidatos_terceiros_duplicatas_e_fonte_sem_prova(alteracoes):
    assert marcos_confirmados([registro(**alteracoes)]) == ()


def test_adaptador_conserva_proveniencia_e_e_independente_da_ordem():
    a = registro()
    b = registro(EVENT_ID="b", DT_DIVULGACAO_PUBLICA="2022-09-02", STATUS_EPISODIO="provisorio")
    lidos = marcos_confirmados([b, a, a])
    assert lidos == marcos_confirmados([a, b])
    assert lidos[0].identidade == ALVO and lidos[0].episodio == "ep-1"
    assert lidos[0].primeira_verificavel and lidos[0].sha256 == DIGEST
    assert lidos[1].episodio is None
    with pytest.raises(ValueError, match="conflitantes"):
        marcos_confirmados([a, registro(SHA256="f" * 64)])
