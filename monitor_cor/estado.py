"""Persistência do último valor observado.

O arquivo de estado é versionado no próprio repositório (o workflow faz commit
quando ele muda). Ele não contém dados pessoais: só estágio, nível de calor,
horários e o registro de falhas da fonte.
"""

from __future__ import annotations

import json
import os
from pathlib import Path


def ler_estado(caminho: Path) -> dict:
    if not caminho.exists():
        return {}
    with caminho.open(encoding="utf-8") as arquivo:
        dados = json.load(arquivo)
    if not isinstance(dados, dict):
        raise ValueError(f"{caminho} não contém um objeto JSON")
    return dados


def salvar_estado(caminho: Path, estado: dict) -> None:
    """Grava de forma atômica, para não deixar o arquivo pela metade."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    temporario = caminho.with_suffix(".tmp")
    with temporario.open("w", encoding="utf-8", newline="\n") as arquivo:
        json.dump(estado, arquivo, ensure_ascii=False, indent=2, sort_keys=True)
        arquivo.write("\n")
    os.replace(temporario, caminho)
