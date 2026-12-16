# Monitor COR Rio

Envia e-mail automático a uma lista de pessoas cadastradas quando muda o
**estágio operacional** da cidade do Rio de Janeiro ou o **nível de calor**,
conforme publicados pelo Centro de Operações Rio em <https://cor.rio/>.

Público: rede de contatos da Secretaria Municipal de Educação (SME-Rio) que
precisa ser avisada sem ficar acompanhando o site.

Mantido pela CIT/SME-Rio no repositório
[CIT-SME-RJ/monitor-cor-rio](https://github.com/CIT-SME-RJ/monitor-cor-rio).

> A fonte oficial é sempre o COR. O monitor apenas repassa o que o COR publica, e os
> e-mails remetem ao site do COR em caso de divergência.

## Como funciona

```
GitHub Actions (a cada 5 min)
  └─ python -m monitor_cor
       ├─ consulta  appcor.cor-rio.work/estagio_cidade   → estágio 1 a 5
       ├─ consulta  appcor.cor-rio.work/calor_api        → nível de calor 1 a 5
       ├─ compara com estado/estado.json (último valor visto)
       ├─ se mudou: envia um e-mail, destinatários em cópia oculta
       └─ grava o novo estado; o workflow faz commit do arquivo se ele mudou
```

| Módulo | Responsabilidade |
|---|---|
| `monitor_cor/fontes.py` | consulta e **valida** as respostas do COR |
| `monitor_cor/mudancas.py` | detecta mudanças e redige o e-mail |
| `monitor_cor/envio.py` | envio SMTP em lotes, em cópia oculta |
| `monitor_cor/estado.py` | leitura e gravação atômica do estado |
| `monitor_cor/config.py` | leitura e validação das variáveis de ambiente |
| `monitor_cor/__main__.py` | orquestra uma verificação |

### Decisões

- **Endpoints não documentados.** São os que a página inicial do cor.rio usa.
  Podem mudar sem aviso, por isso toda resposta é validada. Um formato
  inesperado é tratado como falha da fonte e **nunca** gera alerta para a rede.
- **Falhas da fonte.** Uma falha isolada é ignorada. A partir de 3 seguidas
  (cerca de 15 min), o administrador recebe **um** aviso e depois outro quando a
  fonte volta.
- **Primeira execução.** Só registra o estado atual, sem enviar nada.
- **Estado só é salvo depois do envio.** Se o SMTP falhar, a execução termina
  com erro (o GitHub avisa o dono do repositório) e a próxima tenta de novo.
  Se a falha ocorrer no meio dos lotes, quem já recebeu pode receber duas vezes.
- **Estado no repositório.** Um commit só acontece quando algo muda, e o
  histórico do arquivo vira um registro das mudanças de estágio e calor.
- **Só biblioteca padrão do Python**: não há dependência externa para manter.
- **Identificadores em português**, como a documentação.

## Configuração no GitHub

1. O repositório é **público**: assim o GitHub Actions é gratuito e ilimitado. O
   código e o `estado.json` não contêm dados pessoais; os e-mails ficam só nos Secrets.
   Se um dia ele precisar ser privado, atenção à cota: no plano gratuito são 2.000
   minutos/mês, e cada execução conta como 1 minuto. A cada 5 minutos são cerca de
   8.600 execuções por mês; seria preciso mudar o `cron` para `*/30 * * * *`.
2. Em **Settings → Secrets and variables → Actions**, crie os Secrets listados em
   [`.env.example`](.env.example): `SMTP_HOST`, `SMTP_PORTA`, `SMTP_USUARIO`,
   `SMTP_SENHA`, `EMAIL_REMETENTE`, `EMAIL_DESTINATARIOS`, `EMAIL_ADMIN`.
3. Em **Actions → Monitor COR Rio → Run workflow**, marque *Só enviar um e-mail de
   teste* para validar o SMTP. Esse teste envia só para o `EMAIL_ADMIN`.
4. Rode uma vez sem marcar a opção, para registrar o estado inicial. Depois disso
   o agendamento assume.

### Provedor de e-mail

- **Gmail**: `smtp.gmail.com`, porta 587. Exige verificação em duas etapas e uma
  *senha de app*; a senha normal da conta não funciona.
- **Microsoft 365 / Outlook institucional**: `smtp.office365.com`, porta 587.
  Muitas organizações desativam o envio SMTP autenticado; confirme com a TI.
- Use preferencialmente uma conta criada só para o monitor, nunca a pessoal.

### Limitações do GitHub Actions

- Execuções agendadas podem atrasar alguns minutos ou, em picos, ser puladas.
- Em repositórios públicos, o GitHub desativa workflows agendados após 60 dias
  sem atividade no repositório. Os commits de estado contam como atividade, mas
  em períodos longos sem mudança pode ser preciso reativar o workflow na aba Actions.

## Executar localmente

Requer Python 3.10 ou superior.

```powershell
python -m unittest discover -s tests -v
```

```powershell
$env:MODO_TESTE="1"; $env:CAMINHO_ESTADO="$env:TEMP\estado-cor.json"; python -m monitor_cor
```

Em modo teste o e-mail é impresso no terminal, não enviado.

## Dados pessoais

| Item | Detalhe |
|---|---|
| **Controlador** | Secretaria Municipal de Educação do Rio de Janeiro (SME-Rio). Operação técnica: CIT/SME-Rio. |
| **Dados tratados** | Endereço de e-mail de cada destinatário. Nenhum outro dado. |
| **Titulares** | Servidores, unidades e parceiros da SME cadastrados na lista. Não cadastre estudantes nem menores de idade. |
| **Finalidade** | Avisar sobre mudanças de estágio operacional e nível de calor da cidade, para apoiar decisões de funcionamento e proteção da rede. |
| **Base legal provável** | A definir com o Encarregado de dados da SME. Para e-mails funcionais de servidores e unidades: execução de políticas públicas (LGPD, art. 7º, III, e art. 23). Para endereços pessoais ou de pessoas externas: consentimento (art. 7º, I), com registro de quando e como cada pessoa pediu. |
| **Onde fica** | Apenas no Secret `EMAIL_DESTINATARIOS` do GitHub, criptografado e sem leitura pela interface depois de salvo. Não fica no código, no estado nem nos logs: o programa registra só a **quantidade** de destinatários. |
| **Quem acessa** | Administradores do repositório (podem substituir o Secret) e o provedor de SMTP, que processa o envio. |
| **Compartilhamento** | GitHub (Microsoft, EUA) e o provedor de e-mail escolhido. Há **transferência internacional** (LGPD, art. 33); informe isso no pedido de consentimento. |
| **Exposição entre destinatários** | Nenhuma: todos recebem em cópia oculta. |
| **Retenção e descarte** | Enquanto a pessoa quiser receber. Pedido de saída (respondendo ao e-mail): retirar o endereço do Secret em até 5 dias úteis. Ao desativar o monitor, apagar o Secret. |
| **Direitos do titular** | Acesso, correção e eliminação são atendidos editando o Secret. Como a lista não pode ser lida de volta no GitHub, mantenha uma cópia controlada fora do repositório (por exemplo, planilha com acesso restrito) e use-a como fonte ao atualizar o Secret. |
| **RIPD** | Não parece necessário: um dado simples (e-mail), sem dado sensível e de baixo risco. Reavalie se a lista virar canal institucional ou passar a incluir outros dados. |
| **Segurança** | Senha SMTP só em Secret; envio com TLS; validação de entrada nos endereços; o workflow só tem permissão de escrita no conteúdo do próprio repositório. |

Antes de cadastrar a lista, submeta este tratamento ao Encarregado de dados da
SME, para confirmar a base legal, registrar o tratamento no inventário e definir
o aviso de privacidade. Prefira uma conta de e-mail institucional como remetente.
