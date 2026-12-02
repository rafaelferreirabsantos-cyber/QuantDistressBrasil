"""Seleção estrita de documentos e pares na informação disponível em um corte."""

import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from enum import StrEnum
from math import isfinite
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import pandas as pd

from quantdistress.evaluation.references03 import AmostraReferencia
from quantdistress.scoring.configuration import COMPONENTES, Scenario

from .universe import CLASSIFICACAO


BRASILIA = ZoneInfo("America/Sao_Paulo")
_BLOQUEIOS_DOCUMENTAIS = frozenset({
    "empate_documental", "versoes_incompativeis", "id_documento_incompativel", "conteudo_sem_hash",
})


class StatusTemporal(StrEnum):
    COMPROVADA = "comprovada"
    APROXIMACAO = "aproximacao"
    INFORMADA = "informada_nao_verificada"
    AUSENTE = "ausente"
    CONFLITO = "conflito"


@dataclass(frozen=True, order=True)
class Identidade:
    cvm: str
    cnpj: str

    def __post_init__(self) -> None:
        cvm = str(self.cvm).strip()
        cnpj = re.sub(r"[./-]", "", str(self.cnpj).strip())
        if not re.fullmatch(r"[0-9]{1,6}", cvm) or not re.fullmatch(r"[0-9]{14}", cnpj):
            raise ValueError("A identidade exige código CVM e CNPJ completos.")
        object.__setattr__(self, "cvm", cvm.zfill(6))
        object.__setattr__(self, "cnpj", cnpj)


@dataclass(frozen=True)
class EvidenciaTemporal:
    """Referência à prova externa de divulgação de um documento específico."""

    tipo: StatusTemporal
    id: str
    id_documento: str
    url: str
    sha256: str
    data: date | datetime | None


@dataclass(frozen=True)
class DocumentoTemporal:
    identidade: Identidade
    formulario: str
    dt_refer: date
    versao: int
    id_documento: str
    dt_receb: date | None = None
    dt_coleta: datetime | None = None
    sha256: str | None = None
    evidencias: tuple[EvidenciaTemporal, ...] = ()
    setor: str | None = None
    escopos: frozenset[str] = frozenset()
    consolidado_ausente_verificado: bool = False

    def __post_init__(self) -> None:
        if self.formulario not in {"DFP", "FCA"} or type(self.dt_refer) is not date:
            raise ValueError("Informe DFP ou FCA e uma data contábil de referência.")
        if type(self.versao) is not int or self.versao < 1 or not self.id_documento.strip():
            raise ValueError("Informe uma versão positiva e o identificador do documento.")
        if self.dt_coleta is not None and self.dt_coleta.utcoffset() is None:
            raise ValueError("DT_COLETA precisa conter o fuso horário.")
        if not self.escopos <= {"con", "ind"} or (self.formulario == "FCA" and self.escopos):
            raise ValueError("Escopo contábil incompatível com o formulário.")
        if self.consolidado_ausente_verificado and self.escopos != {"ind"}:
            raise ValueError("A ausência comprovada do consolidado exige DFP exclusivamente individual.")


@dataclass(frozen=True)
class Disponibilidade:
    status_temporal: StatusTemporal
    dt_divulgacao: date | datetime | None = None
    dt_disponivel: datetime | None = None
    evidencia_temporal: tuple[str, ...] = ()


def _hash_valido(digest: str | None) -> bool:
    return isinstance(digest, str) and re.fullmatch(r"[0-9a-fA-F]{64}", digest) is not None


def _evidencia_rastreavel(evidencia: EvidenciaTemporal) -> bool:
    origem = urlsplit(evidencia.url)
    return (
        bool(evidencia.id.strip()) and origem.scheme in {"http", "https"}
        and bool(origem.hostname) and _hash_valido(evidencia.sha256)
    )


def _inicio_do_dia(dia: date) -> datetime:
    return datetime.combine(dia, time.min, tzinfo=BRASILIA)


def _instante(corte: date | datetime) -> datetime:
    if isinstance(corte, datetime):
        if corte.utcoffset() is None:
            raise ValueError("O instante de corte precisa conter o fuso horário.")
        return corte.astimezone(BRASILIA)
    return _inicio_do_dia(corte)


def _janela_divulgacao(data: date | datetime) -> tuple[datetime, datetime]:
    inicio = _instante(data).astimezone(timezone.utc)
    if isinstance(data, datetime):
        return inicio, inicio
    return inicio, _inicio_do_dia(data + timedelta(days=1)).astimezone(timezone.utc)


