"""Testes do monitor. Rodar com: python -m unittest discover -s tests -v

Todos os endereços usados aqui são fictícios (domínio reservado example.org).
"""

from __future__ import annotations

import io
import json
import tempfile
import unittest
import urllib.error
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from monitor_cor.__main__ import FALHAS_ANTES_DE_AVISAR, conferir_disparos, enviar_amostras, executar
from monitor_cor.config import ConfigGraph, ConfigInvalida, carregar_config
from monitor_cor.disparos import ConsultaIndisponivel, consultar_ultimo_disparo
from monitor_cor.envio import EnviadorGraph, ErroEnvio, lotes, montar_payload
from monitor_cor.estado import ler_estado, salvar_estado
from monitor_cor.fontes import (
    Estagio,
    FonteIndisponivel,
    NivelCalor,
    interpretar_calor,
    interpretar_estagio,
)
from monitor_cor.mudancas import detectar, formatar_horario, montar_email

RESPOSTA_ESTAGIO = {
    "cor": "#228d46",
    "estagio": "Estágio 1",
    "mensagem": "",
    "mensagem2": "",
    "id": 1,
    "inicio": "2026-12-03T08:31:27Z",
}
RESPOSTA_CALOR = {"heat_level": 3, "nivel": 3, "updated_at": "2026-12-14T15:34:19.928Z"}


class TestFontes(unittest.TestCase):
    def test_estagio_valido(self):
        e = interpretar_estagio(RESPOSTA_ESTAGIO)
        self.assertEqual((e.numero, e.nome, e.mensagem), (1, "Estágio 1", ""))

    def test_estagio_junta_mensagens(self):
        e = interpretar_estagio({**RESPOSTA_ESTAGIO, "mensagem": "Chuva forte", "mensagem2": "Evite a orla"})
        self.assertEqual(e.mensagem, "Chuva forte Evite a orla")

    def test_estagio_fora_da_faixa_rejeitado(self):
        for valor in ("Estágio 0", "Estágio 6", "Estágio 12", "Estágio", "", None, 2, True):
            with self.subTest(valor=valor), self.assertRaises(FonteIndisponivel):
                interpretar_estagio({**RESPOSTA_ESTAGIO, "estagio": valor})

    def test_numero_vem_do_texto_e_nao_do_id(self):
        # Resposta real de 22/12/2026: Estágio 2 com "id" ainda em 1.
        resposta = {
            "cor": "#f2c94c",
            "estagio": "Estágio 2",
            "mensagem": "",
            "mensagem2": "",
            "id": 1,
            "inicio": "2026-12-19T20:05:14Z",
        }
        self.assertEqual(interpretar_estagio(resposta).numero, 2)

    def test_calor_valido(self):
        self.assertEqual(interpretar_calor(RESPOSTA_CALOR).nivel, 3)

    def test_calor_formato_inesperado(self):
        for dados in ([], "calor 3", {"nivel": "3"}, {"nivel": 9}):
            with self.subTest(dados=dados), self.assertRaises(FonteIndisponivel):
                interpretar_calor(dados)


