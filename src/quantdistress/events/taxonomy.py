"""Taxonomia, evidência e deduplicação conservadora dos eventos da Sprint 04."""

import hashlib
import json
import re
from datetime import date, datetime
from urllib.parse import urlsplit

EVENTO_PRIMARIO = "pedido_recuperacao_judicial"
JURIDICOS = frozenset({
    EVENTO_PRIMARIO, "deferimento_recuperacao_judicial", "apresentacao_plano_recuperacao",
    "aprovacao_plano_recuperacao", "concessao_recuperacao_judicial", "encerramento_recuperacao_judicial",
    "recuperacao_extrajudicial", "pedido_falencia", "decretacao_falencia", "conversao_recuperacao_em_falencia",
})
FINANCEIROS = frozenset({
    "inadimplencia_financeira", "descumprimento_covenant", "renegociacao_divida", "reestruturacao_divida",
    "standstill", "alongamento_material_passivos", "conversao_divida_participacao",
    "capitalizacao_reestruturacao", "venda_ativos_desalavancagem",
})
COMPLEMENTARES = frozenset({"reestruturacao_juridica_exterior", "mencao_sem_novo_evento", "evento_indeterminado"})
STATUS = frozenset({"confirmado", "candidato_a_revisao", "ambiguo", "excluido", "duplicado", "evidencia_insuficiente"})
FONTES_PRIMARIAS = frozenset({"cvm_ipe", "ri_emissor", "tribunal", "cnj", "cvm_decisao"})
PRIMEIRA_NO_ESCOPO = "primeira_verificavel_no_escopo"
NUMERO_CNJ = re.compile(r"[0-9]{7}-[0-9]{2}\.[0-9]{4}\.[0-9]\.[0-9]{2}\.[0-9]{4}")
DATAS = (
    "DT_OCORRENCIA", "DT_PROTOCOLO", "DT_DECISAO", "DT_DIVULGACAO_PUBLICA", "DT_DOCUMENTO", "DT_ENTREGA_IPE",
)


def dominio_evento(tipo: str) -> str:
    if tipo in JURIDICOS:
        return "juridico"
    if tipo in FINANCEIROS:
        return "financeiro"
    if tipo in COMPLEMENTARES:
        return "complementar"
    raise ValueError(f"Tipo de evento desconhecido: {tipo}")


def validar_evento(evento: dict) -> None:
    """Uma classificação confirmada exige evidência primária e atribuição direta."""
    tipo = evento["TIPO_EVENTO"]
    dominio_evento(tipo)
    status = evento["STATUS_CONFIRMACAO"]
    if status not in STATUS or evento["VINCULO_COMPANHIA"] not in {"direto", "terceiro", "ambiguo"}:
        raise ValueError("Status ou vínculo empresarial inválido.")
    if evento["STATUS_EPISODIO"] not in {"confirmado", "provisorio", "indeterminado"}:
        raise ValueError("Status de episódio inválido.")
    if evento.get("STATUS_REVISAO_HUMANA") not in {"pendente", "em_revisao", "concluida"}:
        raise ValueError("Status de revisão humana inválido.")
    if evento["STATUS_PRIMEIRA_DIVULGACAO"] not in {"indeterminada", PRIMEIRA_NO_ESCOPO}:
        raise ValueError("Status da primeira divulgação inválido.")
    if evento["EVIDENCIA_TEMPORAL"] not in {"comprovada", "data_informada", "ausente", "conflito"}:
        raise ValueError("Classe de evidência temporal inválida.")
    for campo in DATAS:
        if evento.get(campo):
            data = date.fromisoformat(evento[campo])
            if evento[campo] != data.isoformat():
                raise ValueError(f"Data não canônica em {campo}.")
    coleta = datetime.fromisoformat(evento["DT_COLETA"])
    if coleta.utcoffset() is None:
        raise ValueError("A coleta precisa de fuso horário.")
    data_publica = evento.get("DT_DIVULGACAO_PUBLICA")
    if bool(data_publica) != (evento["EVIDENCIA_TEMPORAL"] == "comprovada"):
        raise ValueError("Data pública e evidência temporal comprovada são obrigatórias em conjunto.")
    if data_publica and (not evento.get("EVIDENCIA_DIVULGACAO") or date.fromisoformat(data_publica) > coleta.date()):
        raise ValueError("A data pública requer uma evidência identificável e anterior à coleta.")
    if evento["STATUS_PRIMEIRA_DIVULGACAO"] == PRIMEIRA_NO_ESCOPO:
        if not (data_publica and evento.get("ESCOPO_PRIMEIRA_DIVULGACAO") and tipo == EVENTO_PRIMARIO
                and status in {"confirmado", "duplicado"}):
            raise ValueError("A primeira divulgação requer pedido confirmado e escopo de busca identificado.")
    if evento["STATUS_EPISODIO"] == "confirmado":
        if not evento.get("EPISODE_ID") or not NUMERO_CNJ.fullmatch(evento.get("ID_PROCESSO") or ""):
            raise ValueError("Episódio confirmado requer número de processo CNJ e identificador próprio.")
    if status == "confirmado":
        _validar_confirmacao(evento)


