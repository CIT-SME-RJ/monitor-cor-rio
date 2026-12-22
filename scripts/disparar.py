"""Dispara o workflow do monitor no GitHub. Chamado pela tarefa agendada do Windows.

O cron do GitHub não cumpre o intervalo de 5 minutos (ver "Agendamento" no README).
Rodar com pythonw.exe, para não piscar janela. Usa o login que o gh já guarda no
Windows: não há token aqui. O código de saída aparece em "Último resultado".
"""

import shutil
import subprocess
import sys

GH = shutil.which("gh") or r"C:\Program Files\GitHub CLI\gh.exe"
COMANDO = [GH, "workflow", "run", "monitor.yml", "-R", "CIT-SME-RJ/monitor-cor-rio", "--ref", "main"]

if __name__ == "__main__":
    sem_janela = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    resultado = subprocess.run(
        COMANDO, stdin=subprocess.DEVNULL, capture_output=True, timeout=60, creationflags=sem_janela
    )
    sys.exit(resultado.returncode)