class TestMudancas(unittest.TestCase):
    estagio2 = Estagio(2, "Estágio 2", "2026-12-16T17:10:00Z", "")
    calor3 = NivelCalor(3, "2026-12-14T15:34:19Z")

    def test_primeira_execucao_nao_gera_mudanca(self):
        self.assertEqual(detectar({}, self.estagio2, self.calor3), [])

    def test_detecta_estagio_e_calor(self):
        estado = {"estagio": {"numero": 1}, "calor": {"nivel": 4}}
        m = detectar(estado, self.estagio2, self.calor3)
        self.assertEqual([(x.tipo, x.anterior, x.atual) for x in m], [("estagio", 1, 2), ("calor", 4, 3)])

    def test_sem_mudanca(self):
        estado = {"estagio": {"numero": 2}, "calor": {"nivel": 3}}
        self.assertEqual(detectar(estado, self.estagio2, self.calor3), [])

    def test_horario_convertido_para_o_rio(self):
        self.assertEqual(formatar_horario("2026-12-16T17:10:00Z"), "16/12/2026 às 14h10")
        self.assertEqual(formatar_horario("lixo"), "")

    def test_email_de_alta(self):
        m = detectar({"estagio": {"numero": 1}, "calor": {"nivel": 3}}, self.estagio2, self.calor3)
        assunto, corpo = montar_email(m)
        self.assertEqual(assunto, "🟡 ⚠️ Cidade do Rio em Estágio 2 (Amarelo)")
        self.assertIn("A cidade passou do Estágio 1 para o Estágio 2 (16/12/2026 às 14h10).", corpo)
        self.assertIn("orientamos que as Unidades Escolares", corpo)
        self.assertIn("O que significa cada estágio", corpo)
        self.assertIn("A fonte oficial é o site do COR", corpo)

    def test_email_de_baixa_sem_alerta_no_assunto(self):
        m = detectar({"estagio": {"numero": 2}, "calor": {"nivel": 4}}, self.estagio2, self.calor3)
        assunto, corpo = montar_email(m)
        self.assertEqual(assunto, "Rio: Nível de calor 3")
        self.assertIn("A cidade passou do nível de calor 4 para o nível 3", corpo)
        # Só mudou o calor: o link de estágios não faz sentido aqui.
        self.assertNotIn("O que significa cada estágio", corpo)

    def test_email_com_duas_mudancas(self):
        m = detectar({"estagio": {"numero": 1}, "calor": {"nivel": 4}}, self.estagio2, self.calor3)
        assunto, _ = montar_email(m)
        self.assertEqual(assunto, "🟡 ⚠️ Cidade do Rio em Estágio 2 (Amarelo) | Nível de calor 3")

    def test_aviso_curto_continua_disponivel(self):
        m = detectar({"estagio": {"numero": 1}, "calor": {"nivel": 4}}, self.estagio2, self.calor3)
        assunto, corpo = montar_email(m, textos_sme=False)
        self.assertEqual(assunto, "⚠️ Rio: Estágio 2 | Nível de calor 3")
        self.assertNotIn("Unidades Escolares", corpo)

    def test_textos_da_sme_por_estagio(self):
        cores = {1: "Verde", 2: "Amarelo", 3: "Laranja", 4: "Vermelho", 5: "Roxo"}
        for numero, cor in cores.items():
            with self.subTest(estagio=numero):
                m = detectar({"estagio": {"numero": 0}}, Estagio(numero, "", None, ""), self.calor3)
                assunto, corpo = montar_email(m, textos_sme=True)
                self.assertTrue(assunto.endswith(f"Cidade do Rio em Estágio {numero} ({cor})"))
                self.assertTrue(corpo.startswith(f"- A cidade está no Estágio Operacional {numero} ({cor})."))
                self.assertIn("A fonte oficial é o site do COR", corpo)

    def test_texto_da_sme_informa_a_mudanca_e_o_horario(self):
        m = detectar({"estagio": {"numero": 1}}, self.estagio2, self.calor3)
        _, corpo = montar_email(m, textos_sme=True)
        self.assertIn("- A cidade passou do Estágio 1 para o Estágio 2 (16/12/2026 às 14h10).", corpo)

    def test_texto_da_sme_nao_afirma_causa_nem_fala_pela_defesa_civil(self):
        for numero in range(1, 6):
            with self.subTest(estagio=numero):
                m = detectar({"estagio": {"numero": 0}}, Estagio(numero, "", None, ""), self.calor3)
                _, corpo = montar_email(m, textos_sme=True)
                self.assertNotRegex(corpo, r"A Defesa Civil (emitiu|informa)|meteorológic")

    def test_estagios_4_e_5_trazem_os_mesmos_telefones(self):
        telefones = "193 (Corpo de Bombeiros), 199 (Defesa Civil) e 1746 (Prefeitura)"
        for numero in (4, 5):
            m = detectar({"estagio": {"numero": 3}}, Estagio(numero, "", None, ""), self.calor3)
            self.assertIn(telefones, montar_email(m, textos_sme=True)[1])

    def test_texto_da_sme_junto_com_calor_e_mensagem_do_cor(self):
        m = detectar(
            {"estagio": {"numero": 1}, "calor": {"nivel": 4}}, Estagio(2, "", None, "Evite a orla"), self.calor3
        )
        assunto, corpo = montar_email(m, textos_sme=True)
        self.assertEqual(assunto, "🟡 ⚠️ Cidade do Rio em Estágio 2 (Amarelo) | Nível de calor 3")
        self.assertIn("Mensagem do COR: Evite a orla", corpo)
        self.assertIn("A cidade passou do nível de calor 4 para o nível 3", corpo)

    def test_calor_sozinho_nao_usa_texto_da_sme(self):
        m = detectar({"estagio": {"numero": 2}, "calor": {"nivel": 4}}, self.estagio2, self.calor3)
        self.assertEqual(montar_email(m, textos_sme=True), montar_email(m, textos_sme=False))


