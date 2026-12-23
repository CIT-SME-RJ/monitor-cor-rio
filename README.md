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
       ├─ se mudou: envia um e-mail pelo Microsoft Graph, destinatários em cópia oculta
       └─ grava o novo estado; o workflow faz commit do arquivo se ele mudou
```

### Envio sem senha

```
GitHub Actions ──token OIDC (repo CIT-SME-RJ/monitor-cor-rio, branch main)──► Entra ID
Entra ID ──confere a credencial federada do app "monitor-cor-rio"──► token do Graph
Graph /users/<caixa remetente>/sendMail ──RBAC do Exchange: só essa caixa──► envio
```

Não existe senha, client secret nem certificado guardado em lugar nenhum. O
Entra ID só aceita tokens emitidos pelo GitHub para este repositório na branch
`main`. O aplicativo só consegue enviar como a caixa remetente.

| Módulo | Responsabilidade |
|---|---|
| `monitor_cor/fontes.py` | consulta e **valida** as respostas do COR |
| `monitor_cor/mudancas.py` | detecta mudanças e redige o e-mail |
| `monitor_cor/textos.py` | orientações da SME por estágio, enviadas à rede (`TEXTOS_APROVADOS = False` volta ao aviso curto) |
| `monitor_cor/envio.py` | autenticação federada e envio pelo Graph, em lotes e em cópia oculta |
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
- **Graph em vez de SMTP.** O SMTP com usuário e senha no Exchange Online passa
  a vir desligado por padrão a partir do fim de 2026 e será removido. O Graph com
  credencial federada não depende de senha nem de segredo com validade.
- **Cópia em "Itens enviados".** Os alertas ficam salvos na caixa remetente, como
  trilha de auditoria dentro do tenant.
- **Respostas vão para o `EMAIL_ADMIN`.** A caixa remetente é compartilhada e
  ninguém a acompanha; o "responder para" aponta para o administrador, que recebe
  os pedidos de saída da lista e os atende atualizando o Secret.
- **Estado só é salvo depois do envio.** Se o envio falhar, a execução termina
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
2. Faça a configuração no Microsoft 365 (seção abaixo).
3. No **repositório** (não na organização), em **Settings → Secrets and variables →
   Actions → New repository secret**, crie os Secrets listados em
   [`.env.example`](.env.example): `MS_TENANT_ID`, `MS_CLIENT_ID`,
   `EMAIL_REMETENTE`, `EMAIL_DESTINATARIOS` (um por linha), `EMAIL_ADMIN`.
4. Em **Actions → Monitor COR Rio → Run workflow**, marque *Só enviar um e-mail de
   teste* para validar o envio. Esse teste envia só para o `EMAIL_ADMIN`.
5. Rode uma vez sem marcar a opção, para registrar o estado inicial. Depois disso
   o agendamento assume.

## Agendamento

O disparo pontual vem de fora do GitHub: um timer do systemd em um servidor da CIT chama
o workflow a cada 5 minutos. O `cron` do workflow continua só como reserva.

Os arquivos estão em [`servidor/`](servidor/). Para instalar, ou para trocar o token, copie
a pasta para o servidor e rode lá:

```bash
sudo bash instalar.sh
```

- **Token:** *fine-grained*, com dono `CIT-SME-RJ`, acesso só a este repositório e permissão
  *Actions: Read and write*. Fica cifrado em `/etc/credstore.encrypted/`.
- **Vencimento:** com o token vencido, o disparo para e resta só o `cron`, que atrasa horas.
  Gere outro antes da data e rode `instalar.sh` de novo.
- **Aviso de falha:** se o último disparo tiver mais de 30 minutos, o `cron` manda um e-mail
  só ao `EMAIL_ADMIN`, repete a cada 24 horas e avisa quando normalizar. Como depende do
  `cron`, o aviso pode levar horas.
- **Conferir no servidor:** `sudo journalctl -u monitor-cor-disparar -n 20`.
- **Reserva manual:** `scripts/disparar.py`, para uma tarefa agendada do Windows em um
  computador com o `gh` autenticado.

## Configuração no Microsoft 365

Feita uma única vez por um administrador do tenant.

1. **Caixa remetente.** No Centro de administração do Exchange: Destinatários →
   Caixas de correio → Adicionar caixa de correio compartilhada (ex.:
   `alertas-cor@dominio`). Não precisa de licença e não tem login próprio.
2. **Registro de aplicativo.** No Entra admin center: Registros de aplicativo →
   Novo registro `monitor-cor-rio`, somente este diretório, sem URI de
   redirecionamento. Anote o ID do aplicativo (cliente) e o ID do diretório
   (locatário). Em Aplicativos empresariais, anote a ID do objeto do mesmo app.
3. **Credencial federada.** No registro: Certificados e segredos → Credenciais
   federadas → Adicionar → cenário **Outro emissor**, com:
   - Emissor: `https://token.actions.githubusercontent.com`
   - Identificador do assunto:
     `repo:CIT-SME-RJ@288094051/monitor-cor-rio@1499495384:ref:refs/heads/main`
   - Público: `api://AzureADTokenExchange`

   **Não use o modelo "GitHub Actions deploying Azure resources".** Este
   repositório usa o formato *imutável* de subject OIDC do GitHub, que inclui
   os IDs numéricos da organização e do repositório. O modelo do Entra gera o
   formato antigo (`repo:CIT-SME-RJ/monitor-cor-rio:...`), e o token é recusado
   com `invalid_client` (`AADSTS70021` ou `AADSTS700213`). O prefixo correto pode ser consultado com:

   ```powershell
   & 'C:\Program Files\GitHub CLI\gh.exe' api repos/CIT-SME-RJ/monitor-cor-rio/actions/oidc/customization/sub
   ```

   O formato imutável também protege contra reaproveitamento de nome: se o
   repositório for apagado e recriado com o mesmo nome, os IDs mudam e o novo
   repositório não herda o acesso.