def avaliar_disponibilidade(documento: DocumentoTemporal) -> Disponibilidade:
    """Avalia a prova do horário público. O recebimento identifica apenas data informada."""
    evidencias = tuple(e for e in documento.evidencias if e.id_documento == documento.id_documento)
    rastreaveis = tuple(e for e in evidencias if _evidencia_rastreavel(e))
    conflitos = tuple(sorted({e.id for e in rastreaveis if e.tipo == StatusTemporal.CONFLITO}))
    if conflitos:
        return Disponibilidade(StatusTemporal.CONFLITO, evidencia_temporal=conflitos)

    comprovadas = [
        e for e in rastreaveis
        if e.tipo == StatusTemporal.COMPROVADA and isinstance(e.data, date)
        and (not isinstance(e.data, datetime) or e.data.utcoffset() is not None)
    ]
    if comprovadas:
        instantes = {
            e.data.astimezone(timezone.utc) for e in comprovadas if isinstance(e.data, datetime)
        }
        dias = {_instante(e.data).date() for e in comprovadas}
        ids = tuple(sorted({e.id for e in comprovadas}))
        if len(dias) > 1 or len(instantes) > 1:
            return Disponibilidade(StatusTemporal.CONFLITO, evidencia_temporal=ids)
        if documento.formulario == "DFP" and min(dias) < documento.dt_refer:
            return Disponibilidade(StatusTemporal.CONFLITO, evidencia_temporal=ids)
        if instantes:
            instante, = instantes
            instante = instante.astimezone(BRASILIA)
            return Disponibilidade(StatusTemporal.COMPROVADA, instante, instante, ids)
        dia, = dias
        return Disponibilidade(
            StatusTemporal.COMPROVADA, dia, _inicio_do_dia(dia + timedelta(days=1)), ids,
        )

    ids = tuple(sorted({
        e.id for e in rastreaveis if e.tipo == StatusTemporal.APROXIMACAO and isinstance(e.data, date)
    }))
    if ids:
        return Disponibilidade(StatusTemporal.APROXIMACAO, evidencia_temporal=ids)
    if documento.dt_receb is not None or any(e.data is not None for e in documento.evidencias):
        ids = tuple(sorted({e.id for e in evidencias if e.id}))
        return Disponibilidade(StatusTemporal.INFORMADA, evidencia_temporal=ids)
    return Disponibilidade(StatusTemporal.AUSENTE)


@dataclass(frozen=True)
class BloqueioTemporal:
    documento: DocumentoTemporal
    motivo: str


@dataclass(frozen=True)
class SelecaoAsOf:
    corte: datetime
    documentos: tuple[DocumentoTemporal, ...]
    bloqueios: tuple[BloqueioTemporal, ...]


def _ordem_documento(documento: DocumentoTemporal) -> tuple:
    return documento.identidade, documento.formulario, documento.dt_refer, documento.versao, documento.id_documento


def selecionar_as_of(documentos: Iterable[DocumentoTemporal], corte: date | datetime) -> SelecaoAsOf:
    """Seleciona a versão disponível mais alta por par CVM/CNPJ, formulário e referência."""
    corte = _instante(corte)
    grupos = defaultdict(list)
    por_id = defaultdict(set)
    bloqueios = []
    for doc in dict.fromkeys(documentos):
        disp = avaliar_disponibilidade(doc)
        if disp.status_temporal != StatusTemporal.COMPROVADA:
            bloqueios.append(BloqueioTemporal(doc, disp.status_temporal.value))
        elif doc.dt_refer > corte.date() or disp.dt_disponivel.astimezone(timezone.utc) > corte.astimezone(timezone.utc):
            bloqueios.append(BloqueioTemporal(doc, "posterior_ao_corte"))
        else:
            chave = (doc.identidade, doc.formulario, doc.dt_refer)
            grupos[chave].append((doc, _janela_divulgacao(disp.dt_divulgacao)))
            por_id[(doc.formulario, doc.id_documento)].add((*chave, doc.versao, doc.sha256))

    selecionados = []
    for grupo in grupos.values():
        grupo.sort(key=lambda item: item[0].versao)
        versoes = [doc for doc, _ in grupo]
        if any(len(por_id[(doc.formulario, doc.id_documento)]) > 1 for doc in versoes):
            bloqueios.extend(BloqueioTemporal(doc, "id_documento_incompativel") for doc in versoes)
            continue
        por_versao = defaultdict(list)
        for doc, janela in grupo:
            por_versao[doc.versao].append(janela)
        janelas = list(por_versao.values())
        if any(
            max(inicio for inicio, _ in anterior) > min(fim for _, fim in nova)
            for anterior, nova in zip(janelas, janelas[1:])
        ):
            bloqueios.extend(BloqueioTemporal(doc, "versoes_incompativeis") for doc in versoes)
            continue
        ultimas = [doc for doc in versoes if doc.versao == versoes[-1].versao]
        if len(ultimas) != 1:
            bloqueios.extend(BloqueioTemporal(doc, "empate_documental") for doc in ultimas)
        elif not _hash_valido(ultimas[0].sha256):
            bloqueios.append(BloqueioTemporal(ultimas[0], "conteudo_sem_hash"))
        else:
            selecionados.append(ultimas[0])

    return SelecaoAsOf(
        corte, tuple(sorted(selecionados, key=_ordem_documento)),
        tuple(sorted(bloqueios, key=lambda item: (_ordem_documento(item.documento), item.motivo))),
    )