class TestConfig(unittest.TestCase):
    base = {
        "MS_TENANT_ID": "11111111-2222-3333-4444-555555555555",
        "MS_CLIENT_ID": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
        "EMAIL_REMETENTE": "alertas@example.org",
        "EMAIL_DESTINATARIOS": "a@example.org; b@example.org\nA@example.org",
    }

    def test_config_completa_remove_duplicados(self):
        c = carregar_config(dict(self.base))
        self.assertEqual(c.destinatarios, ("a@example.org", "b@example.org"))
        self.assertEqual(c.graph.remetente, "alertas@example.org")

    def test_email_invalido_nao_vaza_no_erro(self):
        env = {**self.base, "EMAIL_DESTINATARIOS": "fulano-sem-arroba.example.org"}
        with self.assertRaises(ConfigInvalida) as ctx:
            carregar_config(env)
        self.assertNotIn("fulano", str(ctx.exception))

    def test_variavel_ausente(self):
        env = {k: v for k, v in self.base.items() if k != "MS_CLIENT_ID"}
        with self.assertRaises(ConfigInvalida):
            carregar_config(env)

    def test_guid_invalido_rejeitado(self):
        # Também impede que um valor malformado altere a URL do endpoint de token.
        for valor in ("nao-e-guid", "11111111-2222-3333-4444-555555555555/../x"):
            with self.subTest(valor=valor), self.assertRaises(ConfigInvalida):
                carregar_config({**self.base, "MS_TENANT_ID": valor})

    def test_um_unico_remetente(self):
        with self.assertRaises(ConfigInvalida):
            carregar_config({**self.base, "EMAIL_REMETENTE": "a@example.org,b@example.org"})

    def test_modo_teste_dispensa_graph(self):
        c = carregar_config({"MODO_TESTE": "1"})
        self.assertIsNone(c.graph)


