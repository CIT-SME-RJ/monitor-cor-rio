#!/bin/bash
# Dispara o workflow do monitor no GitHub. Chamado por monitor-cor-disparar.service.
set -euo pipefail

URL="https://api.github.com/repos/CIT-SME-RJ/monitor-cor-rio/actions/workflows/monitor.yml/dispatches"
token="$(tr -d '[:space:]' < "${CREDENTIALS_DIRECTORY:?rode pelo systemd}/github-token")"

# O token vai pela entrada padrão: como argumento, apareceria na lista de processos.
# "|| true": em falha de rede o curl já escreve o erro e devolve o código 000.
codigo="$(printf 'header = "Authorization: Bearer %s"\n' "$token" |
  curl --config - --silent --show-error --max-time 30 --output /dev/null \
    --write-out '%{http_code}' --request POST \
    --header 'Accept: application/vnd.github+json' \
    --header 'X-GitHub-Api-Version: 2022-11-28' \
    --user-agent 'monitor-cor-rio/1.0' \
    --data '{"ref":"main"}' "$URL")" || true

case "$codigo" in
  2??) echo "Monitor disparado (HTTP $codigo)." ;;
  401) echo "Token inválido ou vencido (HTTP 401). Rode instalar.sh com um novo." >&2; exit 1 ;;
  403|404) echo "Token sem permissão de Actions no repositório (HTTP $codigo)." >&2; exit 1 ;;
  *) echo "O GitHub não aceitou o disparo (HTTP ${codigo:-000})." >&2; exit 1 ;;
esac
