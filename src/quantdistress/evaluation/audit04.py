"""Audita cortes anuais nos pilotos documentais da Sprint 04, sem estimar scores ou desfechos."""

import argparse
import csv
from collections import Counter
from collections.abc import Iterable
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from quantdistress.data._snapshot import gravar_json, ler_json, sha256
from quantdistress.data.point_in_time import (
    DocumentoTemporal, Identidade, avaliar_disponibilidade, setores_as_of,
)
from quantdistress.events.taxonomy import validar_evento

from .integration04 import avaliar_ocorrencia, congelar_insumos, estado_no_corte, marcos_confirmados


ANOS_EXERCICIO = range(2019, 2026)
INICIO_HISTORICO_DIAGNOSTICO = date(2018, 1, 1)
CAMPOS_DOCUMENTOS = (
    "ano", "formulario", "CD_CVM", "CNPJ_CIA", "DT_REFER", "VERSAO", "ID_DOC", "DT_RECEB",
    "STATUS_TEMPORAL", "DT_DIVULGACAO", "DT_DISPONIVEL", "EVIDENCIA_TEMPORAL",
)
CAMPOS_DIAGNOSTICO_EVENTOS = (
    "ANO_EXERCICIO", "CORTE", "CD_CVM", "CNPJ_CIA", "ESTADO_NO_CORTE", "MULTIPLOS_EPISODIOS",
    "N_MARCOS_PREVIOS", "N_MARCOS_DIA_CORTE", "N_MARCOS_POSTERIORES",
    "OCORRENCIA_12_MESES", "FIM_HORIZONTE", "ACOMPANHAMENTO_VERIFICADO_ATE",
)


def _conferir_saida(arquivo: Path, manifesto: Path) -> tuple[str, str]:
    esperado = ler_json(manifesto)["sha256_saidas"][arquivo.name]
    atual = sha256(arquivo)
    if atual != esperado:
        raise ValueError(f"SHA-256 divergente do manifesto de origem: {arquivo}")
    return atual, sha256(manifesto)


def _documentos_do_piloto(caminho: Path) -> tuple[DocumentoTemporal, ...]:
    documentos = []
    with caminho.open(encoding="utf-8-sig", newline="") as arquivo:
        leitor = csv.DictReader(arquivo)
        if not set(CAMPOS_DOCUMENTOS) <= set(leitor.fieldnames or ()):
            raise ValueError(f"Campos obrigatórios ausentes no manifesto documental: {caminho}")
        for linha in leitor:
            if any(linha[campo] for campo in ("DT_DIVULGACAO", "DT_DISPONIVEL", "EVIDENCIA_TEMPORAL")):
                raise ValueError(
                    "O manifesto de recuperação não é um registro de curadoria da publicação. "
                    f"Submeta a evidência da versão {linha['ID_DOC']} à validação temporal."
                )
            documento = DocumentoTemporal(
                identidade=Identidade(linha["CD_CVM"], linha["CNPJ_CIA"]),
                formulario=linha["formulario"],
                dt_refer=date.fromisoformat(linha["DT_REFER"]),
                versao=int(linha["VERSAO"]),
                id_documento=linha["ID_DOC"],
                dt_receb=date.fromisoformat(linha["DT_RECEB"]) if linha["DT_RECEB"] else None,
                dt_coleta=datetime.fromisoformat(linha["DT_COLETA"]) if linha.get("DT_COLETA") else None,
                sha256=linha.get("sha256_membro") if linha.get("identidade_verificada") == "True" else None,
            )
            if avaliar_disponibilidade(documento).status_temporal != linha["STATUS_TEMPORAL"]:
                raise ValueError(f"Classe temporal incompatível no manifesto: {documento.id_documento}")
            documentos.append(documento)
    return tuple(documentos)


def _gravar_csv(caminho: Path, linhas: list[dict], campos: Iterable[str]) -> None:
    with caminho.open("w", encoding="utf-8-sig", newline="") as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=campos, lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(linhas)