def _ultimas_referencias(
    selecao: SelecaoAsOf, formulario: str, *, ano: int | None = None, ate: date | None = None,
) -> dict[Identidade, DocumentoTemporal]:
    """Descarta lacunas conhecidas na referência mais recente sem usar referência anterior."""
    def no_recorte(doc: DocumentoTemporal) -> bool:
        return (
            doc.formulario == formulario and (ano is None or doc.dt_refer.year == ano)
            and (ate is None or doc.dt_refer <= ate)
        )

    ultimos = {}
    for doc in selecao.documentos:
        if no_recorte(doc) and (doc.identidade not in ultimos or doc.dt_refer > ultimos[doc.identidade].dt_refer):
            ultimos[doc.identidade] = doc
    for item in selecao.bloqueios:
        doc = item.documento
        if (
            item.motivo in _BLOQUEIOS_DOCUMENTAIS
            and no_recorte(doc) and doc.identidade in ultimos
            and doc.dt_refer >= ultimos[doc.identidade].dt_refer
        ):
            del ultimos[doc.identidade]
    return ultimos


def setores_as_of(
    selecao: SelecaoAsOf, referencia_dfp: date | None = None,
) -> dict[Identidade, DocumentoTemporal]:
    """Anexa FCA da última referência conhecida. Para a DFP, restringe ao exercício e sua data."""
    ultimos = _ultimas_referencias(
        selecao, "FCA", ano=referencia_dfp.year if referencia_dfp else None, ate=referencia_dfp,
    )
    return {identidade: doc for identidade, doc in ultimos.items() if doc.setor and doc.setor.strip()}


@dataclass(frozen=True)
class ValorTemporal:
    """Valor finito de um componente com as versões DFP e FCA que o produziram."""

    dfp: DocumentoTemporal
    fca: DocumentoTemporal
    componente: str
    escopo: str
    valor: float | None


@dataclass(frozen=True)
class ReferenciaTemporal:
    situacao: str
    pares: tuple[ValorTemporal, ...] = ()

    @property
    def n_pares(self) -> int:
        return len(self.pares)


def selecionar_pares_as_of(
    alvo: ValorTemporal, observacoes: Iterable[ValorTemporal], selecao: SelecaoAsOf,
) -> ReferenciaTemporal:
    """Valida o alvo e pares no mesmo corte e mede suporte do benchmark 03b.1."""
    ano = alvo.dfp.dt_refer.year
    dfps = _ultimas_referencias(selecao, "DFP", ano=ano)
    codigos = Counter(identidade.cvm for identidade in dfps)
    cadastros = Counter(identidade.cnpj for identidade in dfps)
    dfps = {
        identidade: doc for identidade, doc in dfps.items()
        if codigos[identidade.cvm] == cadastros[identidade.cnpj] == 1
    }
    datas = {doc.dt_refer for doc in dfps.values()}
    setores = {dia: setores_as_of(selecao, dia) for dia in datas}

    def valido(obs: ValorTemporal) -> bool:
        identidade = obs.dfp.identidade
        docs = setores.get(obs.dfp.dt_refer, {})
        if dfps.get(identidade) != obs.dfp or docs.get(identidade) != obs.fca:
            return False
        setor = obs.fca.setor.strip()
        holding = setor.startswith("Emp. Adm. Part. - ")
        return (
            obs.componente in COMPONENTES and not pd.isna(obs.valor) and isfinite(obs.valor)
            and obs.escopo in obs.dfp.escopos
            and CLASSIFICACAO.get(setor.removeprefix("Emp. Adm. Part. - ")) == "nao_financeira"
            and (obs.escopo == "con" or (obs.dfp.consolidado_ausente_verificado and not holding))
        )

    if not valido(alvo):
        return ReferenciaTemporal("alvo_inadmissivel")
    identidade = alvo.dfp.identidade
    pares = [
        obs for obs in dict.fromkeys(observacoes) if obs.componente == alvo.componente
        and obs.escopo == alvo.escopo and obs.fca.setor == alvo.fca.setor
        and obs.dfp.identidade.cvm != identidade.cvm and obs.dfp.identidade.cnpj != identidade.cnpj
        and valido(obs)
    ]
    cvs = Counter(obs.dfp.identidade.cvm for obs in pares)
    cnpjs = Counter(obs.dfp.identidade.cnpj for obs in pares)
    pares = tuple(sorted(
        (obs for obs in pares if cvs[obs.dfp.identidade.cvm] == cnpjs[obs.dfp.identidade.cnpj] == 1),
        key=lambda obs: obs.dfp.identidade,
    ))
    valores = pd.Series({obs.dfp.identidade.cvm: obs.valor for obs in pares}, dtype=float)
    ref = AmostraReferencia(valores).preparar(min_pares=Scenario().min_peers)
    return ReferenciaTemporal(ref.situacao, pares)