4. **Não** conceda `Mail.Send` em Permissões de API: daria acesso a todas as
   caixas do tenant. A permissão vem do passo 5, restrita à caixa remetente.
5. **Permissão restrita (PowerShell do Exchange Online):**

   ```powershell
   New-ServicePrincipal -AppId <CLIENT_ID> -ObjectId <OBJECT_ID_APP_EMPRESARIAL> -DisplayName "monitor-cor-rio"
   ```

   ```powershell
   New-ManagementScope -Name "monitor-cor-rio-remetente" -RecipientRestrictionFilter "PrimarySmtpAddress -eq 'alertas-cor@dominio'"
   ```

   ```powershell
   New-ManagementRoleAssignment -App <CLIENT_ID> -Role "Application Mail.Send" -CustomResourceScope "monitor-cor-rio-remetente"
   ```

   Para conferir, rode o comando abaixo. Deve responder `InScope: True` para a
   caixa remetente e `False` para qualquer outra. Mudanças levam de 30 min a 2 h
   para valer.

   ```powershell
   Test-ServicePrincipalAuthorization -Identity <CLIENT_ID> -Resource alertas-cor@dominio
   ```

Se o repositório for recriado ou a branch mudar de nome, a credencial federada
precisa ser atualizada; senão o Entra ID recusa o token e o envio falha.

### Diagnóstico de falhas de envio

O log da execução (aba Actions) mostra só códigos de erro, nunca e-mails ou tokens:

| Mensagem no log | Causa provável |
|---|---|
| `token do Entra ID: HTTP 401 invalid_client AADSTS70021` (ou `AADSTS700213`) | Identificador do assunto da credencial federada não bate com o do GitHub (ver passo 3). |
| `token do Entra ID: HTTP 400 ... AADSTS700016` | `MS_CLIENT_ID` errado ou aplicativo em outro tenant. |
| `token do Entra ID: HTTP 400 ... AADSTS90002` | `MS_TENANT_ID` errado. |
| `envio pelo Graph: HTTP 403 ErrorAccessDenied` | Permissão do Exchange ausente, ainda não propagada (30 min a 2 h) ou escopo com endereço diferente de `EMAIL_REMETENTE`. |
| `token OIDC do GitHub indisponível` | Workflow sem `permissions: id-token: write`, ou execução fora do GitHub Actions. |