class _RespostaFalsa(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class TestEnvio(unittest.TestCase):
    graph = ConfigGraph(
        "11111111-2222-3333-4444-555555555555", "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee", "alertas@example.org"
    )
    env_actions = {
        "ACTIONS_ID_TOKEN_REQUEST_URL": "https://token.actions.example/oidc?api-version=2.0",
        "ACTIONS_ID_TOKEN_REQUEST_TOKEN": "token-runner-ficticio",
    }

    def test_lotes(self):
        itens = tuple(f"p{i}@example.org" for i in range(5))
        self.assertEqual([len(l) for l in lotes(itens, 2)], [2, 2, 1])

    def test_destinatarios_so_em_copia_oculta(self):
        p = montar_payload("alertas@example.org", ("a@example.org", "b@example.org"), "Assunto", "Corpo")
        msg = p["message"]
        self.assertEqual(msg["toRecipients"], [{"emailAddress": {"address": "alertas@example.org"}}])
        self.assertEqual([r["emailAddress"]["address"] for r in msg["bccRecipients"]], ["a@example.org", "b@example.org"])
        self.assertTrue(p["saveToSentItems"])
        self.assertNotIn("replyTo", msg)

    def test_respostas_vao_para_o_admin(self):
        p = montar_payload("alertas@example.org", ("a@example.org",), "A", "C", responder_para="admin@example.org")
        self.assertEqual(p["message"]["replyTo"], [{"emailAddress": {"address": "admin@example.org"}}])

    def test_fluxo_oidc_token_e_envio_em_lotes(self):
        chamadas = []

        def urlopen_falso(req, timeout):
            chamadas.append(req)
            if "token.actions" in req.full_url:
                return _RespostaFalsa(b'{"value": "jwt-do-github"}')
            if "login.microsoftonline.com" in req.full_url:
                return _RespostaFalsa(b'{"access_token": "token-graph"}')
            return _RespostaFalsa(b"")  # sendMail responde 202 sem corpo

        enviador = EnviadorGraph(
            self.graph, tamanho_lote=2, env=self.env_actions, responder_para="admin@example.org"
        )
        destinatarios = tuple(f"p{i}@example.org" for i in range(3))
        with mock.patch("urllib.request.urlopen", urlopen_falso):
            enviador(destinatarios, "Assunto", "Corpo")

        urls = [c.full_url for c in chamadas]
        self.assertIn("audience=api%3A%2F%2FAzureADTokenExchange", urls[0])
        self.assertTrue(urls[1].startswith("https://login.microsoftonline.com/11111111-2222-3333-4444-555555555555/"))
        form = urllib.parse.parse_qs(chamadas[1].data.decode())
        self.assertEqual(form["client_assertion"], ["jwt-do-github"])
        self.assertEqual(form["grant_type"], ["client_credentials"])
        # Token obtido uma vez; dois lotes de envio (2 + 1 destinatários).
        envios = chamadas[2:]
        self.assertEqual(len(envios), 2)
        self.assertEqual(envios[0].full_url, "https://graph.microsoft.com/v1.0/users/alertas@example.org/sendMail")
        self.assertEqual(envios[0].get_header("Authorization"), "Bearer token-graph")
        self.assertEqual(len(json.loads(envios[1].data)["message"]["bccRecipients"]), 1)
        self.assertEqual(
            json.loads(envios[0].data)["message"]["replyTo"][0]["emailAddress"]["address"], "admin@example.org"
        )

    def test_fora_do_actions_falha_com_mensagem_clara(self):
        enviador = EnviadorGraph(self.graph, tamanho_lote=50, env={})
        with self.assertRaises(ErroEnvio) as ctx:
            enviador(("a@example.org",), "Assunto", "Corpo")
        self.assertIn("id-token: write", str(ctx.exception))

    def test_erro_http_nao_vaza_detalhes(self):
        corpo = json.dumps({"error": {"code": "ErrorAccessDenied", "message": "a@example.org sem acesso"}}).encode()

        def urlopen_falso(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, io.BytesIO(corpo))

        enviador = EnviadorGraph(self.graph, tamanho_lote=50, env=self.env_actions)
        with mock.patch("urllib.request.urlopen", urlopen_falso), self.assertRaises(ErroEnvio) as ctx:
            enviador(("a@example.org",), "Assunto", "Corpo")
        self.assertIn("HTTP 403 ErrorAccessDenied", str(ctx.exception))
        self.assertNotIn("example.org", str(ctx.exception))

    def test_erro_do_entra_mostra_codigo_aadsts_sem_descricao(self):
        corpo = json.dumps(
            {
                "error": "invalid_client",
                "error_description": "AADSTS700213: No matching federated identity record ... subject repo:x",
                "error_codes": [700213],
            }
        ).encode()

        def urlopen_falso(req, timeout):
            if "token.actions" in req.full_url:
                return _RespostaFalsa(b'{"value": "jwt-do-github"}')
            raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, io.BytesIO(corpo))

        enviador = EnviadorGraph(self.graph, tamanho_lote=50, env=self.env_actions)
        with mock.patch("urllib.request.urlopen", urlopen_falso), self.assertRaises(ErroEnvio) as ctx:
            enviador(("a@example.org",), "Assunto", "Corpo")
        self.assertEqual(str(ctx.exception), "token do Entra ID: HTTP 401 invalid_client AADSTS700213")


