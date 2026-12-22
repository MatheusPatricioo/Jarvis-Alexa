# jarvis-agent

O agente que roda no PC. Ele conecta no broker MQTT (só conexão de saída),
escuta `jarvis/pc/commands`, executa apenas ações da allowlist e publica o
resultado em `jarvis/pc/events`.

Cobre as **Etapas 1 e 2** do roadmap: o PC obedece a uma mensagem e a
primeira ação de verdade, `open_app`.

> Tudo fica no disco **D:**, porque o C: não tem espaço.

## Como o código está dividido

Arquitetura em camadas. A dependência só aponta para dentro:
`infrastructure` → `application` → `domain`.

```
minerva_agent/
├── domain/            regras puras, sem biblioteca externa
│   ├── command.py            Command (o que pediram)
│   ├── action_result.py      ActionResult (done ou failed)
│   ├── command_outcome.py    CommandOutcome (o evento de volta)
│   ├── action.py             Action, a interface de cada ação (Strategy)
│   └── errors.py             InvalidCommandError, AppLaunchError
├── application/       casos de uso, só falam com interfaces
│   ├── ports.py              CommandParser, AppCatalog, AppLauncher, CommandOutcomeListener
│   ├── action_registry.py    a allowlist de ações
│   ├── process_command.py    ProcessCommandUseCase: payload in, outcome out
│   └── actions/open_app.py   OpenAppAction
├── infrastructure/    detalhes: JSON, MQTT, Windows, logs, .env
│   ├── json_command_parser.py
│   ├── json_app_catalog.py
│   ├── subprocess_app_launcher.py
│   ├── mqtt_listener.py
│   ├── mqtt_event_publisher.py
│   ├── logging_outcome_listener.py
│   └── config.py
└── main.py            composition root: único lugar que conhece as classes concretas
```

**Padrões usados, e por quê:**

- **Strategy:** cada ação é uma classe com `name` e `execute(command)`. Nova ação = nova classe registrada no `main.py`, sem mexer no resto (aberto/fechado).
- **Registry (allowlist):** `ActionRegistry` só roda ação registrada. O resto volta `failed`.
- **Observer:** `ProcessCommandUseCase` avisa todos os `CommandOutcomeListener`. Hoje são dois: um publica no MQTT, outro grava no log. Avisar a Alexa depois é só mais um listener.
- **Ports and adapters:** a aplicação depende de interfaces (`ports.py`); JSON, MQTT e `subprocess` ficam na infraestrutura e entram pelo construtor (inversão de dependência).

## minerva-brain: IA local primeiro, Claude Code no complexo

O comando `{"action": "free_text", "text": "abre o YouTube"}` (e o modo piloto) passa por
uma IA, que só escolhe uma ação da allowlist: `open_app`, `open_url` (só `https://`) ou
`create_project` (só dentro de `PROJECTS_ROOT`, sem sobrescrever). Não usa API paga.

- **Modelo local na GPU:** Ollama portátil em `D:\projetos\ollama` (programa em `bin`,
  modelos em `models`), modelo `qwen3:8b`. Com `OLLAMA_EXECUTABLE` e
  `OLLAMA_DATA_DIRECTORY` no `.env`, a Minerva liga o Ollama sozinho se ele não estiver no ar.
- **Claude Code:** o `claude -p` já logado no PC (plano do Matheus), sem ferramentas: só
  responde texto, quem executa é a Minerva.
- **Sempre aquecido:** o modelo local fica carregado na placa e é aquecido ao ligar. Quando
  um jogo abre (`GAME_PROCESSES`, padrão `cs2.exe`, ou o Windows em tela cheia de jogo), o
  Minerva tira o modelo da placa; quando o jogo fecha, carrega e aquece de novo.
