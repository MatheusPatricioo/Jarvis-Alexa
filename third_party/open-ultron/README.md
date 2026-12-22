# Open Ultron (Apache-2.0)

Partes do Jarvis foram adaptadas do Open Ultron
(https://github.com/codeWithNitish01), que por sua vez deriva do OpenJarvis.
O `LICENSE` e o `NOTICE` originais estão nesta pasta, como a licença Apache 2.0 exige.

Arquivos adaptados (cada um tem uma linha de crédito no topo ou na docstring):

- `jarvis-agent/jarvis_agent/domain/redaction.py` — esconder segredos (ultron_safety).
- `jarvis-agent/jarvis_agent/domain/pilot_safety.py` — pedir sim antes de enviar/instalar, nunca digitar senha (desktop_control).
- `jarvis-agent/jarvis_agent/application/confirmation_gate.py` — sim para sites não citados (pc_control).
- `jarvis-agent/jarvis_agent/infrastructure/windows_focus.py` — trazer janela já aberta para a frente (desktop_control.focus).
- `jarvis-agent/jarvis_agent/domain/heard_text.py` — interrupção pela voz e filtro de frases inventadas (ultron_desktop).
- `jarvis-agent/jarvis_agent/infrastructure/cloud_model.py` — provedores de nuvem grátis Gemini/OpenRouter (ultron_brain).
- `jarvis-agent/jarvis_agent/infrastructure/avatar_web/dust_orb.js` — orbe de poeira em WebGL2 (frontend neuralOrb.ts + orbStates.ts).
- `jarvis-agent/jarvis_agent/infrastructure/avatar_web/neural_sphere.js` — esfera leve em Canvas 2D do modo jogo (frontend neuralSphere.ts).

Ideias reescritas no nosso código, sem copiar o texto: ouvido leve (Whisper pequeno no
processador só para "Jarvis"), fala frase por frase, IA local sempre aquecida e liberando a
placa durante jogos, busca no DuckDuckGo antes de perguntas atuais, memória e lembretes.

O Jarvis não copia o visual humanoide nem o modelo de voz WeSpeaker citados no NOTICE.
