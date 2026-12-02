"""Inventário documental e piloto público e limitado de DFP e FCA."""

import argparse
import csv
import hashlib
import json
import ssl
import time
from collections import Counter, defaultdict, deque
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from functools import partial
from io import TextIOWrapper
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener
from zipfile import ZipFile

from ._snapshot import gravar_json, ler_json, publicar, sha256


CHAVE = ("CNPJ_CIA", "CD_CVM", "DT_REFER", "VERSAO")
MEMBROS_DFP = tuple(
    (familia, escopo) for familia in ("BPA", "BPP", "DRE", "DFC_MD", "DFC_MI") for escopo in ("ind", "con")
)
HOSTS = {"www.rad.cvm.gov.br", "rad.cvm.gov.br"}
PAGINA = "/enetconsulta/frmdownloaddocumento.aspx"
LIMITE_BYTES = 32 * 1024 * 1024
CONTROLE = "controle_sem_reapresentacao"
ANTERIOR = "versao_anterior_sem_fatos"
PAREADA = "versao_reapresentada_com_fatos"


@dataclass(frozen=True)
class Documento:
    ano: int
    formulario: str
    CNPJ_CIA: str
    CD_CVM: str
    DT_REFER: str
    VERSAO: int
    ID_DOC: str
    LINK_DOC: str
    DT_RECEB: str
    setor: str
    n_versoes: int
    tem_fatos: bool
    classe: str
    sha256_zip_indice: str

    @property
    def chave(self) -> tuple:
        return self.CNPJ_CIA, self.CD_CVM, self.DT_REFER, self.VERSAO


def _csv(pacote: ZipFile, membro: str):
    with pacote.open(membro) as binario, TextIOWrapper(binario, encoding="latin-1", newline="") as texto:
        yield from csv.DictReader(texto, delimiter=";")


def _chave(linha: dict) -> tuple:
    return (
        "".join(c for c in linha["CNPJ_CIA"] if c.isdecimal()),
        linha["CD_CVM"].zfill(6),
        linha["DT_REFER"],
        int(linha["VERSAO"]),
    )


def _ler_fca(pacote: ZipFile, ano: int) -> tuple[dict, dict]:
    exatas, setores = {}, defaultdict(list)
    for linha in _csv(pacote, f"fca_cia_aberta_geral_{ano}.csv"):
        if not all(linha.get(c) for c in ("CNPJ_Companhia", "Codigo_CVM", "Data_Referencia", "Versao")):
            continue
        chave = _chave({
            "CNPJ_CIA": linha["CNPJ_Companhia"], "CD_CVM": linha["Codigo_CVM"],
            "DT_REFER": linha["Data_Referencia"], "VERSAO": linha["Versao"],
        })
        setor = linha["Setor_Atividade"]
        exatas[chave, linha["ID_Documento"]] = setor
        setores[chave[:2]].append((chave[2], chave[3], setor))
    return exatas, setores


def _setor(data: str, candidatos: list) -> str:
    anteriores = [(referencia, versao, setor) for referencia, versao, setor in candidatos if referencia <= data]
    if not anteriores:
        return ""
    referencia, versao = max((referencia, versao) for referencia, versao, _ in anteriores)
    rotulos = {setor for ref, ver, setor in anteriores if (ref, ver) == (referencia, versao)}
    return next(iter(rotulos)) if len(rotulos) == 1 else ""


def _dfp_fatos(pacote: ZipFile, ano: int) -> set[tuple]:
    chaves = set()
    for familia, escopo in MEMBROS_DFP:
        membro = f"dfp_cia_aberta_{familia}_{escopo}_{ano}.csv"
        with pacote.open(membro) as binario, TextIOWrapper(binario, encoding="latin-1", newline="") as texto:
            leitor = csv.reader(texto, delimiter=";")
            cabecalho = next(leitor)
            i_cnpj, i_cvm, i_ref, i_versao = (cabecalho.index(campo) for campo in CHAVE)
            for linha in leitor:
                if linha and all(linha[i] for i in (i_cnpj, i_cvm, i_ref, i_versao)):
                    chaves.add((linha[i_cnpj], linha[i_cvm], linha[i_ref], linha[i_versao]))
    return {
        _chave(dict(zip(CHAVE, chave, strict=True))) for chave in chaves
    }