- **Nuvem grátis (desligada até ter chave):** Gemini ou OpenRouter. Para ligar, crie a conta
  no site do provedor, dê dois cliques em `Chave-nuvem.cmd` e cole a chave na janela: ela
  fica só em `cloud-keys.json` na pasta de dados no D (fora do git). Sem chave, a nuvem é
  pulada. Texto com segredo é escondido antes de sair, e o modo piloto nunca usa a nuvem.
  `CLOUD_PROVIDER` (`gemini` ou `openrouter`) e `CLOUD_MODEL` trocam provedor e modelo.
- **Modelo local menor (opcional):** `LOCAL_FAST_MODEL` (por exemplo `qwen3:4b`, baixado no
  Ollama do D) entra antes do modelo grande no papo simples.
- **Busca grátis:** pergunta de agora (cotação, placar, notícia, "hoje") busca no
  DuckDuckGo antes de responder; pergunta pessoal nunca vai para a busca.
- **Ordem configurável:** padrão `AI_SIMPLE_ORDER=cloud,local_fast,local,claude_code` e
  `AI_COMPLEX_ORDER=claude_code,cloud,local` (modelo sem configuração é pulado). Se um modelo falha (fora do ar, timeout) ou dá
  resposta que não serve, o próximo da lista responde (`ModelRouter`).
- **O que é "complexo":** basta um destes: a tarefa está em `AI_COMPLEX_TASKS` (`free_text`,
  `pilot`), a frase tem `AI_COMPLEX_MIN_WORDS` palavras ou mais (padrão 20, um ponto de
  partida para ajustar; 0 desliga) ou tem uma palavra de `AI_COMPLEX_KEYWORDS`. O modelo
  local também pode responder `escalate` quando não tem certeza, e a frase sobe.
- **A IA só propõe:** cada ação valida o próprio parâmetro antes de rodar, e ação fora da
  allowlist é recusada e fica no log.
- **Sem ação que sirva:** a resposta é "não sei fazer isso ainda" e nada roda.

No código: porta `TextModel` com dois adaptadores (`OllamaModel`, `ClaudeCodeModel`),
`ModelRouter` na aplicação e a regra `ComplexityRule` no domínio.
## Canal de voz: celular e microfones do quarto

`python -m minerva_agent.voice_main` liga o segundo canal de entrada, ao lado do MQTT.

```
celular (Termux) ──TCP + token──┐
microfones do PC ───────────────┼─> corte por silêncio ─> Whisper na GPU ─> "minerva ..."?
                                                                                  │
                         frase conhecida ("abre o chrome") ─> ação direto, sem IA │
                         qualquer outra frase ──────────────> free_text (IA) ────┘
```

- **O celular só escuta.** `phone/stream-mic.sh` manda o microfone para o PC pela rede
  de casa; a primeira linha é o `VOICE_PHONE_TOKEN`, e conexão com token errado é fechada.
- **O PC transcreve e decide.** Whisper (`faster-whisper`, modelo `large-v3-turbo`)
  roda na GPU; sem as DLLs CUDA, cai para a CPU.
- **Sem IA para o simples:** abrir app do `apps.json`, abrir um domínio falado
  ("abre o site youtube ponto com"), bloquear o PC e rodar uma rotina pelo nome.
  O resto vai para a IA (local primeiro, Claude Code no complexo).
- **Só fala com "minerva" no começo** vira comando (`VOICE_WAKE_WORD`).
- **Mais microfones no quarto:** `VOICE_MICROPHONES=default,USB Mic`; cada um aparece
  no log com o próprio nome (`pc-mic-1`, `pc-mic-2`).

Instalação, tudo no D:

```powershell
cd D:\projetos\jarvis-alexa\jarvis-agent
uv venv --python 3.13 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements-gpu.txt
# .env: WHISPER_MODEL_DIRECTORY, VOICE_PHONE_TOKEN e/ou VOICE_MICROPHONES (veja .env.example)
.venv\Scripts\python.exe -m minerva_agent.voice_main
```

