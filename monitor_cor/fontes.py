"""Consulta e validação dos dados publicados pelo COR-Rio.

Os endpoints abaixo não são uma API documentada: são os que a página inicial
de https://cor.rio/ usa para exibir os banners de estágio e de calor. Por isso
toda resposta é validada com rigor; se o formato mudar, preferimos falhar
(e avisar o administrador) a disparar um alerta errado para a rede.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass

URL_ESTAGIO = "https://appcor.cor-rio.work/estagio_cidade"
URL_CALOR = "https://appcor.cor-rio.work/calor_api"

# Identificação genérica: não expõe quem opera o monitor.
USER_AGENT = "monitor-cor-rio/1.0"
TIMEOUT_SEGUNDOS = 20

# O COR trabalha com 5 estágios operacionais (ver PADRAO_ESTAGIO) e 5 níveis de
# calor. Valores fora disso indicam mudança de formato, não um alerta real.
FAIXA_CALOR = range(1, 6)

TAMANHO_MAX_TEXTO = 500

PADRAO_ESTAGIO = re.compile(r"est[áa]gio\s+([1-5])", re.IGNORECASE)


class FonteIndisponivel(Exception):
    """A fonte não respondeu ou respondeu em formato inesperado."""


@dataclass(frozen=True)
class Estagio:
    numero: int
    nome: str
    inicio: str | None
    mensagem: str


@dataclass(frozen=True)
class NivelCalor:
    nivel: int
    atualizado_em: str | None


def _baixar_json(url: str) -> object:
    requisicao = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(requisicao, timeout=TIMEOUT_SEGUNDOS) as resposta:
            if resposta.status != 200:
                raise FonteIndisponivel(f"{url} respondeu HTTP {resposta.status}")
            return json.loads(resposta.read(64 * 1024).decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError) as erro:
        raise FonteIndisponivel(f"{url} inacessível: {erro}") from erro
    except (json.JSONDecodeError, UnicodeDecodeError) as erro:
        raise FonteIndisponivel(f"{url} não devolveu JSON válido") from erro


def _inteiro_na_faixa(valor: object, faixa: range, campo: str) -> int:
    # bool é subclasse de int em Python; excluímos explicitamente.
    if isinstance(valor, bool) or not isinstance(valor, int) or valor not in faixa:
        raise FonteIndisponivel(f"campo '{campo}' com valor inesperado: {valor!r}")
    return valor


def _texto_opcional(valor: object, campo: str) -> str:
    if valor is None:
        return ""
    if not isinstance(valor, str):
        raise FonteIndisponivel(f"campo '{campo}' não é texto")
    return valor.strip()[:TAMANHO_MAX_TEXTO]


def interpretar_estagio(dados: object) -> Estagio:
    """Valida a resposta de /estagio_cidade e devolve um Estagio."""
    if not isinstance(dados, dict):
        raise FonteIndisponivel("resposta de estágio não é um objeto JSON")
    # O número vem do texto, como faz o próprio site do COR. O campo "id" NÃO é
    # o estágio: em 19/12/2026 a cidade foi ao Estágio 2 e ele continuou em 1.
    nome = _texto_opcional(dados.get("estagio"), "estagio")
    encontrado = PADRAO_ESTAGIO.fullmatch(nome)
    if encontrado is None:
        raise FonteIndisponivel(f"campo 'estagio' com valor inesperado: {nome[:40]!r}")
    numero = int(encontrado.group(1))
    inicio = _texto_opcional(dados.get("inicio"), "inicio") or None
    mensagem = " ".join(
        parte
        for parte in (
            _texto_opcional(dados.get("mensagem"), "mensagem"),
            _texto_opcional(dados.get("mensagem2"), "mensagem2"),
        )
        if parte
    )
    return Estagio(numero=numero, nome=nome, inicio=inicio, mensagem=mensagem)


def interpretar_calor(dados: object) -> NivelCalor:
    """Valida a resposta de /calor_api e devolve um NivelCalor."""
    if not isinstance(dados, dict):
        raise FonteIndisponivel("resposta de calor não é um objeto JSON")
    nivel = _inteiro_na_faixa(dados.get("nivel"), FAIXA_CALOR, "nivel")
    atualizado_em = _texto_opcional(dados.get("updated_at"), "updated_at") or None
    return NivelCalor(nivel=nivel, atualizado_em=atualizado_em)


def consultar_estagio() -> Estagio:
    return interpretar_estagio(_baixar_json(URL_ESTAGIO))


def consultar_calor() -> NivelCalor:
    return interpretar_calor(_baixar_json(URL_CALOR))