### Limitações do GitHub Actions

- O agendamento do GitHub **não cumpre** o `*/5`: entre 16 e 22/12/2026 o intervalo
  real foi de 4h53 em média e chegou a 9h28. Ele é só a reserva (ver "Agendamento").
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

Em modo teste o e-mail é impresso no terminal, não enviado. O envio real só
funciona dentro do GitHub Actions, porque depende do token OIDC do workflow.

## Dados pessoais

| Item | Detalhe |
|---|---|
| **Controlador** | Secretaria Municipal de Educação do Rio de Janeiro (SME-Rio). Operação técnica: CIT/SME-Rio. |
| **Dados tratados** | Endereço de e-mail de cada destinatário. Nenhum outro dado. |
| **Titulares** | Servidores, unidades e parceiros da SME cadastrados na lista. Não cadastre estudantes nem menores de idade. |
| **Finalidade** | Avisar sobre mudanças de estágio operacional e nível de calor da cidade, para apoiar decisões de funcionamento e proteção da rede. |
| **Base legal provável** | A definir com o Encarregado de dados da SME. Para e-mails funcionais de servidores e unidades: execução de políticas públicas (LGPD, art. 7º, III, e art. 23). Para endereços pessoais ou de pessoas externas: consentimento (art. 7º, I), com registro de quando e como cada pessoa pediu. |
| **Onde fica** | No Secret `EMAIL_DESTINATARIOS` do GitHub, criptografado e sem leitura pela interface depois de salvo, e nas cópias em "Itens enviados" da caixa remetente no Microsoft 365 da SME (trilha de auditoria). Não fica no código, no estado nem nos logs: o programa registra só a **quantidade** de destinatários. |
| **Quem acessa** | Administradores do repositório (podem substituir o Secret) e quem tiver acesso delegado à caixa compartilhada remetente. |
| **Compartilhamento** | GitHub (operador, servidores nos EUA) e Microsoft 365 do tenant da SME, que processa o envio. Há **transferência internacional** (LGPD, art. 33) pelo GitHub; registre isso no inventário de tratamento. |
| **Exposição entre destinatários** | Nenhuma: todos recebem em cópia oculta. |
| **Retenção e descarte** | Enquanto a pessoa quiser receber. Pedido de saída (respondendo ao e-mail): retirar o endereço do Secret em até 5 dias úteis. Ao desativar o monitor, apagar o Secret. Para "Itens enviados", aplique uma política de retenção na caixa remetente (sugestão: 12 meses). |
| **Direitos do titular** | Acesso, correção e eliminação são atendidos editando o Secret. Como a lista não pode ser lida de volta no GitHub, mantenha uma cópia controlada fora do repositório (por exemplo, planilha com acesso restrito) e use-a como fonte ao atualizar o Secret. |
| **RIPD** | Não parece necessário: um dado simples (e-mail), sem dado sensível e de baixo risco. Reavalie se a lista virar canal institucional ou passar a incluir outros dados. |
| **Segurança** | Nenhuma senha ou segredo de autenticação: credencial federada restrita a este repositório e branch; aplicativo autorizado a enviar só pela caixa remetente (RBAC do Exchange); tráfego em HTTPS; validação de entrada nos endereços e IDs; erros registram só códigos, nunca e-mails ou tokens; o workflow só tem escrita no próprio repositório. |

Antes de cadastrar a lista, submeta este tratamento ao Encarregado de dados da
SME, para confirmar a base legal, registrar o tratamento no inventário e definir
o aviso de privacidade. Prefira uma conta de e-mail institucional como remetente.