O modelo (cerca de 1,6 GB) é baixado na primeira frase para `WHISPER_MODEL_DIRECTORY`.
A porta `VOICE_PHONE_PORT` (8775) precisa estar liberada no firewall do Windows só para a
rede privada.

Ideias do Open Ultron (Apache-2.0) usadas aqui: o celular pareado por chave e o
faster-whisper como transcrição local. Nenhum arquivo dele foi copiado.

### Atalho para falar sem dizer "Minerva"

Aperte **Ctrl+Alt+J** em qualquer app: o avatar fica em "ouvindo" e a próxima frase (nos
10 s seguintes) vale como se começasse com "Minerva". Para trocar a tecla, use
`VOICE_HOTKEY=ctrl+shift+space` no `.env`; `VOICE_HOTKEY=` vazio desliga. Se outro app já
usa a combinação, o log avisa e o atalho fica desligado.

### Só a voz do dono dá comando

Duas camadas contra áudio de fundo (um vídeo tocando "Minerva, ..." perto do microfone),
as duas locais:

1. **Palavra de ativação:** só frase que começa com `VOICE_WAKE_WORD` (padrão `minerva`), ou
   que vem logo depois do Ctrl+Alt+J, vira comando.
2. **Impressão digital da voz:** com `SPEAKER_MODEL` no `.env`, a Minerva compara a voz de
   cada comando com a voz cadastrada (modelo WeSpeaker ResNet34 via sherpa-onnx, na CPU,
   cerca de 60 ms por frase). Abaixo de `SPEAKER_THRESHOLD` (padrão 0,5), o comando é
   ignorado e o log diz a semelhança. Só frases que começaram com "Minerva" passam por essa
   conferência; a conversa da sala não gasta nada.

Cadastro (uma vez, ou de novo se trocar de microfone):

```powershell
Cadastrar-voz.cmd          # lê 6 frases, 5 s cada, no microfone de VOICE_MICROPHONES
Cadastrar-voz.cmd --test   # Enter grava 3 s e mostra a semelhança e se aceita ou recusa
```

A voz fica em `voiceprint.json` (ou `VOICEPRINT_FILE`), fora do git: é dado biométrico e
só existe neste PC. Para calibrar, rode o `--test` falando você e depois com um vídeo
tocando: ponha o `SPEAKER_THRESHOLD` entre as duas faixas de números. Com vozes sintéticas
do Windows, a mesma voz deu 0,91 a 0,93 e outra voz 0,24 a 0,28; voz real no microfone dá
números menores, por isso o teste.
### A Minerva fala

Respostas, perguntas de "confirma?", falhas e um "Pronto." quando uma ação dá certo saem
em voz, além do balão perto do relógio. A voz roda na CPU (a GPU fica livre para jogo e
para o Whisper):

- `TTS_MODEL_DIR`: voz Piper pt-BR (`vits-piper-pt_BR-faber-medium`, do release oficial do
  sherpa-onnx, dados CC0) em `D:\projetos\_uv\models\tts`. Sem ela, usa a voz do Windows
  `TTS_VOICE` (Microsoft Maria).
- `TTS=off` cala a Minerva; `TTS_SPEED` (0,5 a 2), `TTS_VOLUME` (0 a 1) e `TTS_MAX_CHARS`
  (resposta longa: a voz lê as frases inteiras até esse tamanho, a tela mostra tudo).
- Ele não se ouve: enquanto fala, o que os microfones captam é descartado, e mais
  `TTS_ECHO_TAIL_MS` depois (eco da sala). Um "sim" dito depois da pergunta vale.
- No "confirma?", valem "sim", "confirma", "confirmo", "confirmado", "pode", "claro",
  "isso", "ok" ou repetir a ordem ("fecha o CS2", "pode fechar o Counter-Strike"). Qualquer
  "não", "espera", "mas" ou palavra fora da resposta cancela.
