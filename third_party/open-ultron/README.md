# Open Ultron (Apache-2.0)

Partes do Jarvis foram adaptadas do Open Ultron
(https://github.com/codeWithNitish01), que por sua vez deriva do OpenJarvis.
O `LICENSE` e o `NOTICE` originais estão nesta pasta, como a licença Apache 2.0 exige.

Arquivos adaptados (cada um tem uma linha de crédito no topo ou na docstring):

- `jarvis-agent/jarvis_agent/domain/redaction.py` — esconder segredos (ultron_safety).
- `jarvis-agent/jarvis_agent/domain/pilot_safety.py` — pedir sim antes de enviar/instalar, nunca digitar senha (desktop_control).
- `jarvis-agent/jarvis_agent/application/confirmation_gate.py` — sim para sites não citados (pc_control).

O Jarvis não copia o visual humanoide nem o modelo de voz WeSpeaker citados no NOTICE.
