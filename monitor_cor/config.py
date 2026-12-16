"""Leitura da configuração a partir de variáveis de ambiente.

No GitHub Actions, todas vêm de Secrets do repositório. Nenhum valor real
(identificadores do tenant, lista de e-mails) deve ficar no código ou em
arquivos versionados. Não há senha: a autenticação no Microsoft Graph usa a
credencial federada do próprio GitHub Actions (ver envio.py).
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

# Allowlist simples de formato de e-mail; não pretende cobrir toda a RFC 5322,
# só barrar erros de digitação e entradas que não sejam endereços.
_PADRAO_EMAIL = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
# IDs do Entra (tenant e aplicativo) são GUIDs. Validar o formato também
# impede que um valor malformado altere a URL do endpoint de token.
_PADRAO_GUID = re.compile(r"^[0-9a-fA-F]{8}-([0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}$")


class ConfigInvalida(Exception):
    """Configuração ausente ou mal formada. A mensagem nunca contém e-mails."""


@dataclass(frozen=True)
class ConfigGraph:
    tenant_id: str
    client_id: str
    remetente: str  # caixa compartilhada de onde os alertas saem


@dataclass(frozen=True)
class Config:
    graph: ConfigGraph | None  # None apenas em modo teste
    destinatarios: tuple[str, ...]
    email_admin: str | None
    modo_teste: bool
    caminho_estado: Path
    tamanho_lote: int


def _lista_emails(bruto: str, nome_variavel: str) -> tuple[str, ...]:
    # Aceita separação por vírgula, ponto e vírgula ou quebra de linha.
    itens = [e.strip() for e in re.split(r"[,;\n]", bruto) if e.strip()]
    invalidos = sum(1 for e in itens if not _PADRAO_EMAIL.match(e))
    if invalidos:
        # Informa só a quantidade, para não vazar endereços em logs.
        raise ConfigInvalida(f"{nome_variavel}: {invalidos} endereço(s) em formato inválido")
    # Remove duplicados sem diferenciar maiúsculas, preservando a ordem.
    vistos: set[str] = set()
    unicos = []
    for e in itens:
        chave = e.lower()
        if chave not in vistos:
            vistos.add(chave)
            unicos.append(e)
    return tuple(unicos)


def _guid(env: dict[str, str], nome: str) -> str:
    valor = env.get(nome, "").strip()
    if not _PADRAO_GUID.match(valor):
        raise ConfigInvalida(f"{nome} deve ser um GUID (ex.: 00000000-0000-0000-0000-000000000000)")
    return valor


def carregar_config(env: dict[str, str] | None = None) -> Config:
    env = dict(os.environ) if env is None else env
    modo_teste = env.get("MODO_TESTE", "").strip() == "1"

    destinatarios = _lista_emails(env.get("EMAIL_DESTINATARIOS", ""), "EMAIL_DESTINATARIOS")
    admin = _lista_emails(env.get("EMAIL_ADMIN", ""), "EMAIL_ADMIN")
    if len(admin) > 1:
        raise ConfigInvalida("EMAIL_ADMIN deve ter um único endereço")

    graph = None
    if not modo_teste:
        faltando = [
            v for v in ("MS_TENANT_ID", "MS_CLIENT_ID", "EMAIL_REMETENTE") if not env.get(v, "").strip()
        ]
        if faltando:
            raise ConfigInvalida("variáveis ausentes: " + ", ".join(faltando))
        if not destinatarios:
            raise ConfigInvalida("EMAIL_DESTINATARIOS está vazio")
        remetente = _lista_emails(env["EMAIL_REMETENTE"], "EMAIL_REMETENTE")
        if len(remetente) != 1:
            raise ConfigInvalida("EMAIL_REMETENTE deve ter um único endereço")
        graph = ConfigGraph(
            tenant_id=_guid(env, "MS_TENANT_ID"),
            client_id=_guid(env, "MS_CLIENT_ID"),
            remetente=remetente[0],
        )

    try:
        tamanho_lote = int(env.get("TAMANHO_LOTE", "50"))
    except ValueError as erro:
        raise ConfigInvalida("TAMANHO_LOTE deve ser um número") from erro
    if not 1 <= tamanho_lote <= 100:
        raise ConfigInvalida("TAMANHO_LOTE deve ficar entre 1 e 100")

    return Config(
        graph=graph,
        destinatarios=destinatarios,
        email_admin=admin[0] if admin else None,
        modo_teste=modo_teste,
        caminho_estado=Path(env.get("CAMINHO_ESTADO", "estado/estado.json")),
        tamanho_lote=tamanho_lote,
    )