- Fala frase por frase: a próxima frase é preparada enquanto a atual toca. Dizer "Minerva", ou
  uma frase sua de três palavras ou mais que não seja eco dele, interrompe a fala (só na voz
  do dono).
- A bolinha pulsa com a própria voz dele enquanto fala.
- Voz melhor com o [VoiceStudio](https://github.com/debpalash/VoiceStudio) (app local, na
  GPU): `TTS_ENGINE=voicestudio`. A Minerva só chama a API local dele
  (`TTS_VOICESTUDIO_URL`, padrão `http://127.0.0.1:3900`, só aceita endereço deste PC);
  `TTS_VOICESTUDIO_VOICE` é o perfil de voz criado no app (original ou clonado da sua voz,
  nunca de outra pessoa) e `TTS_VOICESTUDIO_MODEL` o motor (`omnivoice`). Com o app fechado
  ou lento (mais de 8 s), a Piper fala e o VoiceStudio é tentado de novo depois de 60 s.
  A voz em uso ("Jarvis fem young low s5") é feminina e foi desenhada no próprio
  VoiceStudio só pela descrição do OmniVoice "female, young adult, low pitch" (semente 5),
  sem amostra de ator nem de pessoa real e sem etiqueta de sotaque. Fala em pt-BR com
  `TTS_SPEED=0.95`.
  Sotaque: um perfil desenhado sem `ref_text` grava a amostra de referência com um texto
  em inglês, e a voz imita essa amostra; por isso as vozes anteriores tinham sotaque
  estrangeiro. Esta foi criada com uma frase em português como `ref_text`.
  Foi escolhida entre doze gerações (jovem ou meia-idade, grave ou média, três sementes)
  medindo arquivos, sem tocar som. O Whisper detectou português com 99,9 a 100% de certeza
  em todas e entendeu todas as palavras da frase de teste. Esta é a mais grave (217 a
  249 Hz) e acertou 35 de 38 palavras em quatro frases extras. Numa RTX 4060, a frase de
  teste (duas orações) levou de 2,3 a 2,7 s; a Minerva fala frase por frase.
  As anteriores (masculinas, como "Jarvis low 5 (s777)") continuam no VoiceStudio. Ritmo, calma e
  ironia não são etiquetas do OmniVoice: vêm do texto e de `TTS_SPEED`. O VoiceStudio fica em `D:\apps` e abre pelo atalho, que guarda tudo no D.
- Efeito de "IA mordomo" em qualquer voz (VoiceStudio, Piper ou Windows):
  - `TTS_EFFECT=on` liga um eco curto (reflexos de 45 a 230 ms, como num salão pequeno) e um
    toque metálico (atrasos de 1 a 4 ms e uma modulação lenta e rasa).
  - `TTS_EFFECT_ECHO` e `TTS_EFFECT_METAL` vão de 0 a 1 (padrão 0,3).
  - Leva cerca de 2 ms por frase e o Whisper entende a voz igual com e sem o efeito.
  - Amostras para ouvir: `D:\apps\jarvis-voz-amostras`.
- A Minerva chama o dono de "senhor": está no prompt de todas as IAs (local, nuvem e Claude)
  e nas frases fixas ("Estou ouvindo, senhor.", "Pronto, senhor.", "confirma, senhor?").
  Licença: o app é AGPL-3.0 e os pesos padrão do OmniVoice são CC-BY-NC (uso pessoal,
  não comercial); nenhum código dele está neste repositório.

Para acordar: "Minerva, acorda", "acorda, Minerva" ou "Minerva, tá aí?" deixam ele ouvindo a
próxima frase sem precisar repetir "Minerva". Fechar app, apagar, encerrar processo ou
desligar sempre pergunta "confirma?": `CONFIRM_DESTRUCTIVE` e `CONFIRM_ELEVATED` aceitam
só `ask` ou `deny`.

### Conversa

