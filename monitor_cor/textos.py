"""Orientações da SME às Unidades Escolares para cada estágio operacional.

Textos redigidos pela SME ("Textos Alerta COR - SME"). Não altere a redação sem
aprovação: ela segue o Protocolo de Prevenção, Proteção e Segurança Escolar.
"""

from __future__ import annotations

# Enquanto for False, a rede recebe o texto antigo e os novos só saem nas amostras
# enviadas ao administrador (--amostras).
TEXTOS_APROVADOS = False

TITULOS = {
    1: "🟢 ⚠️ Cidade do Rio em Estágio 1 (Verde)",
    2: "🟡 ⚠️ Cidade do Rio em Estágio 2 (Amarelo)",
    3: "🟠 ⚠️ Cidade do Rio em Estágio 3 (Laranja)",
    4: "🔴 ⚠️ Cidade do Rio em Estágio 4 (Vermelho)",
    5: "🟣 ⚠️ Cidade do Rio em Estágio 5 (Roxo)",
}

_PROTOCOLO = (
    "- Em conformidade com o Protocolo de Prevenção, Proteção e Segurança Escolar, "
    "orientamos que as Unidades Escolares:"
)
_ACOMPANHAR_COR = (
    "Fiquem atentas às informações divulgadas pelo Centro de Operações Rio (COR), por meio de "
    "seus canais oficiais, especialmente o Instagram: @operacoesrio"
)
_AREA_IMPACTADA = (
    "Caso a unidade escolar esteja localizada em área mais impactada, redobrem a atenção."
)
_ALTERACAO_ESTRUTURAL = (
    "Ao perceberem qualquer alteração estrutural na unidade escolar, comuniquem imediatamente à "
    "Defesa Civil (199) e à CRE."
)
_ALAGAMENTO = (
    "Caso haja alagamento na área interna da unidade escolar, evitem contato com postes ou "
    "equipamentos que possam estar energizados."
)

# Estágio -> (situação, orientações numeradas).
_CONTEUDO: dict[int, tuple[tuple[str, ...], tuple[str, ...]]] = {
    1: (
        (
            "A cidade está no Estágio Operacional 1 (Verde).",
            "Não há mais ocorrências que alterem o dia a dia da população.",
        ),
        (
            "Mantenham a rotina da unidade, sem alterações.",
            "Acompanhem as condições do tempo.",
            "Mantenham-se informadas sobre as comunicações oficiais da Prefeitura do Rio, da "
            "Defesa Civil e da Secretaria Municipal de Educação.",
            "Caso ainda não tenham feito, cadastrem-se pelo 40199 para receber os alertas da "
            "Defesa Civil.",
            "Mantenham a rotina escolar sem alterações.",
            _ACOMPANHAR_COR,
        ),
    ),
    2: (
        (
            "A cidade está no Estágio Operacional 2 (Amarelo).",
            "A Defesa Civil emitiu alerta em decorrência das condições meteorológicas para a "
            "cidade do Rio nas próximas horas.",
        ),
        (
            "Mantenham-se atentas às informações e ajustem a rotina da unidade, caso necessário.",
            "Acompanhem as condições do tempo e permaneçam atentas às mudanças climáticas.",
            "Garantam que os telefones da equipe gestora permaneçam carregados para o recebimento "
            "de comunicações.",
            "Se necessário, ajustem a rotina escolar, principalmente em relação às atividades "
            "externas.",
            "Acompanhem continuamente as comunicações oficiais da Prefeitura do Rio, da Defesa "
            "Civil e da Secretaria Municipal de Educação, mantendo-se preparadas para a adoção de "
            "novas medidas, caso haja alteração do estágio operacional.",
            _ACOMPANHAR_COR,
        ),
    ),
    3: (
        (
            "A cidade está no Estágio Operacional 3 (Laranja).",
            "A Defesa Civil informa a ocorrência de impactos na cidade em decorrência das "
            "condições meteorológicas.",
        ),
        (
            "Mantenham-se atentas às informações e ajustem a rotina da unidade.",
            "Acompanhem as condições do tempo e os impactos na cidade.",
            "Evitem locais afetados e permaneçam em lugar seguro.",
            "Garantam que os telefones da equipe gestora permaneçam carregados para manter a "
            "comunicação.",
            _AREA_IMPACTADA,
            _ALTERACAO_ESTRUTURAL,
            "Evitem o uso do elevador, caso exista.",
            "Ajustem a rotina escolar, principalmente em relação às atividades externas.",
            _ACOMPANHAR_COR,
        ),
    ),
    4: (
        (
            "A cidade está no Estágio Operacional 4 (Vermelho).",
            "A Defesa Civil informa a ocorrência de emergências em andamento, com impactos "
            "significativos na rotina da população.",
        ),
        (
            "Mantenham-se atentas às informações e alterem a rotina da unidade, sempre que "
            "necessário.",
            "Acompanhem os impactos na cidade.",
            "Evitem locais afetados e permaneçam em lugar seguro.",
            "Garantam que os telefones da equipe gestora permaneçam carregados para manter a "
            "comunicação e solicitar apoio, se necessário.",
            _AREA_IMPACTADA,
            _ALTERACAO_ESTRUTURAL,
            "Não utilizem o elevador, caso exista.",
            "Ajustem a rotina escolar, adiando atividades, quando necessário.",
            _ALAGAMENTO,
            "Se a unidade escolar oferecer condições de segurança, mantenham os alunos, "
            "funcionários e responsáveis na unidade escolar até que seja possível o deslocamento.",
            "Em caso de emergência, acionem os telefones 193 (Corpo de Bombeiros), 199 (Defesa "
            "Civil) e 1746 (Prefeitura).",
            _ACOMPANHAR_COR,
        ),
    ),
    5: (
        (
            "A cidade está no Estágio Operacional 5 (Roxo).",
            "A Defesa Civil informa a ocorrência de situação crítica, com emergências graves em "
            "andamento e impactos significativos na rotina da população e da cidade.",
        ),
        (
            "Mantenham-se atentas às informações e alterem a rotina da unidade.",
            "Acompanhem os impactos na cidade.",
            "Não se desloquem e permaneçam em local seguro e protegido.",
            "Garantam que os telefones da equipe gestora permaneçam carregados para manter a "
            "comunicação e solicitar ajuda, se necessário.",
            _AREA_IMPACTADA,
            _ALTERACAO_ESTRUTURAL,
            "Não utilizem o elevador, caso exista.",
            "Cancelem as atividades.",
            _ALAGAMENTO,
            "Havendo condições de segurança, mantenham os alunos, funcionários e responsáveis na "
            "unidade escolar até que seja possível realizar o deslocamento.",
            "Coordenem ações para controle de água e de alimentos.",
            "Em caso de emergência, acionem os telefones 193 (Corpo de Bombeiros) e 199 (Defesa "
            "Civil).",
            _ACOMPANHAR_COR,
        ),
    ),
}


def orientacoes(estagio: int) -> str:
    """Corpo da mensagem de um estágio, sem o título nem o rodapé."""
    situacao, itens = _CONTEUDO[estagio]
    blocos = [f"- {frase}" for frase in situacao]
    blocos.append(_PROTOCOLO)
    blocos.extend(f"{n}. {item}" for n, item in enumerate(itens, start=1))
    return "\n\n".join(blocos)
