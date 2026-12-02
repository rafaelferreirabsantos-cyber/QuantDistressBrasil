"""Descoberta independente de scores nos índices CSV do IPE da CVM."""

import csv
import re
import unicodedata
from datetime import date
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile

from quantdistress.data._snapshot import sha256

PADROES = {
    "pedido_rj": r"\b(?:pedido|ajuizamento|peticao inicial).{0,80}\b(?:recuperacao judicial|rj)\b",
    "recuperacao_judicial": r"\b(?:recuperacao judicial|plano de recuperacao|rj)\b",
    "recuperacao_extrajudicial": r"\brecuperacao extrajudicial\b",
    "falencia": r"\b(?:auto)?falencia\b",
    "inadimplencia": r"\b(?:inadimplemento|inadimplencia|default)\b",
    "covenant": r"\b(?:covenants?|obrigacoes financeiras contratuais)\b",
    "reestruturacao": r"\b(?:renegociacao|reestruturacao|alongamento)\b.{0,45}\b(?:financeira|dividas?|passivos?)\b",
    "standstill": r"\bstandstill\b",
    "conversao_divida": r"\b(?:conversao|capitalizacao)\b.{0,45}\b(?:dividas?|creditos?)\b",
    "desalavancagem": r"\bdesalavancagem\b",
    "procedimento_exterior": r"\bchapter\s*(?:11|15)\b",
}
PADROES = {tag: re.compile(padrao) for tag, padrao in PADROES.items()}
CONTEXTO = (
    ("possivel_negacao", re.compile(r"\b(?:nao (?:houve|ajuizou|protocolou)|nega|inexistencia)\b")),
    ("possivel_hipotese", re.compile(r"\b(?:hipotese|possibilidade|se vier a|poderia)\b")),
    ("possivel_terceiro", re.compile(r"\b(?:subsidiarias?|controladas?|spe|terceiros?)\b")),
    ("possivel_acompanhamento", re.compile(r"\b(?:atualizacao|andamento|ratificacao|aditamento|prorrogacao)\b")),
    ("possivel_retrospectivo", re.compile(r"\b(?:anteriormente|historico|retrospectiva)\b")),
)
CAMPOS_IPE = (
    "Codigo_CVM", "CNPJ_Companhia", "Nome_Companhia", "Categoria", "Tipo", "Especie", "Assunto",
    "Data_Entrega", "Data_Referencia", "Protocolo_Entrega", "Link_Download",
)


def _normalizar(texto: str) -> str:
    return "".join(
        caractere for caractere in unicodedata.normalize("NFKD", texto.casefold())
        if not unicodedata.combining(caractere)
    )


def triar_texto(texto: str) -> tuple[list[str], list[str]]:
    normalizado = _normalizar(texto)
    return (
        [tag for tag, padrao in PADROES.items() if padrao.search(normalizado)],
        [contexto for contexto, padrao in CONTEXTO if padrao.search(normalizado)],
    )


def _identificadores(linha: dict) -> tuple[str | None, str | None]:
    cvm = linha["Codigo_CVM"].strip()
    cnpj = re.sub(r"[./-]", "", linha["CNPJ_Companhia"].strip())
    return (
        cvm.zfill(6) if re.fullmatch(r"[0-9]{1,6}", cvm) else None,
        cnpj if re.fullmatch(r"[0-9]{14}", cnpj) else None,
    )


def _dia_valido(campo: str) -> str | None:
    if campo:
        try:
            return date.fromisoformat(campo.strip()).isoformat()
        except ValueError:
            return None
    return None


def descoberta_ipe(arquivo: Path) -> tuple[dict, list[dict]]:
    """Leitura integral de um índice, mantendo entrega e divulgação separadas."""
    nome = re.fullmatch(r"ipe_cia_aberta_([0-9]{4})\.zip", arquivo.name)
    if not nome:
        raise ValueError(f"Nome de ZIP IPE desconhecido: {arquivo.name}")
    ano = int(nome[1])
    membro = f"{arquivo.stem}.csv"
    candidatos = []
    entregas = []
    linhas = 0
    with ZipFile(arquivo) as pacote, TextIOWrapper(pacote.open(membro), encoding="latin-1", newline="") as fonte:
        leitor = csv.DictReader(fonte, delimiter=";")
        if not set(CAMPOS_IPE).issubset(leitor.fieldnames or []):
            raise ValueError(f"Índice IPE sem colunas obrigatórias no ZIP: {arquivo.name}")
        for linhas, dados in enumerate(leitor, start=1):
            if None in dados or any(dados[chave] is None for chave in CAMPOS_IPE):
                raise ValueError(f"Registro IPE com colunas incompatíveis no ZIP {arquivo.name}: {linhas}")
            entrega = _dia_valido(dados["Data_Entrega"])
            if entrega:
                entregas.append(entrega)
            tags, contexto = triar_texto(" ".join(dados[campo] for campo in ("Assunto", "Categoria", "Tipo", "Especie")))
            if not tags:
                continue
            cvm, cnpj = _identificadores(dados)
            candidatos.append({
                "ANO_ARQUIVO": ano, "REGISTRO_INDICE": linhas, "CD_CVM": cvm, "CNPJ_CIA": cnpj,
                "NOME_EMPRESARIAL": dados["Nome_Companhia"], "CATEGORIA_IPE": dados["Categoria"],
                "DT_ENTREGA_IPE": entrega, "DT_REFER_IPE": _dia_valido(dados["Data_Referencia"]),
                "PROTOCOLO_IPE": dados["Protocolo_Entrega"], "URL": dados["Link_Download"],
                "TAGS_TRIAGEM": "|".join(tags), "CONTEXTO_TRIAGEM": "|".join(contexto),
                "STATUS_CONFIRMACAO": "candidato_a_revisao" if cvm and cnpj else "ambiguo",
                "STATUS_REVISAO_HUMANA": "pendente",
            })
    inventario = {
        "ano_arquivo": ano, "arquivo": arquivo.name, "sha256": sha256(arquivo), "registros": linhas,
        "url": f"https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/IPE/DADOS/{arquivo.name}",
        "candidatos": len(candidatos), "primeira_entrega": min(entregas, default=None),
        "ultima_entrega": max(entregas, default=None), "registros_sem_entrega_valida": linhas - len(entregas),
    }
    return inventario, candidatos
