"""Validação e reconciliação de membros contábeis das entregas históricas."""

import hashlib
import re
import struct
import zlib
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile


_MAX_MEMBRO = 64 * 1024 * 1024
_MAX_PACOTE = 128 * 1024 * 1024
_ESCOPO_MODERNO = {"DfIndividuais": "ind", "DfConsolidadas": "con"}
_DEMONSTRACAO = {
    "BalancoPatrimonialAtivo": "BPA", "BalancoPatrimonialPassivo": "BPP", "DemonstracaoResultado": "DRE",
}
_DEMONSTRACAO_LEGADA = {"2": "BPA", "3": "BPP", "4": "DRE", "6": "DFC_MD", "7": "DFC_MI"}
_ESCALA = {"1": 1, "2": 1000}
_CONTAS_MONETARIAS = {
    "BPA": {"1", "1.01", "1.01.01"},
    "BPP": {"2", "2.01", "2.01.04", "2.02.01", "2.03"},
    "DRE": {"3.01", "3.05"},
    "DFC_MD": {"6.01"},
    "DFC_MI": {"6.01"},
}
_ORDENS_EXERCICIO = ("ÚLTIMO", "PENÚLTIMO", "ANTEPENÚLTIMO")
_PADRAO_NUMERO = re.compile(r"[+-]?(?:[0-9]{1,3}(?:\.[0-9]{3})+|[0-9]+)(?:,[0-9]+)?")


@dataclass(frozen=True)
class Conta:
    familia: str
    escopo: str
    ordem: str
    inicio: str
    fim: str
    codigo: str
    rotulo: str
    valor: Decimal
    escala: int
    moeda: str

    @property
    def chave(self) -> tuple:
        return self.familia, self.escopo, self.ordem, self.inicio, self.fim, self.codigo


def _abrir_zip(conteudo: bytes) -> ZipFile:
    pacote = ZipFile(BytesIO(conteudo))
    info = pacote.infolist()
    if (
        len(info) != len({item.filename for item in info})
        or any(item.file_size > _MAX_MEMBRO or item.flag_bits & 1 for item in info)
        or sum(item.file_size for item in info) > _MAX_PACOTE
    ):
        pacote.close()
        raise ValueError("Pacote com membros repetidos, bloqueados ou acima dos limites.")
    return pacote


def _membro_util(nome: str) -> bool:
    return "/" not in nome and "\\" not in nome and Path(nome.lower()).suffix in {".dfp", ".fca", ".xml"}


def _membros_parciais(resposta: bytes):
    """Retorna somente membros completos com tamanho, fim da deflação e CRC confirmados."""
    inicio = 0
    while resposta[inicio:inicio + 4] == b"PK\x03\x04" and len(resposta) - inicio >= 30:
        _, _, flags, metodo, _, _, crc, comprimido, plano, n_nome, n_extra = struct.unpack_from(
            "<4s5H3I2H", resposta, inicio,
        )
        if flags & (1 | 8) or metodo not in {0, 8} or plano > _MAX_MEMBRO:
            break
        fim_nome = inicio + 30 + n_nome
        nome = resposta[inicio + 30:fim_nome].decode("utf-8" if flags & (1 << 11) else "cp437")
        a = fim_nome + n_extra
        b = a + comprimido
        if b > len(resposta):
            break
        if _membro_util(nome):
            dados = resposta[a:b]
            if metodo == 8:
                expansor = zlib.decompressobj(-15)
                dados = expansor.decompress(dados, plano + 1)
                if not expansor.eof or expansor.unused_data or expansor.unconsumed_tail:
                    break
            if len(dados) != plano or zlib.crc32(dados) != crc:
                break
            yield nome, dados
        inicio = b


def _xml(conteudo: bytes) -> ET.Element:
    if re.search(rb"<!\s*(?:DOCTYPE|ENTITY)\b", conteudo, flags=re.IGNORECASE):
        raise ValueError("Declaração de entidade ou DTD no XML.")
    return ET.fromstring(conteudo)


def _texto(no: ET.Element, caminho: str) -> str:
    return (no.findtext(caminho) or "").strip()


