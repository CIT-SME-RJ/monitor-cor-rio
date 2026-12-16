"""Envio de e-mails pelo Microsoft Graph, sem senha.

Autenticação em duas etapas, ambas sem segredo armazenado:
1. o GitHub Actions emite um token OIDC que identifica este repositório e branch;
2. o Entra ID troca esse token por um token do Graph, porque o registro de
   aplicativo tem uma credencial federada que confia nesse repositório/branch.

O aplicativo só consegue enviar como a caixa remetente: a permissão vem de
uma atribuição "Application Mail.Send" do Exchange restrita por escopo
(RBAC for Applications), e não da permissão Mail.Send do tenant inteiro.

Os destinatários vão sempre em cópia oculta; o "Para" mostra só o remetente.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request

from .config import ConfigGraph

AUDIENCIA_ENTRA = "api://AzureADTokenExchange"
URL_TOKEN = "https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token"
URL_ENVIO = "https://graph.microsoft.com/v1.0/users/{remetente}/sendMail"
ESCOPO_GRAPH = "https://graph.microsoft.com/.default"
TIMEOUT_SEGUNDOS = 30


class ErroEnvio(Exception):
    """Falha ao autenticar ou enviar. A mensagem nunca contém tokens nem e-mails."""


def lotes(itens: tuple[str, ...], tamanho: int) -> list[tuple[str, ...]]:
    """Divide a lista em lotes, para respeitar limites de destinatários por mensagem."""
    return [itens[i : i + tamanho] for i in range(0, len(itens), tamanho)]


def _codigo_erro(erro: urllib.error.HTTPError) -> str:
    """Extrai só códigos de erro da resposta, nunca as mensagens descritivas.

    As mensagens podem citar endereços de e-mail. Os códigos são seguros e
    bastam para o diagnóstico:
    - Graph: {"error": {"code": "ErrorAccessDenied", ...}}
    - Entra ID: {"error": "invalid_client", "error_codes": [700213], ...}
      O número vira "AADSTS700213", que é como a Microsoft documenta o erro.
    """
    try:
        corpo = json.loads(erro.read().decode("utf-8"))
    except (ValueError, UnicodeDecodeError, OSError):
        return ""
    if not isinstance(corpo, dict):
        return ""
    detalhe = corpo.get("error")
    if isinstance(detalhe, dict):
        codigo = detalhe.get("code")
        codigo = codigo if isinstance(codigo, str) else ""
    else:
        codigo = detalhe if isinstance(detalhe, str) else ""
    # Aceita só inteiros; qualquer outra coisa é descartada.
    numeros = [n for n in corpo.get("error_codes") or [] if isinstance(n, int) and not isinstance(n, bool)]
    partes = [codigo] + [f"AADSTS{n}" for n in numeros[:3]]
    return " ".join(p for p in partes if p)


def _executar(requisicao: urllib.request.Request, etapa: str) -> dict:
    try:
        with urllib.request.urlopen(requisicao, timeout=TIMEOUT_SEGUNDOS) as resposta:
            conteudo = resposta.read()
    except urllib.error.HTTPError as erro:
        raise ErroEnvio(f"{etapa}: HTTP {erro.code} {_codigo_erro(erro)}".strip()) from None
    except (urllib.error.URLError, TimeoutError, OSError) as erro:
        raise ErroEnvio(f"{etapa}: falha de conexão ({type(erro).__name__})") from None
    if not conteudo:
        return {}
    try:
        return json.loads(conteudo.decode("utf-8"))
    except ValueError:
        raise ErroEnvio(f"{etapa}: resposta em formato inesperado") from None


def obter_token_github(env: dict[str, str]) -> str:
    """Pede ao GitHub Actions o token OIDC com a audiência que o Entra ID espera."""
    url = env.get("ACTIONS_ID_TOKEN_REQUEST_URL")
    token = env.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN")
    if not url or not token:
        raise ErroEnvio(
            "token OIDC do GitHub indisponível: o envio só funciona dentro do "
            "GitHub Actions, com 'permissions: id-token: write' no workflow"
        )
    separador = "&" if "?" in url else "?"
    requisicao = urllib.request.Request(
        f"{url}{separador}audience={urllib.parse.quote(AUDIENCIA_ENTRA, safe='')}",
        headers={"Authorization": f"Bearer {token}"},
    )
    valor = _executar(requisicao, "token do GitHub").get("value")
    if not isinstance(valor, str) or not valor:
        raise ErroEnvio("token do GitHub: resposta sem token")
    return valor


def obter_token_graph(graph: ConfigGraph, assercao: str) -> str:
    """Troca o token do GitHub por um token de aplicativo do Microsoft Graph."""
    dados = urllib.parse.urlencode(
        {
            "client_id": graph.client_id,
            "scope": ESCOPO_GRAPH,
            "grant_type": "client_credentials",
            "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
            "client_assertion": assercao,
        }
    ).encode("ascii")
    requisicao = urllib.request.Request(
        URL_TOKEN.format(tenant=graph.tenant_id),
        data=dados,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    valor = _executar(requisicao, "token do Entra ID").get("access_token")
    if not isinstance(valor, str) or not valor:
        raise ErroEnvio("token do Entra ID: resposta sem token")
    return valor


def montar_payload(
    remetente: str,
    destinatarios: tuple[str, ...],
    assunto: str,
    corpo: str,
    responder_para: str | None = None,
) -> dict:
    def endereco(e: str) -> dict:
        return {"emailAddress": {"address": e}}

    mensagem = {
        "subject": assunto,
        "body": {"contentType": "Text", "content": corpo},
        "toRecipients": [endereco(remetente)],
        "bccRecipients": [endereco(e) for e in destinatarios],
    }
    # A caixa remetente é compartilhada e ninguém a acompanha. Respostas
    # (como pedidos de saída da lista, um direito do titular) vão para o
    # administrador, que é quem mantém a lista.
    if responder_para:
        mensagem["replyTo"] = [endereco(responder_para)]
    return {
        "message": mensagem,
        # Guarda cópia em "Itens enviados" da caixa remetente: é a trilha de
        # auditoria do que foi enviado e para quem, dentro do próprio tenant.
        "saveToSentItems": True,
    }


class EnviadorGraph:
    """Envia a mesma mensagem a todos os destinatários, em lotes.

    O token é obtido uma vez por execução e reaproveitado entre os envios.
    """

    def __init__(
        self,
        graph: ConfigGraph,
        tamanho_lote: int,
        env: dict[str, str] | None = None,
        responder_para: str | None = None,
    ):
        self._graph = graph
        self._tamanho_lote = tamanho_lote
        self._responder_para = responder_para
        self._env = dict(os.environ) if env is None else env
        self._token: str | None = None

    def _token_graph(self) -> str:
        if self._token is None:
            self._token = obter_token_graph(self._graph, obter_token_github(self._env))
        return self._token

    def __call__(self, destinatarios: tuple[str, ...], assunto: str, corpo: str) -> None:
        url = URL_ENVIO.format(remetente=urllib.parse.quote(self._graph.remetente, safe="@"))
        for lote in lotes(destinatarios, self._tamanho_lote):
            requisicao = urllib.request.Request(
                url,
                data=json.dumps(
                    montar_payload(self._graph.remetente, lote, assunto, corpo, self._responder_para)
                ).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {self._token_graph()}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            _executar(requisicao, "envio pelo Graph")
