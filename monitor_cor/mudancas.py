"""Detecção de mudanças e redação das mensagens."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from . import textos
from .fontes import Estagio, NivelCalor

# O Brasil não adota horário de verão desde 2019; um fuso fixo evita depender
# do pacote tzdata, que não vem instalado no Python para Windows.
FUSO_RIO = timezone(timedelta(hours=-3), "BRT")

LINK_ESTAGIOS = "https://cor.rio/estagios-operacionais-da-cidade/"
LINK_COR = "https://cor.rio/"


@dataclass(frozen=True)
class Mudanca:
    tipo: str  # "estagio" ou "calor"
    anterior: int
    atual: int
    momento: str | None  # horário informado pela fonte, em ISO 8601
    mensagem: str = ""

    @property
    def subiu(self) -> bool:
        return self.atual > self.anterior


def detectar(estado: dict, estagio: Estagio, calor: NivelCalor) -> list[Mudanca]:
    """Compara os valores atuais com os do estado salvo.

    Sem estado anterior (primeira execução) não há mudança a anunciar.
    """
    mudancas: list[Mudanca] = []
    anterior_estagio = estado.get("estagio", {}).get("numero")
    if anterior_estagio is not None and anterior_estagio != estagio.numero:
        mudancas.append(
            Mudanca("estagio", anterior_estagio, estagio.numero, estagio.inicio, estagio.mensagem)
        )
    anterior_calor = estado.get("calor", {}).get("nivel")
    if anterior_calor is not None and anterior_calor != calor.nivel:
        mudancas.append(Mudanca("calor", anterior_calor, calor.nivel, calor.atualizado_em))
    return mudancas


def formatar_horario(iso: str | None) -> str:
    """Converte ISO 8601 (UTC) para 'dd/mm/aaaa às HHhMM' no horário do Rio."""
    if not iso:
        return ""
    try:
        momento = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return ""
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    return momento.astimezone(FUSO_RIO).strftime("%d/%m/%Y às %Hh%M")


def _quando(m: Mudanca) -> str:
    horario = formatar_horario(m.momento)
    return f" ({horario})" if horario else ""


def _passagem_de_estagio(m: Mudanca) -> str:
    return f"A cidade passou do Estágio {m.anterior} para o Estágio {m.atual}{_quando(m)}."


def _orientacoes(m: Mudanca) -> str:
    texto = textos.orientacoes(m.atual, _passagem_de_estagio(m))
    if m.mensagem:
        texto += f"\n\nMensagem do COR: {m.mensagem}"
    return texto


def _linha(m: Mudanca) -> str:
    if m.tipo == "estagio":
        texto = _passagem_de_estagio(m)
        if m.mensagem:
            texto += f"\nMensagem do COR: {m.mensagem}"
        return texto
    return f"A cidade passou do nível de calor {m.anterior} para o nível {m.atual}{_quando(m)}."


def montar_email(mudancas: list[Mudanca], textos_sme: bool | None = None) -> tuple[str, str]:
    """Devolve (assunto, corpo em texto simples).

    textos_sme força o uso (ou não) das orientações da SME na mudança de estágio;
    por padrão, vale textos.TEXTOS_APROVADOS.
    """
    if textos_sme is None:
        textos_sme = textos.TEXTOS_APROVADOS
    novo_estagio = next((m.atual for m in mudancas if m.tipo == "estagio"), None) if textos_sme else None
    partes = []
    for m in mudancas:
        if m.tipo == "estagio":
            partes.append(f"Estágio {m.atual}")
        else:
            partes.append(f"Nível de calor {m.atual}")
    # O ícone de alerta só aparece quando algo piora; uma melhora não deve
    # disputar a atenção do leitor com um alerta real.
    alta = any(m.subiu for m in mudancas)
    assunto = ("⚠️ " if alta else "") + "Rio: " + " | ".join(partes)
    if novo_estagio is not None:
        # O estágio vem sempre primeiro em detectar(); o título da SME o substitui.
        assunto = " | ".join([textos.TITULOS[novo_estagio], *partes[1:]])

    corpo = "\n\n".join(
        _orientacoes(m) if textos_sme and m.tipo == "estagio" else _linha(m) for m in mudancas
    )
    corpo += f"\n\nSituação atual e orientações: {LINK_COR}\n"
    if any(m.tipo == "estagio" for m in mudancas):
        corpo += f"O que significa cada estágio: {LINK_ESTAGIOS}\n"
    corpo += (
        "\n--\n"
        "Aviso automático gerado a partir dos dados públicos do Centro de\n"
        "Operações Rio (COR). A fonte oficial é o site do COR: em caso de\n"
        "divergência, vale o que está publicado lá.\n"
        "Para deixar de receber, responda a este e-mail pedindo a remoção."
    )
    return assunto, corpo