def _data(valor: str) -> str:
    if not valor or valor.startswith("0001-01-01"):
        return ""
    if "/" in valor:
        return datetime.strptime(valor, "%d/%m/%Y").date().isoformat()
    return date.fromisoformat(valor[:10]).isoformat()


def _identidade_xml(xml: ET.Element) -> tuple[str, str, str, int, str]:
    if xml.tag == "XmlDemonstracoesFinanceiras":
        campos = (
            "DadosEmpresa/CnpjEmpresa", "DadosEmpresa/CodigoCvm",
            "DadosDFP/DataReferencia", "Documento/VersaoDocumento", "Documento/TipoDocumento",
        )
    elif xml.tag == "Documento":
        campos = (
            "CompanhiaAberta/NumeroCnpjCompanhiaAberta", "CompanhiaAberta/CodigoCvm",
            "DataReferenciaDocumento", "NumeroVersaoDocumento", "CodigoTipoDocumento",
        )
    else:
        raise ValueError("Raiz XML sem mapeamento documental validado.")
    cnpj, cvm, referencia, versao, tipo = (_texto(xml, campo) for campo in campos)
    return (
        re.sub(r"[./-]", "", cnpj), cvm.zfill(6), _data(referencia), int(versao),
        "DFP" if tipo == "4" else f"tipo_{tipo}_nao_mapeado",
    )


def _ler_identidade(nome: str, payload: bytes) -> tuple[tuple, str]:
    if Path(nome.lower()).suffix in {".dfp", ".fca"}:
        with _abrir_zip(payload) as interno:
            raiz = _xml(interno.read("Documento.xml"))
        return _identidade_xml(raiz), "dfp_legado_zip"
    raiz = _xml(payload)
    return _identidade_xml(raiz), "dfp_xml_online"


def _conteudo_verificado(resposta: bytes, *, aceitar_parcial: bool) -> tuple[bool, list[tuple[str, bytes]]]:
    if resposta.startswith((b"<?xml", b"<Xml")):
        return False, [("resposta.xml", resposta)]
    try:
        with _abrir_zip(resposta) as arquivo:
            if arquivo.testzip() is not None:
                raise ValueError("CRC divergente em pacote completo.")
            return True, [(nome, arquivo.read(nome)) for nome in arquivo.namelist() if _membro_util(nome)]
    except BadZipFile:
        if not aceitar_parcial:
            raise
        return False, list(_membros_parciais(resposta))


def avaliar_conteudo(resposta: bytes, doc, transporte: dict) -> dict:
    if not resposta:
        return {"recuperacao": transporte["transporte"], "motivo": "Sem bytes de documento."}
    if not resposta.startswith((b"PK\x03\x04", b"<?xml", b"<Xml")):
        return {"recuperacao": "resposta_sem_documento", "motivo": "A resposta não apresenta assinatura reconhecida."}
    try:
        integro, membros = _conteudo_verificado(resposta, aceitar_parcial=transporte["transporte"] != "completo")
    except (BadZipFile, ET.ParseError, UnicodeError, ValueError, NotImplementedError, RuntimeError, zlib.error):
        return {"recuperacao": "pacote_invalido", "motivo": "Falha de estrutura, integridade ou limites do arquivo."}
    matching, reconhecidos = [], 0
    esperado = (*doc.chave, doc.formulario)
    for nome, payload in membros:
        try:
            identidade, formato = _ler_identidade(nome, payload)
            reconhecidos += 1
        except (BadZipFile, ET.ParseError, KeyError, ValueError, NotImplementedError, RuntimeError, zlib.error):
            continue
        if identidade == esperado:
            matching.append((nome, payload, formato))
    if len(matching) != 1 or reconhecidos != 1:
        return {
            "recuperacao": "identidade_divergente_ou_ambigua" if reconhecidos else "conteudo_sem_identidade_validada",
            "motivo": "Identificação interna não confirmada de forma única para o tipo, emissor, referência e versão.",
            "pacote_integro": integro, "identidade_verificada": False,
        }
    nome, membro, formato = matching[0]
    return {
        "recuperacao": "pacote_com_identidade" if integro else "membro_integro",
        "motivo": None if integro else "Membro contábil íntegro. A integridade do contêiner externo não foi verificada.",
        "pacote_integro": integro, "identidade_verificada": True, "formato": formato, "membro": nome,
        "sha256_membro": hashlib.sha256(membro).hexdigest(),
    }


