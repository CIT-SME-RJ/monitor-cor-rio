"""Testes do monitor. Rodar com: python -m unittest discover -s tests -v

Todos os endereços usados aqui são fictícios (domínio reservado example.org).
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from monitor_cor.__main__ import FALHAS_ANTES_DE_AVISAR, executar
from monitor_cor.config import ConfigInvalida, carregar_config
from monitor_cor.envio import _mensagem, lotes
from monitor_cor.config import ConfigSmtp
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
        for valor in (0, 6, "2", None, True):
            with self.subTest(valor=valor), self.assertRaises(FonteIndisponivel):
                interpretar_estagio({**RESPOSTA_ESTAGIO, "id": valor})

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
        self.assertEqual(assunto, "⚠️ Rio: Estágio 2")
        self.assertIn("subiu do Estágio 1 para o Estágio 2 (16/12/2026 às 14h10)", corpo)
        self.assertIn("A fonte oficial é o site do COR", corpo)

    def test_email_de_baixa_sem_alerta_no_assunto(self):
        m = detectar({"estagio": {"numero": 2}, "calor": {"nivel": 4}}, self.estagio2, self.calor3)
        assunto, corpo = montar_email(m)
        self.assertEqual(assunto, "Rio: Calor 3")
        self.assertIn("baixou de 4 para 3", corpo)


class TestConfig(unittest.TestCase):
    base = {
        "SMTP_HOST": "smtp.example.org",
        "SMTP_USUARIO": "monitor@example.org",
        "SMTP_SENHA": "senha-ficticia",
        "EMAIL_REMETENTE": "monitor@example.org",
        "EMAIL_DESTINATARIOS": "a@example.org; b@example.org\nA@example.org",
    }

    def test_config_completa_remove_duplicados(self):
        c = carregar_config(dict(self.base))
        self.assertEqual(c.destinatarios, ("a@example.org", "b@example.org"))
        self.assertEqual(c.smtp.porta, 587)

    def test_email_invalido_nao_vaza_no_erro(self):
        env = {**self.base, "EMAIL_DESTINATARIOS": "fulano-sem-arroba.example.org"}
        with self.assertRaises(ConfigInvalida) as ctx:
            carregar_config(env)
        self.assertNotIn("fulano", str(ctx.exception))

    def test_variavel_ausente(self):
        env = {k: v for k, v in self.base.items() if k != "SMTP_SENHA"}
        with self.assertRaises(ConfigInvalida):
            carregar_config(env)

    def test_porta_invalida(self):
        with self.assertRaises(ConfigInvalida):
            carregar_config({**self.base, "SMTP_PORTA": "25"})

    def test_modo_teste_dispensa_smtp(self):
        c = carregar_config({"MODO_TESTE": "1"})
        self.assertIsNone(c.smtp)


class TestEnvio(unittest.TestCase):
    def test_lotes(self):
        itens = tuple(f"p{i}@example.org" for i in range(5))
        self.assertEqual([len(l) for l in lotes(itens, 2)], [2, 2, 1])

    def test_destinatarios_nao_aparecem_nos_cabecalhos(self):
        smtp = ConfigSmtp("smtp.example.org", 587, "u", "s", "monitor@example.org")
        msg = _mensagem(smtp, "Assunto", "Corpo")
        self.assertEqual(msg["To"], "monitor@example.org")
        self.assertIsNone(msg["Bcc"])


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
            raise OSError("SMTP fora do ar")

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


class TestEstado(unittest.TestCase):
    def test_ida_e_volta(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "sub" / "estado.json"
            salvar_estado(caminho, {"calor": {"nivel": 2}})
            self.assertEqual(ler_estado(caminho), {"calor": {"nivel": 2}})


if __name__ == "__main__":
    unittest.main()