- Depois de cada resposta, a próxima frase em até 20 s não precisa de "Minerva".
- Ele lembra as últimas 6 trocas (só na memória; esquece depois de 5 min parado), então
  "quem foi Santos Dumont?" e depois "e o que ele inventou?" funciona. Uma continuação vai
  para o mesmo modelo da pergunta que ela segue.
- Conversa livre: perguntas, explicações, papo, piada, "o que você sabe fazer?". Resposta
  curta, feita para ser falada. Nunca diz que fez algo no PC sem ter uma ação para isso.
- Mídia: "pausa a música", "continua", "próxima música", "música anterior" (teclas de mídia
  do Windows, valem para Spotify, YouTube etc.).
- Spotify: "abre o Spotify e toca Nightmare do Avenged Sevenfold" abre o app nessa música
  exata (nome e artista têm que bater, nunca o primeiro resultado qualquer) e confere pelo
  título da janela se começou. A música é procurada no catálogo do próprio Spotify quando as
  chaves grátis estão salvas (crie um app em developer.spotify.com, dê dois cliques em
  `Chave-spotify.cmd` e cole Client ID e Client secret: ficam só em `cloud-keys.json` no D);
  sem elas, numa busca na web (DuckDuckGo, depois Bing), que às vezes bloqueia ou não acha.
  Pedindo um artista ou uma playlist dele ("toca Avenged Sevenfold no Spotify", "dá play
  numa playlist do Avenged Sevenfold"), ela abre uma música desse artista, porque abrir só a
  página ou a busca nunca começa a tocar. Sem nada que bata, o app abre na busca.
- Lembrete e timer: "me lembra de tirar a pizza daqui a 10 minutos", "timer de 5 minutos"
  (até 24 h). Ficam em `reminders.db` (SQLite) na pasta de dados no D e sobrevivem a fechar o
  Minerva. "Quais são meus lembretes?" lista; "cancela o lembrete da pizza" e "cancela todos
  os lembretes" perguntam "confirma?" antes.
- Memória: "lembra que a senha do wifi fica na gaveta", "o que você lembra sobre wifi?",
  "esquece o wifi" (pergunta antes). Fica em `memories.json` na pasta de dados no D.
- Ouvido leve: um Whisper pequeno (`WAKE_WHISPER_MODEL`, padrão `tiny`) no processador só
  confere se a frase chama a Minerva; o Whisper grande da placa só roda depois disso, ou
  durante uma conversa já aberta. `WAKE_GATE=off` volta ao jeito antigo.
  Medição do nome "Minerva", sem tocar som: 120 frases com o nome e 180 sem ele, geradas
  em arquivo por cinco vozes do VoiceStudio e pela Piper, em duas velocidades.
  - Ouvido leve: reconheceu o nome em 112 de 120. Em 10 de 180 frases sem o nome ele ouviu
    "minerva", quase sempre em "minha irmã". Isso só gasta uma transcrição do Whisper grande.
  - Whisper grande, que decide: atendeu 114 de 120 e nenhuma das 180 sem o nome.
  - Erros de escrita medidos ("meneva", "nenerva", "ninerva", "mineva", e "em Minerva" no
    lugar de "Ei, Minerva") também acordam a Minerva. Frases que o
  Whisper inventa no silêncio ("obrigado por assistir", "legendas por...") são ignoradas.
- Bandeja: a bolinha do ícone muda de cor com o estado, e "Microfone mudo" no menu faz ele
  parar de ouvir até desmarcar.

## Avatar na tela

Enquanto o canal de voz roda, o avatar mostra o que a Minerva está fazendo:

| Estado | Quando |
|---|---|
| parado | esperando |
| ouvindo | alguém começou a falar perto de um microfone |
| pensando | ouviu "Minerva" e está decidindo o que fazer |
| falando | terminou e mostra a resposta (por enquanto 3 s, até existir voz de resposta) |

Para ver: ligue o `voice_main` e abra `http://127.0.0.1:8776` no navegador. A página só
aceita conexões deste PC.

O desenho fica em `avatar/`, um arquivo por estado (`idle`, `listening`, `thinking`,
`speaking`), em imagem ou vídeo. Para trocar, substitua os arquivos e aperte F5. Veja
`avatar/README.md`. Para usar outra pasta, aponte `AVATAR_DIRECTORY` para ela.

Para conferir um desenho novo sem microfone nem Whisper, rode a prévia. Ela abre o
navegador e troca de estado a cada 3 s:

```powershell
.venv\Scripts\python.exe -m minerva_agent.avatar_preview            # pasta avatar/
.venv\Scripts\python.exe -m minerva_agent.avatar_preview D:\meu-avatar
```

Família "Poeira" (no Avatar Studio): o orbe de poeira do Open Ultron (WebGL2, cerca de
100 mil grãos e uma rede de sinapses), pintado com a cor principal do preset e desenhado só no
quadrado do orbe. Parado e em silêncio, todos os orbes caem para 15 quadros por segundo.
Se o computador não roda o orbe de poeira, o orbe clássico aparece no lugar.

Modo jogo: com um jogo aberto, a página troca qualquer orbe por uma esfera leve em Canvas 2D
(sem WebGL), a 15 quadros por segundo, e volta sozinha quando o jogo fecha.

No código, o avatar é a porta `AvatarDisplay`. O pipeline de voz só diz o estado; quem
desenha é o adaptador (`HeldAvatarState` + `AvatarServer`). A ideia do avatar com estados
vem do Open Ultron (Apache-2.0); nenhum arquivo dele foi copiado.

### Avatar Studio: opções do orbe

O Studio (`http://127.0.0.1:8776/studio`, ou "Minerva, abre o estúdio do avatar") edita o
preset com prévia ao vivo. Um preset é só dado (JSON validado em
`domain/avatar_preset.py`): número fora da faixa é cortado, chave desconhecida é jogada
fora, e nenhum preset roda código nem dá permissão nova.

| Opção | Onde | O que faz |
|---|---|---|
| Cascas de vidro (0 a 3) | Aparência | esferas translúcidas em volta do núcleo (os "shells" do Stage 9) |
| Forma | Forma | 1 orbe, 2 orbe expandido (cascas, anéis abertos, nós em órbita), 3 ascendido (figura de luz com o orbe no peito), 4 presença total (halo, asas, raios) |
| Ascender sozinho | Forma | sobe um nível ao pensar, executar ou dar erro; desligado por padrão |
| Transição | Forma | instantânea (dia a dia) ou cinematográfica (núcleo acende, anéis abrem, figura sobe de baixo para cima; volta ao contrário) |
| Canto do cartão | Tela | canto do monitor onde fica o cartão do modo foco |
| Qualidade | Desempenho | Foco (baixa), Equilibrada (média) e Cinematográfica (alta) |
| Reduzir se o FPS cair | Desempenho | abaixo de 75% do FPS pedido por duas janelas de 2 s, corta partículas pela metade e o bloom; até dois passos. Ligado por padrão |

Bloqueado, o avatar sempre volta ao orbe compacto e apagado. Na prévia do Studio e na
janela do avatar, arrastar gira o orbe, a roda do mouse aproxima e o duplo clique volta ao
normal. O Studio mostra o FPS medido embaixo da prévia.

Presets prontos da forma ascendida: Minerva Ascended, Ultron Deity, Samantha Light, Circuit
Godform, Membrane Spirit, Shards Seraph e Minimal Halo.

Por voz:

| Frase | Faz |
|---|---|
| "ascende", "forma divina", "modo ascensão" | forma 3 |
| "ascensão completa", "forma completa" | forma 4 |
| "volta pro orbe", "forma compacta" | forma 1 |
| "forma automática" | devolve a forma ao preset |

A forma pedida por voz vale até outra frase dessas ou até trocar de preset. Ela vai na
mensagem do WebSocket como `form_level` (0 = o preset decide).

## App de desktop

O `Minerva.cmd` (dentro de `jarvis-agent`) abre a Minerva como app, sem janela de console:

- um ícone na bandeja, perto do relógio. Enquanto ele estiver lá, a Minerva está ouvindo;
- o avatar numa janela própria, sem abas (modo app do Edge ou do Chrome).

No ícone da bandeja: clique duplo ou **Abrir Minerva** reabre a janela do avatar, e
**Sair** desliga a Minerva. Fechar só a janela não desliga, ele continua ouvindo.

Antes da primeira vez, o `.env` precisa da parte de voz (`WHISPER_MODEL_DIRECTORY` e
`VOICE_MICROPHONES` ou `VOICE_PHONE_TOKEN`; veja o `.env.example`). Se faltar algo, aparece
uma caixa de erro dizendo o quê. O log fica em `LOG_DIRECTORY\minerva-desktop.log`.

O ícone da bandeja é `avatar/icon.png`; para trocar, substitua o arquivo.

O modelo vem do app de desktop do Open Ultron (ícone na bandeja + janela no modo app do
navegador, Apache-2.0). Nenhum arquivo dele foi copiado.

## Seguimento de projetos por voz

Com `CODE_PROJECTS_ROOT=D:\projetos` no `.env`, cada pasta lá dentro vira um projeto que o
Minerva conhece (pastas com `.` ou `_` no começo e as de `PROJECTS_EXCLUDE` ficam de fora).

- **Pedir uma tarefa:** "Minerva, abre meus projetos, vê em que etapa tá a minerva alexa e
  roda os testes". A frase precisa falar "projeto(s)" e o nome da pasta (ou uma palavra que
  só ela tem, como "capivara"). A Minerva chama o Claude Code (`claude -p`) dentro da pasta,
  em segundo plano, e avisa pela bandeja quando termina. Uma tarefa por vez; o tempo máximo
  é `PROJECT_TASK_TIMEOUT_MIN` (30). As permissões seguem `PROJECT_PERMISSION_MODE`
  (`acceptEdits`) e as regras `.claude` do próprio projeto; `bypassPermissions` é recusado.