def _conta_online(conta: ET.Element, familia: str, escopo: str, dados: ET.Element, escala: int):
    codigo = _texto(conta, "CodigoConta")
    if codigo not in _CONTAS_MONETARIAS[familia]:
        return
    for ordem, campo in zip(_ORDENS_EXERCICIO, ("Ultimo", "Penultimo", "Antepenultimo"), strict=True):
        valor = _texto(conta, f"{campo}Exercicio")
        fim = _data(_texto(dados, f"DtFim{campo}ExercicioSocial") or _texto(dados, f"DtFim{campo}ExercicioSocialField"))
        inicio = (
            "" if familia in {"BPA", "BPP"} else
            _data(_texto(dados, f"DtInicio{campo}ExercicioSocial") or _texto(dados, f"DtInicio{campo}ExercicioSocialField"))
        )
        if not fim or not valor:
            continue
        if _PADRAO_NUMERO.fullmatch(valor) is None or (not inicio and familia not in {"BPA", "BPP"}):
            raise ValueError("Período ou formato brasileiro do valor não reconhecido no XML.")
        yield Conta(familia, escopo, ordem, inicio, fim, codigo, _texto(conta, "DescricaoConta"),
                    Decimal(valor.replace(".", "").replace(",", ".")), escala, "REAL")


def _contas_online(payload: bytes) -> list[Conta]:
    dados = _xml(payload).find("DadosDFP")
    if dados is None or _texto(dados, "Moeda") != "1" or _texto(dados, "EscalaMoeda") not in _ESCALA:
        raise ValueError("Moeda ou escala XML fora do esquema validado.")
    contas = []
    escala = _ESCALA[_texto(dados, "EscalaMoeda")]
    for grupo in dados.findall("Formulario/*"):
        escopo = _ESCOPO_MODERNO.get(grupo.tag)
        if not escopo:
            continue
        for bloco in grupo:
            for conta in bloco.findall("Conta"):
                familia = _DEMONSTRACAO.get(bloco.tag)
                if bloco.tag == "DemonstracaoFluxoCaixa":
                    metodo = _texto(conta, "Metodo").lower()
                    familia = {"direto": "DFC_MD", "indireto": "DFC_MI"}.get(metodo)
                if familia:
                    contas.extend(_conta_online(conta, familia, escopo, dados, escala))
    return contas


def _contas_legadas(payload: bytes) -> list[Conta]:
    with _abrir_zip(payload) as arquivo:
        documento = _xml(arquivo.read("Documento.xml"))
        if _texto(documento, "CodigoMoeda") != "1" or _texto(documento, "CodigoEscalaMoeda") not in _ESCALA:
            raise ValueError("Moeda ou escala legada fora do esquema validado.")
        escala = _ESCALA[_texto(documento, "CodigoEscalaMoeda")]
        periodos = _xml(arquivo.read("PeriodoDemonstracaoFinanceira.xml"))
        dados = _xml(arquivo.read("InformacaoFinanceiraDemonstracaoFinanceira.xml"))
    por_ordem = {
        _texto(no, "NumeroIdentificacaoPeriodo"): (_data(_texto(no, "DataInicioPeriodo")), _data(_texto(no, "DataFimPeriodo")))
        for no in periodos
    }
    contas = []
    for no in dados:
        prefixo = "PlanoConta/VersaoPlanoConta/"
        familia = _DEMONSTRACAO_LEGADA.get(_texto(no, prefixo + "CodigoTipoDemonstracaoFinanceira"))
        escopo = {"1": "ind", "2": "con"}.get(_texto(no, prefixo + "CodigoTipoInformacaoFinanceira"))
        codigo = _texto(no, "PlanoConta/NumeroConta")
        if not familia or not escopo or codigo not in _CONTAS_MONETARIAS[familia]:
            continue
        for coluna in no.findall("ColunasInformacaoFinanceiraDemonstracaoFinanceira/*"):
            ordem = _texto(coluna, "PeriodoDemonstracaoFinanceira/NumeroIdentificacaoPeriodo")
            valor = _texto(coluna, "ValorConta")
            if ordem not in {"1", "2", "3"} or ordem not in por_ordem or not valor:
                continue
            inicio, fim = por_ordem[ordem]
            if not fim or (not inicio and familia not in {"BPA", "BPP"}):
                raise ValueError("Período legado incompatível.")
            if familia in {"BPA", "BPP"}:
                inicio = ""
            rotulo = _texto(
                no, "DescricoesContaInformacaoFinanceiraDemonstracaoFinanceira/*/DescricaoConta",
            )
            decimal = Decimal(valor)
            if not decimal.is_finite():
                raise ValueError("Valor legado não finito.")
            contas.append(Conta(familia, escopo, _ORDENS_EXERCICIO[int(ordem) - 1], inicio, fim, codigo,
                                rotulo, decimal, escala, "REAL"))
    return contas


