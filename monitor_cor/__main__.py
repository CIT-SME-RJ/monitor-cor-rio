"""Ponto de entrada: `python -m monitor_cor [--teste-envio | --amostras]`.

Cada execução faz uma verificação e termina; a periodicidade fica a cargo
do agendador (GitHub Actions).
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import datetime, timezone
from typing import Callable

from . import disparos, envio
from .config import Config, ConfigInvalida, carregar_config
from .estado import ler_estado, salvar_estado
from .fontes import (
    Estagio,
    FonteIndisponivel,
    NivelCalor,
    consultar_calor,
    consultar_estagio,
)
from .mudancas import Mudanca, detectar, montar_email
from .textos import TITULOS

log = logging.getLogger("monitor_cor")

# Uma falha isolada (timeout pontual) não merece alerta. Com execuções a cada
# 5 minutos, 3 falhas seguidas significam cerca de 15 minutos sem dados.
FALHAS_ANTES_DE_AVISAR = 3

EnviarEmail = Callable[[tuple[str, ...], str, str], None]


def _criar_enviador(config: Config) -> EnviarEmail:
    if config.modo_teste:

        def imprimir(destinatarios: tuple[str, ...], assunto: str, corpo: str) -> None:
            # Mostra só a quantidade de destinatários, nunca os endereços.
            print(f"--- [MODO TESTE] e-mail para {len(destinatarios)} destinatário(s)")
            print(f"Assunto: {assunto}\n\n{corpo}\n---")

        return imprimir

    assert config.graph is not None  # garantido por carregar_config fora do modo teste
    return envio.EnviadorGraph(config.graph, config.tamanho_lote, responder_para=config.email_admin)


def _registrar_falha(
    config: Config, estado: dict, erro: Exception, enviar_email: EnviarEmail, agora: str
) -> None:
    falha = estado.get("falha") or {"desde": agora, "tentativas": 0, "admin_avisado": False}
    falha["tentativas"] += 1
    falha["ultimo_erro"] = str(erro)[:300]
    if (
        falha["tentativas"] >= FALHAS_ANTES_DE_AVISAR
        and not falha["admin_avisado"]
        and config.email_admin
    ):
        enviar_email(
            (config.email_admin,),
            "[monitor COR] Fonte de dados indisponível",
            f"O monitor não consegue ler os dados do COR desde {falha['desde']} (UTC).\n"
            f"Tentativas seguidas: {falha['tentativas']}\n"
            f"Último erro: {falha['ultimo_erro']}\n\n"
            "Nenhum alerta foi enviado à rede. Se o erro for de formato, os\n"
            "endpoints podem ter mudado e o código precisa de ajuste.",
        )
        falha["admin_avisado"] = True
    estado["falha"] = falha


def executar(
    config: Config,
    buscar_estagio: Callable[[], Estagio],
    buscar_calor: Callable[[], NivelCalor],
    enviar_email: EnviarEmail,
    agora: str,
) -> int:
    """Faz uma verificação completa. Devolve o código de saída do processo."""
    estado = ler_estado(config.caminho_estado)

    try:
        estagio = buscar_estagio()
        calor = buscar_calor()
    except FonteIndisponivel as erro:
        log.warning("Fonte indisponível: %s", erro)
        _registrar_falha(config, estado, erro, enviar_email, agora)
        salvar_estado(config.caminho_estado, estado)
        return 0

    falha = estado.pop("falha", None)
    if falha and falha.get("admin_avisado") and config.email_admin:
        enviar_email(
            (config.email_admin,),
            "[monitor COR] Fonte de dados normalizada",
            f"O monitor voltou a ler os dados do COR em {agora} (UTC).",
        )

    if not estado.get("estagio"):
        log.info("Primeira execução: registrando estado inicial, sem envio de alerta.")

    mudancas = detectar(estado, estagio, calor)
    if mudancas:
        assunto, corpo = montar_email(mudancas)
        enviar_email(config.destinatarios, assunto, corpo)
        log.info("Alerta enviado a %d destinatário(s): %s", len(config.destinatarios), assunto)
    else:
        log.info("Sem mudança: Estágio %d, calor %d.", estagio.numero, calor.nivel)

    # O estado só é gravado depois do envio: se o envio falhar, a exceção sobe,
    # nada é salvo e a próxima execução tenta enviar de novo.
    estado["estagio"] = {"numero": estagio.numero, "nome": estagio.nome, "inicio": estagio.inicio}
    estado["calor"] = {"nivel": calor.nivel, "atualizado_em": calor.atualizado_em}
    salvar_estado(config.caminho_estado, estado)
    return 0


def conferir_disparos(config: Config, enviar_email: EnviarEmail, env: dict[str, str], agora: datetime) -> None:
    """Avisa o administrador se o servidor parou de disparar o monitor.

    Só vale no cron do GitHub: nas demais execuções, o disparo acabou de chegar.
    Nenhuma falha daqui muda o código de saída. O alerta à rede já pode ter saído
    nesta execução; se ela falhasse, o estado não seria gravado e o alerta se repetiria.
    """
    if env.get("GITHUB_EVENT_NAME") != "schedule" or not config.email_admin:
        return
    admin = config.email_admin
    try:
        estado = ler_estado(config.caminho_estado)
        ultimo = disparos.consultar_ultimo_disparo(env)
        if disparos.verificar(estado, ultimo, agora, lambda a, c: enviar_email((admin,), a, c)):
            salvar_estado(config.caminho_estado, estado)
            log.info("Administrador avisado sobre os disparos do servidor.")
        else:
            log.info("Disparos do servidor: nada novo a avisar.")
    except disparos.ConsultaIndisponivel as erro:
        log.warning("Disparos do servidor não conferidos: %s", erro)
    except envio.ErroEnvio as erro:
        log.error("Falha no aviso sobre os disparos: %s", erro)


def teste_envio(config: Config, enviar_email: EnviarEmail) -> int:
    """Envia a situação atual só para o administrador, sem tocar no estado."""
    if not config.email_admin:
        log.error("Defina EMAIL_ADMIN para usar --teste-envio.")
        return 2
    estagio = consultar_estagio()
    calor = consultar_calor()
    enviar_email(
        (config.email_admin,),
        "[monitor COR] Teste de envio",
        f"Configuração de e-mail funcionando.\n\nAgora: {estagio.nome}, nível de calor {calor.nivel}.\n"
        f"Destinatários cadastrados: {len(config.destinatarios)}",
    )
    log.info("E-mail de teste enviado ao administrador.")
    return 0


def enviar_amostras(config: Config, enviar_email: EnviarEmail) -> int:
    """Envia só ao administrador o texto de cada estágio, para aprovação.

    Não consulta o COR nem toca no estado.
    """
    if not config.email_admin:
        log.error("Defina EMAIL_ADMIN para usar --amostras.")
        return 2
    for numero in TITULOS:
        anterior = numero - 1 or 2
        exemplo = Mudanca("estagio", anterior, numero, "2026-01-01T15:00:00Z")
        assunto, corpo = montar_email([exemplo], textos_sme=True)
        corpo = f"AMOSTRA PARA APROVAÇÃO: o horário e o estágio anterior são fictícios.\n\n{corpo}"
        # O prefixo evita que a amostra seja tomada por um alerta real, se encaminhada.
        enviar_email((config.email_admin,), f"[AMOSTRA {numero}/{len(TITULOS)}] {assunto}", corpo)
    log.info("%d amostras enviadas ao administrador.", len(TITULOS))
    return 0


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="monitor_cor")
    parser.add_argument(
        "--teste-envio",
        action="store_true",
        help="envia um e-mail de teste só para EMAIL_ADMIN e sai",
    )
    parser.add_argument(
        "--amostras",
        action="store_true",
        help="envia o texto de cada estágio só para EMAIL_ADMIN e sai",
    )
    args = parser.parse_args(argv)

    try:
        config = carregar_config()
    except ConfigInvalida as erro:
        log.error("Configuração inválida: %s", erro)
        return 2

    enviar_email = _criar_enviador(config)
    try:
        if args.teste_envio:
            return teste_envio(config, enviar_email)
        if args.amostras:
            return enviar_amostras(config, enviar_email)
        momento = datetime.now(timezone.utc).replace(microsecond=0)
        saida = executar(config, consultar_estagio, consultar_calor, enviar_email, momento.isoformat())
        conferir_disparos(config, enviar_email, dict(os.environ), momento)
        return saida
    except envio.ErroEnvio as erro:
        # Código 1 faz o GitHub marcar a execução como falha e avisar o dono do
        # repositório. O estado não foi gravado, então a próxima execução tenta de novo.
        log.error("Falha no envio: %s", erro)
        return 1


if __name__ == "__main__":
    sys.exit(main())