class TestExecucao(unittest.TestCase):
    """Fluxo completo com fontes e envio simulados."""

    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        env = {
            "MODO_TESTE": "1",
            "EMAIL_DESTINATARIOS": "a@example.org,b@example.org",
            "EMAIL_ADMIN": "admin@example.org",
            "CAMINHO_ESTADO": str(Path(self.pasta.name) / "estado.json"),
        }
        self.config = carregar_config(env)
        self.enviados: list[tuple] = []

    def enviar(self, destinatarios, assunto, corpo):
        self.enviados.append((destinatarios, assunto))

    def rodar(self, estagio=1, calor=3, erro=None):
        def buscar_estagio():
            if erro:
                raise FonteIndisponivel(erro)
            return Estagio(estagio, f"Estágio {estagio}", None, "")

        return executar(
            self.config, buscar_estagio, lambda: NivelCalor(calor, None), self.enviar, "2026-12-16T15:00:00+00:00"
        )

    def test_fluxo_inicial_mudanca_e_repeticao(self):
        self.rodar()
        self.assertEqual(self.enviados, [])  # primeira execução só registra
        self.rodar(estagio=2)
        self.assertEqual(len(self.enviados), 1)
        self.assertEqual(self.enviados[0][0], ("a@example.org", "b@example.org"))
        self.rodar(estagio=2)
        self.assertEqual(len(self.enviados), 1)  # sem mudança, sem novo envio

    def test_falha_no_envio_nao_grava_estado(self):
        self.rodar()

        def enviar_com_erro(*_):
            raise OSError("envio fora do ar")

        self.enviar = enviar_com_erro
        with self.assertRaises(OSError):
            self.rodar(estagio=3)
        estado = ler_estado(self.config.caminho_estado)
        self.assertEqual(estado["estagio"]["numero"], 1)  # tentará de novo depois

    def test_falhas_da_fonte_avisam_so_o_admin_uma_vez(self):
        self.rodar()
        for _ in range(FALHAS_ANTES_DE_AVISAR + 2):
            self.rodar(erro="timeout")
        avisos = [e for e in self.enviados if "indisponível" in e[1]]
        self.assertEqual(len(avisos), 1)
        self.assertEqual(avisos[0][0], ("admin@example.org",))
        self.rodar()
        self.assertIn("normalizada", self.enviados[-1][1])
        self.assertNotIn("falha", ler_estado(self.config.caminho_estado))

    def test_falha_isolada_nao_avisa(self):
        self.rodar()
        self.rodar(erro="timeout")
        self.rodar()
        self.assertEqual(self.enviados, [])


class TestAmostras(unittest.TestCase):
    def test_vao_so_para_o_admin_e_identificadas(self):
        config = carregar_config(
            {"MODO_TESTE": "1", "EMAIL_DESTINATARIOS": "a@example.org", "EMAIL_ADMIN": "admin@example.org"}
        )
        enviados: list[tuple] = []
        self.assertEqual(enviar_amostras(config, lambda *e: enviados.append(e)), 0)
        self.assertEqual([e[0] for e in enviados], [("admin@example.org",)] * 5)
        self.assertTrue(all(e[1].startswith(f"[AMOSTRA {n}/5] ") for n, e in enumerate(enviados, 1)))
        self.assertTrue(all("são fictícios" in e[2] for e in enviados))