def _controles(contas: list[Conta], id_doc: str) -> list[dict]:
    grupos = defaultdict(list)
    for conta in contas:
        if (conta.familia, conta.codigo) in {("BPA", "1"), ("BPP", "2")}:
            grupos[conta.escopo, conta.ordem, conta.fim].append(conta)
    resultados = []
    for (escopo, ordem, fim), grupo in grupos.items():
        ativos = {conta for conta in grupo if conta.familia == "BPA"}
        passivos = {conta for conta in grupo if conta.familia == "BPP"}
        diferenca = tolerancia = None
        if len(ativos) > 1 or len(passivos) > 1:
            status = "multiplos_totais"
        elif not ativos or not passivos:
            status = "sem_par"
        else:
            a, p = next(iter(ativos)), next(iter(passivos))
            diferenca = a.valor * a.escala - p.valor * p.escala
            tolerancia = max(a.escala, p.escala)
            status = "dentro_da_tolerancia" if abs(diferenca) <= tolerancia else "acima_da_tolerancia"
        resultados.append({
            "ID_DOC": id_doc, "ESCOPO": escopo, "ORDEM_EXERC": ordem, "DT_FIM_EXERC": fim,
            "status": status, "diferenca_brl": diferenca, "tolerancia_brl": tolerancia,
        })
    return resultados


def _contas_anuais(dados: Path, amostra: list[dict]) -> dict:
    from .document_history import CHAVE, MEMBROS_DFP, _chave, _csv

    consultas = defaultdict(set)
    for doc in amostra:
        chave_zip = doc["ano"], doc["sha256_zip_indice"]
        consultas[chave_zip].add((doc["CNPJ_CIA"], doc["CD_CVM"], doc["DT_REFER"]))
    comparativos = defaultdict(lambda: defaultdict(list))
    for (ano, digest), chaves in consultas.items():
        nome = f"dfp_cia_aberta_{ano}.zip"
        with ZipFile(dados / "raw" / "dfp" / str(ano) / digest / nome) as pacote:
            for familia, escopo in MEMBROS_DFP:
                for conta in _csv(pacote, f"dfp_cia_aberta_{familia}_{escopo}_{ano}.csv"):
                    if (
                        conta["CD_CONTA"] not in _CONTAS_MONETARIAS[familia] or not all(conta.get(c) for c in CHAVE)
                        or conta["ESCALA_MOEDA"] not in {"MIL", "UNIDADE"} or conta["MOEDA"] != "REAL"
                        or not conta["VL_CONTA"] or conta["ORDEM_EXERC"] not in _ORDENS_EXERCICIO
                    ):
                        continue
                    chave = _chave(conta)
                    if chave[:3] in chaves:
                        comparativos[ano, *chave[:3]][chave[3]].append(Conta(
                            familia, escopo, conta["ORDEM_EXERC"], conta.get("DT_INI_EXERC", ""),
                            conta["DT_FIM_EXERC"], conta["CD_CONTA"], conta["DS_CONTA"],
                            Decimal(conta["VL_CONTA"]), 1000 if conta["ESCALA_MOEDA"] == "MIL" else 1, "REAL",
                        ))
    return comparativos