- **Perguntar:** "Minerva, em que etapa está o projeto video ia?" ou "quais projetos estão
  parados?". Quem responde é só o modelo local, a partir do arquivo de status e do README
  de cada projeto (busca por palavras, sem chamar o Claude).
- **Arquivo de status `.minerva-status.md`:** fica na raiz de cada projeto, só no PC. O
  Minerva põe ele no `.gitignore` do projeto antes da primeira tarefa. O Claude Code lê o
  arquivo antes de começar e o reescreve no fim (até 20 linhas: onde parou e o próximo
  passo). O README do projeto guarda só o resumo dos tópicos principais.
- **Projeto terminado:** quando o Claude Code marca `STATUS: CONCLUÍDO`, a Minerva pergunta
  numa caixa Sim/Não se pode apagar o arquivo de status. Só apaga com "Sim".

Pastas novas em `D:\projetos` entram quando a Minerva é reiniciado.
## Modo piloto: a Minerva mexe no mouse

Diga **"Minerva, piloto, <pedido>"**, por exemplo "Minerva, piloto, pesquisa previsão do
tempo no Chrome". A Minerva lê os botões e campos da janela que está na frente (pela
acessibilidade do Windows), pergunta à IA o próximo passo, clica e digita, uma tela por
vez, até terminar ou chegar a 8 telas.