def _indexar(pacote: ZipFile, ano: int, tipo: str, digest: str, fatos, rotular) -> list[Documento]:
    indice = [
        (linha, _chave(linha))
        for linha in _csv(pacote, f"{tipo.lower()}_cia_aberta_{ano}.csv")
        if all(linha.get(campo) for campo in CHAVE)
    ]
    versoes = defaultdict(set)
    for _, chave in indice:
        versoes[chave[:3]].add(chave[3])
    resultados = []
    for linha, chave in indice:
        n = len(versoes[chave[:3]])
        com_fatos = fatos(chave, linha["ID_DOC"])
        anterior = chave[3] < max(versoes[chave[:3]])
        classe = (
            ANTERIOR if anterior and not com_fatos else
            CONTROLE if n == 1 and com_fatos else
            PAREADA if com_fatos and not anterior else
            "fora_do_estrato"
        )
        resultados.append(Documento(
            ano, tipo, *chave, linha["ID_DOC"], linha["LINK_DOC"], linha["DT_RECEB"],
            rotular(chave, linha["ID_DOC"]), n, com_fatos, classe, digest,
        ))
    return resultados


def inventariar(manifesto_painel: Path, dados: Path) -> list[Documento]:
    """Reconstrói o universo das mesmas capturas congeladas usadas na Sprint 02."""
    manifesto = ler_json(manifesto_painel)
    resultados = []
    for info in sorted(manifesto["anos"], key=lambda item: item["ano"]):
        ano = info["ano"]
        digest_dfp, digest_fca = info["fonte_dfp"]["sha256"], info["sha256_fca"]
        dfp = dados / "raw" / "dfp" / str(ano) / digest_dfp / f"dfp_cia_aberta_{ano}.zip"
        fca = dados / "raw" / "cadastro" / "sprint02" / f"fca_cia_aberta_{ano}.zip"
        for caminho, digest in ((dfp, digest_dfp), (fca, digest_fca)):
            if sha256(caminho) != digest:
                raise ValueError(f"Captura divergente do manifesto da Sprint 02: {caminho}")
        with ZipFile(dfp) as pacote_dfp, ZipFile(fca) as pacote_fca:
            exatas, setores = _ler_fca(pacote_fca, ano)
            chaves_dfp = _dfp_fatos(pacote_dfp, ano)
            resultados.extend(_indexar(
                pacote_dfp, ano, "DFP", digest_dfp, lambda chave, _: chave in chaves_dfp,
                lambda chave, _: _setor(chave[2], setores.get(chave[:2], [])),
            ))
            resultados.extend(_indexar(
                pacote_fca, ano, "FCA", digest_fca, lambda chave, id_doc: (chave, id_doc) in exatas,
                lambda chave, id_doc: exatas.get((chave, id_doc)) or _setor(chave[2], setores.get(chave[:2], [])),
            ))
    return resultados


def _ordem(doc: Documento) -> str:
    return hashlib.sha256(f"sprint04a-v1|{doc.formulario}|{doc.ID_DOC}".encode()).hexdigest()


def _estratificar(documentos: list[Documento], limite: int) -> list[Documento]:
    estratos = defaultdict(list)
    for doc in documentos:
        estratos[(doc.setor, doc.VERSAO, min(doc.n_versoes, 3))].append(doc)
    filas = [deque(sorted(grupo, key=_ordem)) for grupo in estratos.values()]
    filas = sorted(filas, key=lambda fila: _ordem(fila[0]))
    selecionados = []
    emissores = set()
    while filas and len(selecionados) < limite:
        for fila in filas:
            while fila:
                doc = fila.popleft()
                identidade = doc.CNPJ_CIA, doc.CD_CVM
                if identidade not in emissores:
                    emissores.add(identidade)
                    selecionados.append(doc)
                    break
            if len(selecionados) == limite:
                break
        filas = [fila for fila in filas if fila]
    return selecionados