def auditar(documentos: Path, eventos: Path, saida: Path) -> Path:
    """Verifica a proveniência dos pilotos e publica diagnósticos de cobertura."""
    saida = saida.resolve()
    if saida.exists():
        raise FileExistsError(f"Escolha uma saída nova: {saida}")
    resumo_docs = documentos.with_name("resumo.json")
    manifesto_eventos = eventos.with_name("manifesto.json")
    hash_docs, hash_resumo_docs = _conferir_saida(documentos, resumo_docs)
    hash_eventos, hash_manifesto_eventos = _conferir_saida(eventos, manifesto_eventos)
    documentos_piloto = _documentos_do_piloto(documentos)

    # O inventário de recuperação não fornece indicadores versionados e auditados.
    cobertura_cortes = []
    for ano in ANOS_EXERCICIO:
        corte = date(ano + 1, 6, 30)
        congelados = congelar_insumos(documentos_piloto, (), corte)
        selecao = congelados.selecao
        selecionados = [doc for doc in selecao.documentos if doc.dt_refer.year == ano]
        dfps = [doc for doc in selecionados if doc.formulario == "DFP"]
        candidatos = [doc for doc in documentos_piloto if doc.dt_refer.year == ano]
        cobertura_cortes.append({
            "ANO_EXERCICIO": ano,
            "CORTE": corte.isoformat(),
            "N_DFP_AMOSTRADOS": sum(doc.formulario == "DFP" for doc in candidatos),
            "N_FCA_AMOSTRADOS": sum(doc.formulario == "FCA" for doc in candidatos),
            "N_IDENTIDADES_AMOSTRADAS": len({doc.identidade for doc in candidatos}),
            "N_DFP_AS_OF": len(dfps),
            "N_FCA_AS_OF": sum(doc.formulario == "FCA" for doc in selecionados),
            "N_IDENTIDADES_DFP_FCA_AS_OF": len({
                doc.identidade for doc in dfps if doc.identidade in setores_as_of(selecao, doc.dt_refer)
            }),
            "N_REFERENCIAS_UTILIZAVEIS": sum(
                ref.situacao == "utilizavel" for _, ref in congelados.referencias
            ),
        })

    # Diagnóstico do piloto de eventos separado do universo contábil no corte.
    registros = ler_json(eventos)["eventos"]
    for item in registros:
        validar_evento(item)
    marcos = marcos_confirmados(registros)
    diagnostico_eventos = []
    for linha in cobertura_cortes:
        corte = date.fromisoformat(linha["CORTE"])
        for identidade in sorted({marco.identidade for marco in marcos}):
            trilha = tuple(marco for marco in marcos if marco.identidade == identidade)
            estado = estado_no_corte(
                identidade, corte, trilha, inicio_historico_exigido=INICIO_HISTORICO_DIAGNOSTICO,
            )
            ocorrencia = avaliar_ocorrencia(estado, trilha)
            diagnostico_eventos.append(dict(zip(CAMPOS_DIAGNOSTICO_EVENTOS, (
                linha["ANO_EXERCICIO"], linha["CORTE"], identidade.cvm, identidade.cnpj,
                estado.situacao, estado.multiplo, len(estado.eventos_anteriores),
                sum(m.divulgacao == corte for m in trilha), sum(m.divulgacao > corte for m in trilha),
                ocorrencia.situacao, ocorrencia.fim_horizonte.isoformat(), ocorrencia.acompanhamento_ate,
            ), strict=True)))

    saida.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".auditoria04-", dir=saida.parent) as pasta:
        temporario = Path(pasta)
        _gravar_csv(temporario / "cobertura_cortes.csv", cobertura_cortes, tuple(cobertura_cortes[0]))
        _gravar_csv(temporario / "diagnostico_eventos_cortes.csv", diagnostico_eventos, CAMPOS_DIAGNOSTICO_EVENTOS)
        gravar_json(temporario / "resumo.json", {
            "protocolo": "04-auditoria-pilotos.1",
            "cortes": len(cobertura_cortes),
            "registros_do_manifesto_documental": len(documentos_piloto),
            "documentos_por_status_temporal": dict(sorted(Counter(
                avaliar_disponibilidade(doc).status_temporal.value for doc in documentos_piloto
            ).items())),
            "marcos_confirmados_com_data_publica_no_protocolo": len(marcos),
            "observacoes_por_estado_no_corte": dict(sorted(Counter(
                linha["ESTADO_NO_CORTE"] for linha in diagnostico_eventos
            ).items())),
            "identidades_dfp_fca_as_of_por_corte": {
                linha["CORTE"]: linha["N_IDENTIDADES_DFP_FCA_AS_OF"] for linha in cobertura_cortes
            },
            "acompanhamento_continuo_verificado": False,
            "scores_historicos_gerados": 0,
            "rotulos_binarios_gerados": 0,
        })
        entradas = {
            "manifesto_documentos": (documentos, hash_docs),
            "resumo_documentos": (resumo_docs, hash_resumo_docs),
            "eventos": (eventos, hash_eventos),
            "manifesto_eventos": (manifesto_eventos, hash_manifesto_eventos),
        }
        if any(sha256(caminho) != digest for caminho, digest in entradas.values()):
            raise ValueError("Uma entrada do piloto foi alterada durante a auditoria.")
        gravar_json(temporario / "manifesto.json", {
            "protocolo": "04-auditoria-pilotos.1",
            "sha256_entradas": {nome: digest for nome, (_, digest) in entradas.items()},
            "sha256_saidas": {arquivo.name: sha256(arquivo) for arquivo in sorted(temporario.iterdir())},
        })
        temporario.rename(saida)
    return saida


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--documentos", type=Path, default=Path("outputs/sprint04/documentos/manifesto_documentos.csv"),
    )
    parser.add_argument("--eventos", type=Path, default=Path("outputs/sprint04/eventos/eventos.json"))
    parser.add_argument("--saida", type=Path, default=Path("outputs/sprint04/integracao"))
    args = parser.parse_args()
    try:
        destino = auditar(args.documentos, args.eventos, args.saida)
    except (OSError, ValueError, KeyError) as erro:
        parser.exit(1, f"Falha na auditoria dos cortes da Sprint 04: {erro}\n")
    print(destino)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