**Para parar na hora:** aperte **Esc** ou mexa o mouse. Ele para antes do próximo passo.

**Ele pergunta antes** (caixa Sim/Não, com "Não" já selecionado) de:

- clicar em algo de pagamento (pagar, comprar, finalizar pedido, cartão, pix, boleto…);
- digitar em campo de senha, de cartão ou de código, ou digitar um número de cartão;
- clicar em algo que apaga (excluir, apagar, remover, lixeira, desinstalar, formatar…) ou
  apertar Delete;
- clicar num controle que não estava na tela.

Se você disser não, ele não faz nada e encerra o pedido.

Limites:

- só funciona no canal de voz (você está no PC para parar) e no Windows;
- enquanto pilota, a Minerva não escuta outros comandos;
- só enxerga o que tem nome na acessibilidade do Windows: em jogos e telas desenhadas
  (canvas), ele não vê os botões.

A ideia vem do Pilot do Open Ultron (Apache-2.0): ler a janela pela UI Automation e parar
com Esc ou com o mouse. O código e o prompt aqui são próprios; nenhum arquivo dele foi
copiado.

## Ideias futuras (para desenvolver mais pra frente)

Nada desta seção existe ainda; são ideias guardadas para depois.

- **Falar com a Minerva pela TV (Fire TV, que é Android), pela rede de casa:**
  - um app na TV que conversa com a Minerva pela rede local, como o celular já faz hoje com
    o microfone (sem passar pela internet);
  - ou usar o botão da Alexa do controle da TV como microfone para a Minerva.

