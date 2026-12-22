#!/bin/bash
# Instala o disparo do monitor neste servidor, ou troca o token se já instalado.
# Uso: sudo bash instalar.sh
set -euo pipefail

[ "$(id -u)" -eq 0 ] || { echo "Rode com sudo." >&2; exit 1; }
cd "$(dirname "$0")"
credencial=/etc/credstore.encrypted/monitor-cor-github-token
servico=monitor-cor-disparar

token="$(systemd-ask-password --timeout=0 'Cole o token do GitHub (nao aparece na tela) e tecle Enter:')"
token="$(printf '%s' "$token" | tr -d '[:space:]')"
[[ "$token" =~ ^github_pat_[A-Za-z0-9_]+$ ]] || {
  echo "Isso não parece um token fine-grained (começa com github_pat_). Nada foi alterado." >&2; exit 1; }

install -d -m 0755 /usr/local/libexec
install -d -m 0700 /etc/credstore.encrypted
install -m 0755 monitor-cor-disparar.sh /usr/local/libexec/monitor-cor-disparar
install -m 0644 monitor-cor-disparar.service monitor-cor-disparar.timer /etc/systemd/system/

# Cifrado com a chave deste servidor: o arquivo não serve em outra máquina.
umask 077
printf '%s' "$token" | systemd-creds encrypt --name=github-token - "$credencial.novo"
unset token
mv -f "$credencial.novo" "$credencial"
restorecon -R /usr/local/libexec/monitor-cor-disparar /etc/credstore.encrypted \
  "/etc/systemd/system/$servico.service" "/etc/systemd/system/$servico.timer"
systemctl daemon-reload

# Só agenda se um disparo de verdade funcionar.
if ! systemctl start "$servico.service"; then
  journalctl -u "$servico.service" -n 15 --no-pager
  echo "O disparo falhou; o agendamento não foi ativado agora." >&2
  exit 1
fi
systemctl enable --now "$servico.timer"
journalctl -u "$servico.service" -n 5 --no-pager
systemctl list-timers "$servico.timer" --no-pager
echo "Pronto: o monitor será disparado a cada 5 minutos."
