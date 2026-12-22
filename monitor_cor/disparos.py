"""Aviso ao administrador quando o servidor para de disparar o monitor.

O disparo a cada 5 minutos vem de um servidor externo (ver "Agendamento" no
README). Se ele parar ou o token vencer, nada acusa a falha: resta só o cron do
GitHub, que atrasa horas. Por isso é o próprio cron que faz esta checagem.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from typing import Callable

from .mudancas import formatar_horario

URL_EXECUCOES = (
    "https://api.github.com/repos/{repositorio}/actions/workflows/monitor.yml/runs"
    "?event=workflow_dispatch&per_page=1"
)
TIMEOUT_SEGUNDOS = 20

# Seis disparos perdidos: tolera uma instabilidade curta do servidor ou do GitHub.
LIMITE_SEM_DISPARO = timedelta(minutes=30)
# Um e-mail só pode passar despercebido; um por execução do cron seria demais.
INTERVALO_LEMBRETE = timedelta(hours=24)


class ConsultaIndisponivel(Exception):
    """Não foi possível saber quando foi o último disparo."""


def consultar_ultimo_disparo(env: dict[str, str]) -> datetime | None:
    """Horário do último disparo externo, ou None se nunca houve um."""
    repositorio = env.get("GITHUB_REPOSITORY", "")
    token = env.get("GITHUB_TOKEN", "")
    if not repositorio or not token:
        raise ConsultaIndisponivel("GITHUB_REPOSITORY ou GITHUB_TOKEN ausente")
    requisicao = urllib.request.Request(
        URL_EXECUCOES.format(repositorio=urllib.parse.quote(repositorio, safe="/")),
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "monitor-cor-rio/1.0",
        },
    )
    try:
        with urllib.request.urlopen(requisicao, timeout=TIMEOUT_SEGUNDOS) as resposta:
            execucoes = json.loads(resposta.read().decode("utf-8"))["workflow_runs"]
        if not execucoes:
            return None
        ultimo = datetime.fromisoformat(execucoes[0]["created_at"].replace("Z", "+00:00"))
    except urllib.error.HTTPError as erro:
        raise ConsultaIndisponivel(f"API do GitHub: HTTP {erro.code}") from None
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as erro:
        raise ConsultaIndisponivel(f"API do GitHub: {type(erro).__name__}") from None
    if ultimo.tzinfo is None:
        raise ConsultaIndisponivel("API do GitHub: horário sem fuso")
    return ultimo


def verificar(
    estado: dict,
    ultimo: datetime | None,
    agora: datetime,
    avisar: Callable[[str, str], None],
) -> bool:
    """Avisa se os disparos pararam ou voltaram. Devolve True se mudou o estado."""
    aviso = estado.get("disparos_parados")

    if ultimo is not None and agora - ultimo <= LIMITE_SEM_DISPARO:
        if not aviso:
            return False
        avisar(
            "[monitor COR] Disparos do servidor normalizados",
            "O servidor voltou a disparar o monitor.\n"
            f"Último disparo: {formatar_horario(ultimo.isoformat())}.",
        )
        del estado["disparos_parados"]
        return True

    if aviso and agora - datetime.fromisoformat(aviso["avisado_em"]) < INTERVALO_LEMBRETE:
        return False
    quando = formatar_horario(ultimo.isoformat()) if ultimo else "nenhum registrado"
    avisar(
        "[monitor COR] O servidor parou de disparar o monitor",
        f"Último disparo recebido: {quando}.\n\n"
        "O monitor continua rodando só pelo agendamento do GitHub, que atrasa\n"
        "horas. Até isso ser resolvido, a rede pode ser avisada com atraso.\n\n"
        "O que conferir:\n"
        "1. O token do GitHub venceu? Gere outro e rode instalar.sh no servidor.\n"
        "2. O servidor está ligado e com saída para api.github.com?\n"
        "3. O log no servidor: sudo journalctl -u monitor-cor-disparar -n 20\n\n"
        "Este aviso se repete a cada 24 horas, aproximadamente, até normalizar.",
    )
    estado["disparos_parados"] = {"avisado_em": agora.isoformat()}
    return True
