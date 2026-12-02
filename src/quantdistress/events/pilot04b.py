"""Publica a base piloto e a fila documental da Sprint 04B."""

import argparse
import csv
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile

from quantdistress.data._snapshot import gravar_json, ler_json, sha256

from .discovery import descoberta_ipe
from .taxonomy import EVENTO_PRIMARIO, PRIMEIRA_NO_ESCOPO, consolidar_evidencias


def _gravar_csv(caminho: Path, linhas: list[dict], *, campos_vazios: tuple = ()) -> None:
    colunas = list(dict.fromkeys(campo for linha in linhas for campo in linha))
    with caminho.open("w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.DictWriter(arquivo, colunas or campos_vazios, lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(linhas)


def _cobertura(eventos: list[dict], capturas: list[dict]) -> dict:
    primarios = [
        item for item in eventos
        if item["TIPO_EVENTO"] == EVENTO_PRIMARIO and item["STATUS_CONFIRMACAO"] == "confirmado"
        and item["STATUS_PRIMEIRA_DIVULGACAO"] == PRIMEIRA_NO_ESCOPO
        and item["STATUS_EPISODIO"] == "confirmado"
    ]
    trilhas = {(item["CD_CVM"], item["CNPJ_CIA"]) for item in eventos if item.get("CD_CVM") and item.get("CNPJ_CIA")}
    return {
        "capturas_ipe": capturas,
        "registros": len(eventos),
        "identidades_cvm_cnpj": len(trilhas),
        "emissores_cvm": len({cvm for cvm, _ in trilhas}),
        "por_status": dict(sorted(Counter(item["STATUS_CONFIRMACAO"] for item in eventos).items())),
        "por_tipo": dict(sorted(Counter(item["TIPO_EVENTO"] for item in eventos).items())),
        "por_ano_divulgacao": dict(sorted(Counter(
            item["DT_DIVULGACAO_PUBLICA"][:4] for item in eventos if item.get("DT_DIVULGACAO_PUBLICA")
        ).items())),
        "por_tipo_fonte": dict(sorted(Counter(item["TIPO_FONTE"] for item in eventos).items())),
        "por_status_revisao": dict(sorted(Counter(item["STATUS_REVISAO_HUMANA"] for item in eventos).items())),
        "pedidos_com_episodio_e_primeira_divulgacao_no_escopo": len(primarios),
        "ultima_entrega_indexada": max(
            (item["ultima_entrega"] for item in capturas if item.get("ultima_entrega")), default=None,
        ),
        "ultima_divulgacao_comprovada_no_piloto": max(
            (item["DT_DIVULGACAO_PUBLICA"] for item in eventos if item.get("DT_DIVULGACAO_PUBLICA")), default=None,
        ),
        "acompanhamento_por_emissor_comprovado_ate": None,
    }


def executar(base: Path, arquivos_ipe: list[Path], destino: Path) -> Path:
    """Gera saídas locais a partir da curadoria e de índices oficiais já coletados."""
    if destino.exists():
        raise FileExistsError(f"Escolha um destino novo: {destino}")
    hash_base = sha256(base)
    eventos = consolidar_evidencias(ler_json(base)["eventos"])
    inventario = []
    candidatos = []
    hashes_indices = {}
    for arquivo in sorted(arquivos_ipe):
        hashes_indices[arquivo] = sha256(arquivo)
        captura, sugestoes = descoberta_ipe(arquivo)
        if captura["sha256"] != hashes_indices[arquivo]:
            raise ValueError(f"O índice IPE foi modificado durante a leitura: {arquivo}")
        if any(item["ano_arquivo"] == captura["ano_arquivo"] for item in inventario):
            raise ValueError(f"Apenas uma captura IPE por ano: {arquivo.name}")
        inventario.append(captura)
        candidatos.extend(sugestoes)

    fila = [
        evento for evento in eventos
        if evento["STATUS_REVISAO_HUMANA"] != "concluida"
    ]
    destino = destino.resolve()
    destino.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".eventos04-", dir=destino.parent) as pasta:
        temporario = Path(pasta)
        gravar_json(temporario / "eventos.json", {"protocolo": "04b.1", "eventos": eventos})
        _gravar_csv(temporario / "eventos.csv", eventos, campos_vazios=("EVENT_ID",))
        _gravar_csv(temporario / "fila_revisao.csv", fila, campos_vazios=("EVENT_ID", "STATUS_REVISAO_HUMANA"))
        _gravar_csv(temporario / "descoberta_ipe.csv", candidatos, campos_vazios=("PROTOCOLO_IPE", "STATUS_CONFIRMACAO"))
        gravar_json(temporario / "cobertura_eventos.json", _cobertura(eventos, inventario))
        if hash_base != sha256(base):
            raise ValueError("A curadoria foi modificada durante a execução.")
        if any(sha256(arquivo) != digest for arquivo, digest in hashes_indices.items()):
            raise ValueError("Um índice IPE foi modificado durante a execução.")
        gravar_json(temporario / "manifesto.json", {
            "protocolo": "04b.1", "sha256_base_curada": hash_base,
            "sha256_indices_ipe": {arquivo.name: digest for arquivo, digest in hashes_indices.items()},
            "sha256_saidas": {arquivo.name: sha256(arquivo) for arquivo in sorted(temporario.iterdir())},
        })
        temporario.rename(destino)
    return destino


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=Path("docs/pilotos/sprint-04b-eventos.json"))
    parser.add_argument("--ipe", type=Path, nargs="*", default=[])
    parser.add_argument("--saida", type=Path, default=Path("outputs/sprint04/eventos"))
    args = parser.parse_args()
    try:
        destino = executar(args.base, args.ipe, args.saida)
    except (OSError, ValueError, KeyError, BadZipFile) as erro:
        parser.exit(1, f"Falha na execução da Sprint 04B: {erro}\n")
    print(destino)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