def _validar_confirmacao(evento: dict) -> None:
    identidade = (
        re.fullmatch(r"[0-9]{6}", evento.get("CD_CVM") or ""),
        re.fullmatch(r"[0-9]{14}", evento.get("CNPJ_CIA") or ""),
    )
    url = urlsplit(evento.get("URL") or "")
    if not (
        all(identidade) and evento["VINCULO_COMPANHIA"] == "direto"
        and evento.get("TIPO_FONTE") in FONTES_PRIMARIAS
        and evento.get("ID_DOCUMENTO") and evento.get("LOCALIZADOR_EVIDENCIA")
        and re.fullmatch(r"[0-9a-f]{64}", evento.get("SHA256") or "")
        and url.scheme == "https" and url.hostname and not url.username and not url.password
    ):
        raise ValueError("Evento confirmado requer identidade direta e fonte primária com URL, ID, SHA-256 e localização.")
    if evento["TIPO_EVENTO"] not in JURIDICOS | FINANCEIROS:
        raise ValueError("Uma menção complementar não constitui evento confirmado.")


def _chave_emissor_evento(evento: dict) -> tuple | None:
    if (
        evento["STATUS_CONFIRMACAO"] != "confirmado" or evento["STATUS_EPISODIO"] != "confirmado"
        or not evento.get("DT_OCORRENCIA")
    ):
        return None
    return tuple(evento[campo] for campo in (
        "CD_CVM", "CNPJ_CIA", "ID_PROCESSO", "EPISODE_ID", "TIPO_EVENTO", "DT_OCORRENCIA",
    ))


def consolidar_evidencias(eventos: list[dict]) -> list[dict]:
    """Marca somente duplicatas definitivas e preserva todos os documentos."""
    saida = []
    grupos = {}
    ids = set()
    for original in eventos:
        evento = dict(original)
        validar_evento(evento)
        campos_id = ("CD_CVM", "CNPJ_CIA", "TIPO_EVENTO", "ID_DOCUMENTO", "ID_PROCESSO", "DT_OCORRENCIA")
        identidade = json.dumps([evento.get(campo) for campo in campos_id], ensure_ascii=False).encode("utf-8")
        event_id = "ev-" + hashlib.sha256(identidade).hexdigest()[:24]
        if event_id in ids:
            raise ValueError(f"Evidência repetida com a mesma identificação documental: {event_id}")
        ids.add(event_id)
        evento.update(
            EVENT_ID=event_id, EVENT_ID_CANONICO=None, DOMINIO_EVENTO=dominio_evento(evento["TIPO_EVENTO"]),
            STATUS_CONFIRMACAO_ORIGINAL=evento["STATUS_CONFIRMACAO"],
        )
        saida.append(evento)
        chave = _chave_emissor_evento(evento)
        if chave:
            grupos.setdefault(chave, []).append(evento)
    for grupo in grupos.values():
        ordenado = sorted(grupo, key=lambda item: (
            item["STATUS_PRIMEIRA_DIVULGACAO"] != PRIMEIRA_NO_ESCOPO,
            item.get("DT_DIVULGACAO_PUBLICA") or "9999-12-31",
            item["EVENT_ID"],
        ))
        canonico = ordenado[0]["EVENT_ID"]
        for duplicado in ordenado[1:]:
            duplicado.update(STATUS_CONFIRMACAO="duplicado", EVENT_ID_CANONICO=canonico)
    return sorted(saida, key=lambda item: (item.get("DT_DOCUMENTO") or "9999-12-31", item["EVENT_ID"]))