def _comparar(a: list[Conta], b: list[Conta], doc: dict, outra: int) -> list[dict]:
    fonte, ref = defaultdict(set), defaultdict(set)
    for conta in a:
        fonte[conta.chave].add(conta)
    for conta in b:
        ref[conta.chave].add(conta)
    linhas = []
    for chave in sorted(fonte.keys() | ref.keys()):
        original, anuais = fonte[chave], ref[chave]
        x = next(iter(original)) if len(original) == 1 else None
        y = next(iter(anuais)) if len(anuais) == 1 else None
        diferenca = materialidade = None
        if len(original) > 1 or len(anuais) > 1:
            status = "conta_ambigua"
        elif not x or not y:
            status = "ausente_xml" if not x else "ausente_zip"
        else:
            base = x.valor * x.escala
            diferenca = y.valor * y.escala - base
            materialidade = abs(diferenca) / abs(base) if base else None
            status = "concordante" if not diferenca else "valor_alterado"
        linhas.append({
            "ID_DOC": doc["ID_DOC"], "VERSAO_XML": doc["VERSAO"], "VERSAO_ZIP": outra,
            "tipo_comparacao": "mesma_versao" if outra == doc["VERSAO"] else "entre_versoes",
            **dict(zip(("FAMILIA", "ESCOPO", "ORDEM_EXERC", "DT_INI_EXERC", "DT_FIM_EXERC", "CD_CONTA"), chave, strict=True)),
            "status": status, "valor_xml": x.valor if x else None, "valor_zip": y.valor if y else None,
            "escala_xml": x.escala if x else None, "escala_zip": y.escala if y else None,
            "rotulo_xml": x.rotulo if x else None, "rotulo_zip": y.rotulo if y else None,
            "reclassificacao_rotulo": bool(x and y and x.rotulo and x.rotulo != y.rotulo),
            "diferenca_brl": diferenca, "variacao_absoluta_relativa": materialidade,
        })
    return linhas


def reconciliar(manifestos: list[dict], dados: Path) -> tuple[list[dict], list[dict]]:
    amostra = [doc for doc in manifestos if doc["formulario"] == "DFP" and doc.get("identidade_verificada")]
    comparativos = _contas_anuais(dados, amostra)
    diferencas, controles = [], []
    for doc in amostra:
        url_hash = hashlib.sha256(doc["url_origem"].encode()).hexdigest()
        raiz = dados / "raw" / "sprint04" / "documentos"
        caminho = (
            raiz / "arquivo_legado" / doc["sha256_resposta"] if doc.get("origem_coleta") == "arquivo_local_arquivado" else
            raiz / url_hash / "resposta.bin"
        )
        corpo = caminho.read_bytes()
        if hashlib.sha256(corpo).hexdigest() != doc["sha256_resposta"]:
            raise ValueError(f"SHA-256 divergente de {caminho}.")
        _, membros = _conteudo_verificado(corpo, aceitar_parcial=not doc["pacote_integro"])
        payload = next((b for n, b in membros if n == doc["membro"]), None)
        if payload is None or hashlib.sha256(payload).hexdigest() != doc["sha256_membro"]:
            raise ValueError(f"Membro contábil divergente de {caminho}.")
        try:
            contas = _contas_online(payload) if doc["formato"] == "dfp_xml_online" else _contas_legadas(payload)
        except (ValueError, BadZipFile, ET.ParseError, KeyError, InvalidOperation):
            doc["status_extracao"] = "falha_extracao"
            continue
        if not contas:
            doc["status_extracao"] = "sem_contas_compativeis"
            continue
        doc["status_extracao"] = "contas_extraidas"
        doc["n_contas_extraidas"] = len(contas)
        controles.extend(_controles(contas, doc["ID_DOC"]))
        chave = (doc["ano"], doc["CNPJ_CIA"], doc["CD_CVM"], doc["DT_REFER"])
        outras_versoes = comparativos.get(chave, {})
        if not outras_versoes:
            doc["status_reconciliacao"] = "sem_versao_comparavel"
            continue
        outra = doc["VERSAO"] if doc["VERSAO"] in outras_versoes else max(outras_versoes)
        comparacao = _comparar(contas, outras_versoes[outra], doc, outra)
        doc["status_reconciliacao"] = "mesma_versao" if outra == doc["VERSAO"] else "comparacao_entre_versoes"
        doc["n_contas_comparadas"] = sum(linha["diferenca_brl"] is not None for linha in comparacao)
        doc["divergencias_contas"] = dict(Counter(linha["status"] for linha in comparacao))
        diferencas.extend(comparacao)
    return diferencas, controles
