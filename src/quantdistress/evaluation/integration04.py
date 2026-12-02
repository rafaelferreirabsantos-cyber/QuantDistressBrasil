"""Protocolo experimental de população em risco, seguimento e eventos por corte."""

from calendar import monthrange
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from re import fullmatch
from urllib.parse import urlsplit

from quantdistress.data.point_in_time import (
    DocumentoTemporal,
    Identidade,
    ReferenciaTemporal,
    SelecaoAsOf,
    ValorTemporal,
    selecionar_as_of,
    selecionar_pares_as_of,
)


PEDIDO = "pedido_recuperacao_judicial"
ABERTURA = {
    "deferimento_recuperacao_judicial", "apresentacao_plano_recuperacao",
    "aprovacao_plano_recuperacao", "concessao_recuperacao_judicial",
}
ENCERRAMENTO = "encerramento_recuperacao_judicial"
CONVERSAO = "conversao_recuperacao_em_falencia"
CONCORRENTES = {"decretacao_falencia", CONVERSAO}
TIPOS_NO_PROTOCOLO = {PEDIDO, ENCERRAMENTO, *ABERTURA, *CONCORRENTES}


@dataclass(frozen=True)
class InsumosNoCorte:
    selecao: SelecaoAsOf
    referencias: tuple[tuple[ValorTemporal, ReferenciaTemporal], ...]


def congelar_insumos(
    documentos: Iterable[DocumentoTemporal], valores: Iterable[ValorTemporal], corte: date,
) -> InsumosNoCorte:
    """Valida insumos contábeis pré-extraídos e congela a referência de cada alvo."""
    selecao = selecionar_as_of(documentos, corte)
    valores = tuple(dict.fromkeys(valores))
    return InsumosNoCorte(
        selecao, tuple((alvo, selecionar_pares_as_of(alvo, valores, selecao)) for alvo in valores),
    )


@dataclass(frozen=True)
class Marco:
    """Evento diretamente atribuível, com data pública e documento verificados."""

    identidade: Identidade
    evento: str
    episodio: str | None
    tipo: str
    divulgacao: date
    documento: str
    url: str
    sha256: str
    primeira_verificavel: bool = False


def marcos_confirmados(registros: Iterable[Mapping]) -> tuple[Marco, ...]:
    """Adapta a base curada ao protocolo. Uma confirmação incompleta fica na fila."""
    marcos = {}
    for item in registros:
        if (
            item.get("STATUS_CONFIRMACAO") != "confirmado"
            or item.get("VINCULO_COMPANHIA") != "direto"
            or item.get("EVIDENCIA_TEMPORAL") != "comprovada"
            or item.get("TIPO_EVENTO") not in TIPOS_NO_PROTOCOLO
            or item.get("EVENT_ID_CANONICO")
        ):
            continue
        campos = ("CD_CVM", "CNPJ_CIA", "EVENT_ID", "DT_DIVULGACAO_PUBLICA", "ID_DOCUMENTO", "URL", "SHA256")
        if not all(item.get(campo) for campo in campos):
            continue
        url = urlsplit(item["URL"])
        if url.scheme != "https" or not url.hostname or not fullmatch(r"[0-9a-f]{64}", item["SHA256"]):
            continue
        episodio = item.get("EPISODE_ID") if item.get("STATUS_EPISODIO") == "confirmado" else None
        marco = Marco(
            identidade=Identidade(str(item["CD_CVM"]), str(item["CNPJ_CIA"])),
            evento=item["EVENT_ID"],
            episodio=episodio,
            tipo=item["TIPO_EVENTO"],
            divulgacao=date.fromisoformat(item["DT_DIVULGACAO_PUBLICA"]),
            documento=item["ID_DOCUMENTO"],
            url=item["URL"],
            sha256=item["SHA256"],
            primeira_verificavel=bool(
                item.get("STATUS_PRIMEIRA_DIVULGACAO") == "primeira_verificavel_no_escopo"
                and item.get("ESCOPO_PRIMEIRA_DIVULGACAO")
            ),
        )
        if marcos.setdefault(marco.evento, marco) != marco:
            raise ValueError(f"Evidências conflitantes para o mesmo evento: {marco.evento}")
    return tuple(sorted(marcos.values(), key=lambda m: (m.divulgacao, m.evento)))


@dataclass(frozen=True)
class Acompanhamento:
    """Intervalo efetivamente verificado para uma identidade e um escopo de busca."""

    identidade: Identidade
    inicio: date
    fim: date
    evidencia: str
    continuo: bool
    motivo_fim: str = "fim_administrativo"

    def __post_init__(self):
        motivos = {"fim_administrativo", "perda_acompanhamento", "fim_pre_especificado"}
        if self.fim < self.inicio or not self.evidencia.strip() or self.motivo_fim not in motivos:
            raise ValueError("Intervalo, evidência ou motivo de fim de acompanhamento inválido.")

    def cobre(self, inicio: date, fim: date) -> bool:
        return self.continuo and self.inicio <= inicio <= fim <= self.fim


@dataclass(frozen=True)
class EstadoNoCorte:
    identidade: Identidade
    corte: date
    situacao: str
    episodios_anteriores: tuple[str, ...]
    eventos_anteriores: tuple[str, ...]
    historico_verificado: bool
    inicio_historico_exigido: date

    @property
    def multiplo(self) -> bool:
        return len(self.episodios_anteriores) > 1


