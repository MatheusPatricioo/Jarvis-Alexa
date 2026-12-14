# jarvis-skill

Skill da Alexa (pt-BR, Python, Alexa-hosted) que recebe a frase falada e publica um
comando no broker MQTT. Quem executa é o `jarvis-agent`, no PC. A skill responde na hora,
sem esperar o PC, porque a Alexa dá só uns 8 segundos para cada resposta.

## Frases

O nome de invocação é **"meu jarvis"** (a Alexa não aceita nome de uma palavra só).

| Você fala | Ação publicada |
|---|---|
| "Alexa, pede pro meu jarvis abrir o VS Code" | `open_app` com `target` = `vscode` |
| "Alexa, pede pro meu jarvis modo trabalho" | `start_work_setup` |
| "Alexa, pede pro meu jarvis modo jogo" | `start_game_mode` |
| "Alexa, pede pro meu jarvis bloquear o PC" | `lock_computer` |
| "Alexa, pede pro meu jarvis: papai chegou" | `arrived_home` |
| "Alexa, pede pro meu jarvis fazer ..." (qualquer coisa) | `free_text`, que o jarvis-brain resolve |

A voz do Jarvis vem do SSML `<voice name="Ricardo">` (voz pt-BR do Amazon Polly), diferente
da voz da Alexa. Troque em `JARVIS_VOICE`.

## Camadas

- `jarvis_skill/domain`: `PcCommand` (o JSON que vai para o PC) e `PublishError`.
- `jarvis_skill/application`: `VoiceCommands` decide o que publicar e o que responder;
  portas `CommandPublisher` e `RequestIdGenerator`; rotinas fixas e todas as falas.
- `jarvis_skill/infrastructure`: publicação MQTT com TLS, ids e leitura do `.env`.
- `jarvis_skill/presentation`: handlers da Alexa e o SSML. Só traduzem e falam.
- `lambda_function.py`: raiz de composição; expõe `lambda_handler`.

## Como subir (passo a passo)

1. No [Alexa Developer Console](https://developer.amazon.com/alexa/console/ask), crie uma
   skill **Custom**, idioma **Portuguese (BR)**, hospedagem **Alexa-hosted (Python)**.
2. Em **Build > Interaction Model > JSON Editor**, cole
   `skill-package/interactionModels/custom/pt-BR.json` e clique em **Build Model**.
3. Em **Code**, substitua os arquivos pelos de `lambda/` (sem a pasta `tests/`).
4. Ainda em **Code**, crie `lambda/.env` a partir de `lambda/.env.example` com o usuário do
   broker que só pode **publicar** em `jarvis/pc/commands`. Esse arquivo nunca vai para o GitHub.
5. Clique em **Deploy** e teste em **Test** (modo Development) falando ou digitando
   "pede pro meu jarvis bloquear o PC".

## Rodar os testes

```bash
cd jarvis-skill/lambda
python -m venv .venv
.venv\Scripts\activate
pip install --no-cache-dir -r requirements.txt pytest mypy ruff
pytest
```