def selecionar_amostra(documentos: list[Documento]) -> list[Documento]:
    """Separa lacunas, controles e versões comparáveis, alternando anos e formulários."""
    por_ano = defaultdict(list)
    for doc in documentos:
        por_ano[doc.ano].append(doc)
    filas = []
    for ano in sorted(por_ano):
        docs = por_ano[ano]
        cotas = (("DFP", ANTERIOR, 8), ("DFP", CONTROLE, 2), ("DFP", PAREADA, 1), ("FCA", ANTERIOR, 1), ("FCA", CONTROLE, 1))
        grupos = [
            _estratificar([doc for doc in docs if doc.formulario == tipo and doc.classe == classe and doc.LINK_DOC], cota)
            for tipo, classe, cota in cotas
        ]
        amostra = [grupo[i] for i in range(8) for grupo in grupos if i < len(grupo)]
        filas.append(amostra)
    # Alterna anos no começo da coleta e distribui DFP e FCA antes de ampliar o piloto.
    return [
        fila[(i + ordem) % len(fila)]
        for i in range(max(map(len, filas), default=0))
        for ordem, fila in enumerate(filas)
        if i < len(fila)
    ]


def _url_publica(url: str, id_doc: str) -> str:
    partes = urlsplit(url)
    consulta = parse_qs(partes.query)
    if (
        partes.scheme not in {"http", "https"} or partes.netloc.lower() not in HOSTS
        or partes.path.lower() != PAGINA or partes.fragment
        or not id_doc.isascii() or not id_doc.isdecimal()
        or consulta != {"CodigoInstituicao": ["1"], "NumeroSequencialDocumento": [id_doc]}
    ):
        raise ValueError("LINK_DOC não corresponde ao endereço público indexado para este documento.")
    return urlunsplit(("https", partes.netloc, partes.path, partes.query, ""))