def estado_no_corte(
    identidade: Identidade, corte: date, eventos: Iterable[Marco], *,
    inicio_historico_exigido: date, cobertura_previa: Acompanhamento | None = None,
    revisao_pendente_no_historico: bool = False,
) -> EstadoNoCorte:
    """Usa somente divulgações anteriores ao dia de corte para caracterizar o estado."""
    if inicio_historico_exigido > corte:
        raise ValueError("Início do histórico posterior ao corte.")
    if cobertura_previa is not None and cobertura_previa.identidade != identidade:
        raise ValueError("A cobertura histórica pertence a outra identidade.")
    anteriores = sorted(
        (m for m in eventos if m.identidade == identidade and m.divulgacao < corte),
        key=lambda m: (m.divulgacao, m.evento),
    )
    ultimo_dia = corte - timedelta(days=1)
    historico_verificado = bool(
        cobertura_previa and cobertura_previa.cobre(inicio_historico_exigido, ultimo_dia)
        and not revisao_pendente_no_historico
    )
    episodios = {}
    for marco in anteriores:
        if marco.episodio:
            episodios.setdefault(marco.episodio, []).append(marco)
    ativos = set()
    indeterminados = set()
    for episodio, marcos in episodios.items():
        ultimos = {m.tipo for m in marcos if m.divulgacao == marcos[-1].divulgacao}
        anteriores_abertura = any(m.tipo in ABERTURA for m in marcos)
        termina = ENCERRAMENTO in ultimos or CONVERSAO in ultimos
        if termina and ultimos & ({PEDIDO} | ABERTURA):
            indeterminados.add(episodio)
        elif anteriores_abertura and not termina:
            ativos.add(episodio)
        elif not termina:
            indeterminados.add(episodio)
    if any(m.tipo in CONCORRENTES for m in anteriores):
        situacao = "falencia_anterior_identificada"
    elif ativos:
        situacao = "ja_em_recuperacao"
    elif indeterminados or any(m.episodio is None for m in anteriores):
        situacao = "episodio_anterior_indeterminado"
    elif episodios:
        situacao = "recuperacao_anterior_encerrada"
    elif historico_verificado:
        situacao = "sem_recuperacao_identificada"
    else:
        situacao = "historico_insuficiente"
    return EstadoNoCorte(
        identidade, corte, situacao, tuple(sorted(episodios)),
        tuple(m.evento for m in anteriores), historico_verificado, inicio_historico_exigido,
    )


def _fim_horizonte(corte: date, meses: int) -> date:
    if meses not in {6, 12, 24}:
        raise ValueError("Horizonte de ocorrência deve ser 6, 12 ou 24 meses.")
    ano, mes = divmod(corte.year * 12 + corte.month - 1 + meses, 12)
    return date(ano, mes + 1, min(corte.day, monthrange(ano, mes + 1)[1]))


@dataclass(frozen=True)
class ResultadoOcorrencia:
    horizonte_meses: int
    fim_horizonte: date
    situacao: str
    data_evento: date | None
    evento: str | None
    acompanhamento_ate: date | None


def avaliar_ocorrencia(
    estado: EstadoNoCorte, eventos: Iterable[Marco], *,
    acompanhamento: Acompanhamento | None = None, horizonte_meses: int = 12,
    revisao_pendente_no_horizonte: bool = False,
) -> ResultadoOcorrencia:
    """Classifica ocorrência a partir de uma coorte já congelada, sem rótulo binário."""
    fim = _fim_horizonte(estado.corte, horizonte_meses)
    if acompanhamento is not None and acompanhamento.identidade != estado.identidade:
        raise ValueError("O acompanhamento pertence a outra identidade.")
    acompanhado_ate = acompanhamento.fim if acompanhamento is not None else None

    def resultado(situacao: str, marco: Marco | None = None) -> ResultadoOcorrencia:
        return ResultadoOcorrencia(
            horizonte_meses, fim, situacao, marco.divulgacao if marco else None,
            marco.evento if marco else None, acompanhado_ate,
        )

    if estado.situacao != "sem_recuperacao_identificada":
        return resultado(estado.situacao)
    marcos = sorted(
        (m for m in eventos if m.identidade == estado.identidade and m.divulgacao >= estado.corte),
        key=lambda m: (m.divulgacao, m.evento),
    )
    relevantes = [m for m in marcos if m.tipo == PEDIDO or m.tipo in CONCORRENTES]
    if relevantes and relevantes[0].divulgacao == estado.corte:
        return resultado("evento_no_dia_do_corte", relevantes[0])

    primeiro = relevantes[0] if relevantes else None
    if primeiro and primeiro.divulgacao <= fim:
        if acompanhamento and acompanhamento.motivo_fim == "perda_acompanhamento" and primeiro.divulgacao > acompanhamento.fim:
            return resultado("censura")
        empate = [m for m in relevantes if m.divulgacao == primeiro.divulgacao]
        if len(empate) > 1 or revisao_pendente_no_horizonte:
            return resultado("ordem_ou_evento_indeterminado", primeiro)
        if primeiro.tipo in CONCORRENTES:
            return resultado("evento_concorrente", primeiro)
        if not primeiro.primeira_verificavel or primeiro.episodio is None:
            return resultado("ordem_ou_evento_indeterminado", primeiro)
        return resultado("evento_dentro_horizonte", primeiro)

    if revisao_pendente_no_horizonte:
        return resultado("ordem_ou_evento_indeterminado")
    if acompanhamento and acompanhamento.cobre(estado.corte, fim):
        if primeiro and primeiro.tipo == PEDIDO and primeiro.primeira_verificavel and primeiro.episodio is not None:
            return resultado("evento_fora_horizonte", primeiro)
        return resultado("ausencia_observada_com_acompanhamento_suficiente")
    if acompanhamento and acompanhamento.continuo and acompanhamento.inicio <= estado.corte < acompanhamento.fim < fim:
        return resultado("censura")
    return resultado("acompanhamento_insuficiente")
