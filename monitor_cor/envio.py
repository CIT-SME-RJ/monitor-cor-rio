"""Envio de e-mails por SMTP.

Os destinatários vão sempre em cópia oculta (o cabeçalho "To" mostra só o
remetente), para que ninguém da rede veja o endereço dos demais.
"""

from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from .config import ConfigSmtp


def lotes(itens: tuple[str, ...], tamanho: int) -> list[tuple[str, ...]]:
    """Divide a lista em lotes, para respeitar limites de destinatários por mensagem."""
    return [itens[i : i + tamanho] for i in range(0, len(itens), tamanho)]


def _mensagem(smtp: ConfigSmtp, assunto: str, corpo: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = smtp.remetente
    msg["To"] = smtp.remetente
    msg["Subject"] = assunto
    msg["Date"] = formatdate(localtime=False)
    msg["Message-ID"] = make_msgid(domain=smtp.remetente.split("@")[-1])
    msg.set_content(corpo)
    return msg


def enviar(
    smtp: ConfigSmtp,
    destinatarios: tuple[str, ...],
    assunto: str,
    corpo: str,
    tamanho_lote: int,
) -> None:
    """Envia a mesma mensagem a todos os destinatários, em lotes, numa única conexão.

    Levanta smtplib.SMTPException ou OSError em caso de falha; quem chama
    decide o que fazer (o estado não é salvo, e a próxima execução tenta de novo).
    """
    contexto = ssl.create_default_context()
    if smtp.porta == 465:
        conexao = smtplib.SMTP_SSL(smtp.host, smtp.porta, context=contexto, timeout=30)
    else:
        conexao = smtplib.SMTP(smtp.host, smtp.porta, timeout=30)
    with conexao:
        if smtp.porta != 465:
            conexao.starttls(context=contexto)
        conexao.login(smtp.usuario, smtp.senha)
        for lote in lotes(destinatarios, tamanho_lote):
            # to_addrs define o envelope; os endereços não entram nos cabeçalhos.
            conexao.send_message(_mensagem(smtp, assunto, corpo), to_addrs=list(lote))