class _SemRedirecionamento(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _adquirir(url: str, timeout: float, *, opener=None) -> tuple[bytes, dict]:
    instante = datetime.now(timezone.utc).isoformat(timespec="seconds")
    erros = (OSError, URLError, EOFError)
    opener = opener or build_opener(_SemRedirecionamento(), HTTPSHandler(context=ssl.create_default_context()))
    pedido = Request(url, headers={"User-Agent": "QuantDistressBrasil/0.1 pesquisa academica"})
    dados = bytearray()
    estado = {"DT_COLETA": instante, "http": None, "transporte": "erro_de_rede"}
    try:
        with opener.open(pedido, timeout=timeout) as resposta:
            estado.update(http=resposta.status, tipo_http=resposta.headers.get("Content-Type"))
            fim = time.monotonic() + timeout
            while len(dados) <= LIMITE_BYTES:
                if time.monotonic() >= fim:
                    estado["transporte"] = "tempo_total_excedido"
                    break
                try:
                    bloco = resposta.read1(min(64 * 1024, LIMITE_BYTES + 1 - len(dados)))
                except erros:
                    estado["transporte"] = "resposta_interrompida"
                    break
                if not bloco:
                    estado["transporte"] = "completo"
                    break
                dados.extend(bloco)
            if len(dados) > LIMITE_BYTES:
                estado["transporte"] = "limite_de_tamanho"
                dados = dados[:LIMITE_BYTES]
    except HTTPError as erro:
        estado.update(http=erro.code, transporte="restricao_de_acesso" if erro.code in {401, 403, 429} else "erro_http")
        erro.close()
    except erros:
        pass
    estado["bytes"] = len(dados)
    return bytes(dados), estado


def recuperar(doc: Documento, cache: Path, adquirir, pausa, *, repetir_falhas: bool = False) -> dict:
    """Retém bytes de arquivos, verifica cache e registra tentativas sem cabeçalhos privados."""
    from .historical_dfe import avaliar_conteudo

    try:
        url = _url_publica(doc.LINK_DOC, doc.ID_DOC)
    except ValueError as erro:
        return {"recuperacao": "vinculo_indice_invalido", "motivo": str(erro), "tentativas": []}
    chave = hashlib.sha256(url.encode()).hexdigest()
    pasta = cache / chave
    arquivo = pasta / "resposta.bin"
    meta = pasta / "coleta.json"
    if meta.is_file():
        registro = ler_json(meta)
        if registro["url_origem"] != url or (
            registro["sha256_resposta"] and (not arquivo.is_file() or sha256(arquivo) != registro["sha256_resposta"])
        ):
            raise ValueError(f"Cache documental divergente: {pasta}")
        if registro["sha256_resposta"] or not repetir_falhas or registro.get("restrita"):
            return registro
    tentativas = []
    for _ in range(2):
        pausa()
        conteudo, informacao = adquirir(url)
        tentativas.append(informacao)
        diagnostico = avaliar_conteudo(conteudo, doc, informacao)
        if (
            conteudo or informacao["http"] in {401, 403, 404, 429}
            or informacao["transporte"] not in {"erro_de_rede", "tempo_total_excedido", "erro_http"}
        ):
            break
    # O cache guarda somente payloads em formato reconhecível, não páginas de login ou erro.
    preservar = conteudo.startswith((b"PK\x03\x04", b"<?xml", b"<Xml"))
    registro = {
        **diagnostico,
        "url_origem": url,
        "DT_COLETA": tentativas[-1]["DT_COLETA"],
        "sha256_resposta": hashlib.sha256(conteudo).hexdigest() if preservar else None,
        "restrita": informacao["transporte"] == "restricao_de_acesso",
        "origem_coleta": "Empresas.NET",
        "tentativas": tentativas,
    }
    if pasta.is_dir():
        if preservar:
            arquivo.write_bytes(conteudo)
        gravar_json(meta, registro)
    else:
        cache.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".captura-", dir=cache) as temp:
            capturada = Path(temp)
            if preservar:
                (capturada / arquivo.name).write_bytes(conteudo)
            gravar_json(capturada / meta.name, registro)
            publicar(capturada, pasta)
    return registro


def _arquivos_preexistentes(arquivos: list[Path], docs: list[Documento], cache: Path) -> list[tuple[Documento, dict]]:
    """Incorpora prefixos já arquivados como evidência separada das tentativas atuais."""
    from .historical_dfe import avaliar_conteudo

    por_id = defaultdict(list)
    for doc in docs:
        por_id[doc.ID_DOC].append(doc)
    retrospectivos = []
    for arquivo in sorted(arquivos):
        id_doc = arquivo.stem.rsplit("-", 1)[-1]
        candidatos = por_id[id_doc]
        if len(candidatos) != 1:
            continue
        doc = candidatos[0]
        url = _url_publica(doc.LINK_DOC, doc.ID_DOC)
        if not arquivo.is_file() or arquivo.stat().st_size > LIMITE_BYTES:
            continue
        conteudo = arquivo.read_bytes()
        diagnostico = avaliar_conteudo(conteudo, doc, {"transporte": "arquivo_local_arquivado"})
        digest = hashlib.sha256(conteudo).hexdigest()
        if diagnostico.get("identidade_verificada"):
            destino = cache / "arquivo_legado" / digest
            if not destino.is_file():
                destino.parent.mkdir(parents=True, exist_ok=True)
                destino.write_bytes(conteudo)
            if sha256(destino) != digest:
                raise ValueError(f"Arquivo arquivado divergente: {destino}")
        retrospectivos.append((doc, {
            **diagnostico,
            "url_origem": url,
            "DT_COLETA": None,
            "DT_MODIFICACAO_ARQUIVO_ARQUIVADO": datetime.fromtimestamp(
                arquivo.stat().st_mtime, tz=timezone.utc,
            ).isoformat(timespec="seconds"),
            "sha256_resposta": digest,
            "origem_coleta": "arquivo_local_arquivado",
            "tentativas": [],
        }))
    return retrospectivos