## Rodando no Windows, passo a passo

### 1. Clonar no D:

```powershell
cd D:\dev
git clone https://github.com/MatheusPatricioo/jarvis-alexa.git
cd D:\dev\jarvis-alexa\jarvis-agent
```

### 2. Criar o ambiente virtual no D:

```powershell
py -m venv D:\dev\jarvis-alexa\.venv
D:\dev\jarvis-alexa\.venv\Scripts\Activate.ps1
```

### 3. Instalar as dependências sem cache no C:

```powershell
pip install --no-cache-dir -r requirements-dev.txt
```

### 4. Rodar os testes

```powershell
py -m pytest
```

### 5. Configurar os apps

```powershell
copy apps.example.json apps.json
```

Edite `apps.json` com o caminho real de cada `.exe`. Só os nomes que
estiverem nesse arquivo podem ser abertos.

Depois as rotinas, que são as frases fixas da Alexa:

```powershell
copy routines.example.json routines.json
```

Cada rotina é uma lista de passos, e cada passo é uma ação que já está na lista
permitida (`open_app`, `open_url`, `create_project`, `lock_computer`). Uma rotina
nunca chama outra rotina nem frase livre. Se um passo falhar, os outros continuam,
e o evento diz qual falhou.

| Rotina | Frase na Alexa | Exemplo de passos |
|---|---|---|
| `start_work_setup` | "modo trabalho" | VS Code, PhpStorm e Chrome |
| `start_game_mode` | "modo jogo" | Steam |
| `arrived_home` | "papai chegou" | Chrome e YouTube |

"Bloquear o PC" não é rotina: é a ação `lock_computer`, que trava o Windows
como o Win+L. Ela não fecha nada nem desliga o PC.

### 6. Configurar o broker

```powershell
copy .env.example .env
```

Preencha `MQTT_HOST`, `MQTT_USERNAME` e `MQTT_PASSWORD` com os dados do
usuário do PC no broker. O `.env` fica fora do Git.

### 7. Ligar o agente

```powershell
py -m minerva_agent.main
```

O log aparece no terminal e em `D:\dev\jarvis-alexa\jarvis-agent\logs\minerva-agent.log`.

### 8. Testar pelo MQTT Explorer

Publique em `jarvis/pc/commands`:

```json
{ "action": "open_app", "target": "vscode", "request_id": "test-1" }
```

O VS Code deve abrir, e em `jarvis/pc/events` chega:

```json
{ "request_id": "test-1", "action": "open_app", "status": "done", "detail": "opened 'vscode'" }
```

Teste também o caminho triste: `{"action": "run_shell"}` precisa voltar
`failed` com `action 'run_shell' is not allowed`, sem executar nada.