class TestDisparos(unittest.TestCase):
    """Aviso ao administrador quando o servidor para de disparar."""

    agora = datetime(2026, 12, 22, 21, 0, tzinfo=timezone.utc)
    env = {"GITHUB_EVENT_NAME": "schedule", "GITHUB_REPOSITORY": "org/repo", "GITHUB_TOKEN": "ficticio"}

    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.caminho = Path(pasta.name) / "estado.json"
        salvar_estado(self.caminho, {"estagio": {"numero": 2}})
        self.config = carregar_config(
            {
                "MODO_TESTE": "1",
                "EMAIL_DESTINATARIOS": "a@example.org",
                "EMAIL_ADMIN": "admin@example.org",
                "CAMINHO_ESTADO": str(self.caminho),
            }
        )
        self.enviados: list[tuple] = []

    def enviar(self, destinatarios, assunto, corpo):
        self.enviados.append((destinatarios, assunto, corpo))

    def rodar(self, ultimo, agora=None, env=None):
        with mock.patch("monitor_cor.disparos.consultar_ultimo_disparo", side_effect=[ultimo]) as consulta:
            conferir_disparos(self.config, self.enviar, env or self.env, agora or self.agora)
        return consulta

    def test_disparo_recente_nao_avisa(self):
        self.rodar(self.agora - timedelta(minutes=30))
        self.assertEqual(self.enviados, [])

    def test_avisa_so_o_admin_lembra_em_24h_e_avisa_a_volta(self):
        parou = self.agora - timedelta(minutes=31)
        self.rodar(parou)
        self.assertEqual(self.enviados[0][0], ("admin@example.org",))
        self.assertIn("22/12/2026 às 17h29", self.enviados[0][2])
        self.rodar(parou, self.agora + timedelta(hours=23))
        self.assertEqual(len(self.enviados), 1)
        self.rodar(parou, self.agora + timedelta(hours=24))
        self.assertEqual(len(self.enviados), 2)
        volta = self.agora + timedelta(hours=30)
        self.rodar(volta, volta)
        self.assertIn("normalizados", self.enviados[2][1])
        self.assertEqual(ler_estado(self.caminho), {"estagio": {"numero": 2}})

    def test_sem_nenhum_disparo_avisa(self):
        self.rodar(None)
        self.assertIn("nenhum registrado", self.enviados[0][2])

    def test_so_confere_no_cron(self):
        consulta = self.rodar(None, env={**self.env, "GITHUB_EVENT_NAME": "workflow_dispatch"})
        consulta.assert_not_called()
        self.assertEqual(self.enviados, [])

    def test_falhas_nao_sobem_nem_marcam_como_avisado(self):
        self.rodar(ConsultaIndisponivel("HTTP 500"))

        def enviar_com_erro(*_):
            raise ErroEnvio("fora do ar")

        self.enviar = enviar_com_erro
        self.rodar(None)
        self.assertNotIn("disparos_parados", ler_estado(self.caminho))

    def test_consulta_le_o_horario_da_api(self):
        corpo = json.dumps({"workflow_runs": [{"created_at": "2026-12-22T21:20:01Z"}]}).encode()
        with mock.patch("urllib.request.urlopen", return_value=_RespostaFalsa(corpo)):
            self.assertEqual(
                consultar_ultimo_disparo(self.env), datetime(2026, 12, 22, 21, 20, 1, tzinfo=timezone.utc)
            )

    def test_consulta_com_resposta_estranha(self):
        for corpo in (b"[]", b"{}", b"<html>", b'{"workflow_runs": [{"created_at": null}]}'):
            with self.subTest(corpo=corpo), mock.patch(
                "urllib.request.urlopen", return_value=_RespostaFalsa(corpo)
            ), self.assertRaises(ConsultaIndisponivel):
                consultar_ultimo_disparo(self.env)


class TestEstado(unittest.TestCase):
    def test_ida_e_volta(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "sub" / "estado.json"
            salvar_estado(caminho, {"calor": {"nivel": 2}})
            self.assertEqual(ler_estado(caminho), {"calor": {"nivel": 2}})


if __name__ == "__main__":
    unittest.main()