def _gravar_csv(caminho: Path, linhas: list[dict], campos: list[str] | None = None) -> None:
    campos = campos or list(dict.fromkeys(campo for linha in linhas for campo in linha))
    with caminho.open("w", encoding="utf-8-sig", newline="") as fluxo:
        escritor = csv.DictWriter(fluxo, fieldnames=campos)
        escritor.writeheader()
        escritor.writerows(linhas)


def _resumir_cobertura(inventario: list[Documento], manifesto: list[dict]) -> list[dict]:
    selecao = defaultdict(list)
    for item in manifesto:
        selecao[item["formulario"], item["ID_DOC"]].append(item)
    grupos = defaultdict(Counter)
    chaves_contadas = set()
    for doc in inventario:
        identidade_periodo = (doc.ano, doc.formulario, doc.chave)
        if identidade_periodo in chaves_contadas:
            continue
        chaves_contadas.add(identidade_periodo)
        grupo = grupos[doc.ano, doc.formulario, doc.setor or "sem classificação", doc.CD_CVM, doc.CNPJ_CIA]
        grupo["N_CHAVES_INDICE"] += 1
        grupo["N_CHAVES_ANTERIORES_SEM_FATOS"] += doc.classe == ANTERIOR
        amostra = selecao[doc.formulario, doc.ID_DOC]
        grupo["N_AMOSTRA"] += any(item.get("origem_coleta") != "arquivo_local_arquivado" for item in amostra)
        grupo["N_DOCUMENTOS_TENTADOS"] += any(item.get("tentativas") for item in amostra)
        grupo["N_PACOTES_INTEGROS"] += any(item.get("pacote_integro") for item in amostra)
        grupo["N_IDENTIDADES_VERIFICADAS"] += any(item.get("identidade_verificada") for item in amostra)
        grupo["N_TEMPORAL_COMPROVADA"] += any(item.get("STATUS_TEMPORAL") == "comprovada" for item in amostra)
    return [
        dict(zip(("ANO", "FORMULARIO", "SETOR_FCA_DESCRITIVO", "CD_CVM", "CNPJ_CIA"), chave, strict=True), **contagens)
        for chave, contagens in sorted(grupos.items())
    ]


