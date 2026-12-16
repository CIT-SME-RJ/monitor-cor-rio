"""Leitura da configuração a partir de variáveis de ambiente.

No GitHub Actions, todas vêm de Secrets do repositório. Nenhum valor real
(senha, lista de e-mails) deve ficar no código ou em arquivos versionados.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

# Allowlist simples de formato de e-mail; não pretende cobrir toda a RFC 5322,
# só barrar erros de digitação e entradas que não sejam endereços.
_PADRAO_EMAIL = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


class ConfigInvalida(Exception):
    """Configuração ausente ou mal formada. A mensagem nunca contém e-mails."""


@dataclass(frozen=True)
class ConfigSmtp:
    host: str
    porta: int
    usuario: str
    senha: str
    remetente: str


@dataclass(frozen=True)
class Config:
    smtp: ConfigSmtp | None  # None apenas em modo teste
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


def carregar_config(env: dict[str, str] | None = None) -> Config:
    env = dict(os.environ) if env is None else env
    modo_teste = env.get("MODO_TESTE", "").strip() == "1"

    destinatarios = _lista_emails(env.get("EMAIL_DESTINATARIOS", ""), "EMAIL_DESTINATARIOS")
    admin = _lista_emails(env.get("EMAIL_ADMIN", ""), "EMAIL_ADMIN")
    if len(admin) > 1:
        raise ConfigInvalida("EMAIL_ADMIN deve ter um único endereço")

    smtp = None
    obrigatorias = ("SMTP_HOST", "SMTP_USUARIO", "SMTP_SENHA", "EMAIL_REMETENTE")
    if not modo_teste:
        faltando = [v for v in obrigatorias if not env.get(v, "").strip()]
        if faltando:
            raise ConfigInvalida("variáveis ausentes: " + ", ".join(faltando))
        if not destinatarios:
            raise ConfigInvalida("EMAIL_DESTINATARIOS está vazio")
        try:
            porta = int(env.get("SMTP_PORTA", "587"))
        except ValueError as erro:
            raise ConfigInvalida("SMTP_PORTA deve ser um número") from erro
        if porta not in (465, 587):
            raise ConfigInvalida("SMTP_PORTA deve ser 465 (SSL) ou 587 (STARTTLS)")
        remetente = _lista_emails(env["EMAIL_REMETENTE"], "EMAIL_REMETENTE")
        smtp = ConfigSmtp(
            host=env["SMTP_HOST"].strip(),
            porta=porta,
            usuario=env["SMTP_USUARIO"].strip(),
            senha=env["SMTP_SENHA"],
            remetente=remetente[0],
        )

    try:
        tamanho_lote = int(env.get("TAMANHO_LOTE", "50"))
    except ValueError as erro:
        raise ConfigInvalida("TAMANHO_LOTE deve ser um número") from erro
    if not 1 <= tamanho_lote <= 100:
        raise ConfigInvalida("TAMANHO_LOTE deve ficar entre 1 e 100")

    return Config(
        smtp=smtp,
        destinatarios=destinatarios,
        email_admin=admin[0] if admin else None,
        modo_teste=modo_teste,
        caminho_estado=Path(env.get("CAMINHO_ESTADO", "estado/estado.json")),
        tamanho_lote=tamanho_lote,
    )