def executar(
    manifesto_painel: Path, dados: Path, saida: Path, *, timeout: float = 8, maximo: int | None = None,
    arquivos_preexistentes: list[Path] | None = None,
) -> dict:
    from .historical_dfe import reconciliar

    if saida.exists():
        raise FileExistsError(f"Escolha uma saída nova: {saida}")
    dados, saida = dados.resolve(), saida.resolve()
    inventario = inventariar(manifesto_painel, dados)
    amostra = selecionar_amostra(inventario)
    if maximo is not None:
        amostra = amostra[:maximo]
    manifestos, cache, anterior, interrupcao = [], dados / "raw" / "sprint04" / "documentos", None, None
    falhas_sucessivas = 0
    def pausa():
        nonlocal anterior
        if anterior is not None:
            time.sleep(max(0, anterior + 1.25 - time.monotonic()))
        anterior = time.monotonic()

    coletas = []
    for doc in amostra:
        if interrupcao:
            coleta = {"recuperacao": "nao_tentado_piloto_interrompido", "motivo": interrupcao, "tentativas": []}
        else:
            coleta = recuperar(doc, cache, partial(_adquirir, timeout=timeout), pausa)
            falhas_sucessivas = falhas_sucessivas + 1 if coleta["recuperacao"] == "erro_de_rede" else 0
            if coleta.get("restrita"):
                interrupcao = "O serviço respondeu com restrição de acesso ou frequência."
            elif falhas_sucessivas >= 15:
                interrupcao = "Quinze documentos consecutivos sem conexão útil, após retentativas."
        coletas.append((doc, coleta))
    coletas.extend(_arquivos_preexistentes(arquivos_preexistentes or [], inventario, cache))
    manifestos = [
        {
            **asdict(doc), **coleta, "DT_DIVULGACAO": None, "DT_DISPONIVEL": None, "EVIDENCIA_TEMPORAL": None,
            "STATUS_TEMPORAL": "informada_nao_verificada" if doc.DT_RECEB else "ausente",
        }
        for doc, coleta in coletas
    ]
    diferencas, contabilidades = reconciliar(manifestos, dados)
    resumo = {
        "chaves_dfp_anteriores_sem_fatos": len({doc.chave for doc in inventario if doc.formulario == "DFP" and doc.classe == ANTERIOR}),
        "chaves_fca_anteriores_sem_geral": len({doc.chave for doc in inventario if doc.formulario == "FCA" and doc.classe == ANTERIOR}),
        "documentos_amostrados": len(amostra),
        "documentos_tentados": sum(bool(item["tentativas"]) for item in manifestos),
        "tentativas_http": sum(len(item["tentativas"]) for item in manifestos),
        "pacotes_integros": sum(bool(item.get("pacote_integro")) for item in manifestos),
        "identidades_verificadas": sum(bool(item.get("identidade_verificada")) for item in manifestos),
        "origem_das_identidades_verificadas": dict(Counter(
            item["origem_coleta"] for item in manifestos if item.get("identidade_verificada")
        )),
        "documentos_arquivados_examinados": sum(item.get("origem_coleta") == "arquivo_local_arquivado" for item in manifestos),
        "interrupcao": interrupcao,
        "status_recuperacao": dict(Counter(item["recuperacao"] for item in manifestos)),
        "documentos_com_divulgacao_comprovada": 0,
        "controles_contabeis": dict(Counter(item["status"] for item in contabilidades)),
        "reconciliacao_contas": dict(Counter(item["status"] for item in diferencas)),
    }
    saida.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".piloto-04a-", dir=saida.parent) as pasta:
        temp = Path(pasta)
        _gravar_csv(temp / "manifesto_documentos.csv", [
            {k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v for k, v in item.items()}
            for item in manifestos
        ])
        _gravar_csv(temp / "cobertura_temporal.csv", _resumir_cobertura(inventario, manifestos))
        _gravar_csv(temp / "reconciliacao_contas.csv", diferencas)
        _gravar_csv(temp / "controles_patrimoniais.csv", contabilidades)
        _gravar_csv(temp / "lacunas_dfp.csv", [
            asdict(doc) for doc in inventario if doc.formulario == "DFP" and doc.classe == ANTERIOR
        ])
        resumo["sha256_saidas"] = {p.name: sha256(p) for p in sorted(temp.iterdir())}
        gravar_json(temp / "resumo.json", resumo)
        temp.rename(saida)
    return resumo


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifesto", type=Path, default=Path("data/processed/sprint02/manifesto.json"))
    parser.add_argument("--dados", type=Path, default=Path("data"))
    parser.add_argument("--saida", type=Path, default=Path("outputs/sprint04/documentos"))
    parser.add_argument("--timeout", type=float, default=8)
    parser.add_argument("--maximo", type=int)
    parser.add_argument("--arquivo-preexistente", type=Path, nargs="*", default=[])
    args = parser.parse_args()
    if not 1 <= args.timeout <= 30 or (args.maximo is not None and args.maximo < 1):
        parser.error("O timeout precisa estar entre 1 e 30 segundos e o máximo precisa ser positivo.")
    resumo = executar(
        args.manifesto, args.dados, args.saida, timeout=args.timeout, maximo=args.maximo,
        arquivos_preexistentes=args.arquivo_preexistente,
    )
    print(json.dumps(resumo, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
