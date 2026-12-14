# Jarvis-Alexa

> "Alexa, pede pro Jarvis abrir o VS Code."

Falo com o Echo de casa e ele executa ações no meu PC: abrir programas e
sites, montar o setup de trabalho, bloquear a tela, iniciar um projeto.
Para frases livres, o Claude decide qual ação executar, sempre dentro de
uma lista fechada de ações permitidas. A resposta sai no próprio Echo,
com uma voz diferente da Alexa.

**Objetivo:** controlar o computador por voz. A Alexa é só ouvido e
boca. Quem pensa é o Claude, rodando com acesso às ferramentas do meu
PC, e quem executa é um agente meu, dentro de uma allowlist. Assim a
resposta é mais assertiva que a da Alexa sozinha, porque vem de um
modelo forte que enxerga o contexto do PC, e a ação acontece de
verdade na máquina, não fica só na conversa.

**Status: começando o projeto.** Este README é o desenho, com as
decisões, as features e os limites já mapeados. A implementação segue
o roadmap no fim do documento, uma etapa por vez.

## O problema

O PC é desktop, sem Bluetooth e sem caixa de som. A Alexa não enxerga
ele. Para começar o dia ou trocar de contexto, trabalho, estudo, jogo,
eu abro tudo na mão. Quero dizer uma frase e o PC se arrumar sozinho.

## Como funciona

```mermaid
flowchart LR
    EU([Eu]) -- voz --> ECHO[Echo / Alexa]
    ECHO -- intent --> SKILL[Skill própria na nuvem]
    SKILL -- publica comando JSON --> BROKER[Broker MQTT na nuvem]
    BROKER -- conexão de saída, sem abrir porta --> AGENTE[Agente Python no PC]
    AGENTE --> ALLOW[Allowlist de ações]
    AGENTE -. frase livre .-> CLAUDE[Claude escolhe a ação]
    CLAUDE -. ferramenta validada .-> ALLOW
```

1. **Skill própria** (Alexa Skills Kit, Python, hospedada pela Amazon):
   entende a frase, publica um comando curto no broker e responde na
   hora, sem esperar o PC.
2. **Broker MQTT na nuvem**: ponto de encontro entre a skill e o PC. O
   PC só faz conexão de saída, então nenhuma porta abre no roteador.
3. **Agente no PC** (`jarvis-agent`, Python): recebe o comando e executa
   só ações de uma lista fechada, a allowlist.
4. **Claude** (`jarvis-brain`, dentro do agente): só entra nas frases
   livres. Recebe o texto e escolhe qual ferramenta da allowlist chamar,
   com quais parâmetros. Ele não roda comando livre no terminal.
5. **Voz**: resposta em SSML com voz neural pt-BR diferente da Alexa.
   Depois, MP3 pré-gerado com voz própria para frases fixas.

## Features

Separadas por camada, na ordem em que entram no roadmap. Cada feature
só entra com teste e com a trava de segurança dela.

### Controle do PC por voz

- [ ] Dois canais de entrada, mesmo cérebro: Echo/Alexa em qualquer
      cômodo e microfone do PC quando estiver na frente dele. O comando
      entra pelo mesmo agente e passa pela mesma allowlist
- [ ] `open_app`: abrir programa da allowlist, VS Code, PhpStorm, Chrome
- [ ] `open_url`: abrir site, só `https://`
- [ ] `start_work_setup`: modo trabalho, IDE, Docker e Chrome prontos
- [ ] `start_game_mode`: modo jogo, fecha trabalho e abre a Steam
- [ ] `lock_computer`: bloquear a tela do Windows
- [ ] `arrived_home`: rotina de chegada, setup e boas-vindas
- [ ] `create_project`: criar pasta de projeto numa pasta fixa

### Claude como cérebro

- [ ] Roteamento de modelo: comando conhecido executa direto, sem IA
      e sem custo. Frase livre comum vai pro modelo rápido e barato.
      Só escala pro modelo pesado quando a frase é complexa, ambígua
      ou o barato não tem confiança na escolha
- [ ] Frase livre vira escolha de ferramenta, via tool use
- [ ] Parâmetros validados pelo meu código antes de executar
- [ ] Ação destrutiva ou irreversível pede confirmação falada antes
- [ ] Frase sem ação correspondente: responde que não sabe, não executa
- [ ] Frase perigosa: recusada e registrada no log
- [ ] Conversa com contexto do PC, resposta mais assertiva que a Alexa
- [ ] Log de qual camada decidiu cada comando, pra medir custo e acerto

### Voz e presença

- [ ] Resposta em SSML com voz neural pt-BR diferente da Alexa
- [ ] MP3 pré-gerado com voz própria para frases fixas
- [ ] Confirmação falada quando a ação termina no PC

### Infra e confiabilidade

- [ ] Skill própria pt-BR publicando comando JSON no broker MQTT
- [ ] Agente Python no PC, conexão só de saída, sem porta aberta
- [ ] Usuários separados no broker, skill publica, PC lê e responde
- [ ] Agente iniciando com o Windows e reconectando sozinho
- [ ] Log de toda decisão e execução
- [ ] Segredos em `.env`, fora do Git

### Depois, se fizer sentido

- [ ] Wake-on-LAN: ligar o PC por voz
- [ ] Echo avisando evento do PC, build terminou, impressão acabou
- [ ] Visão de tela com modelo local, print nunca sai da máquina
- [ ] Home Assistant como ponte para a casa
- [ ] Windows-MCP com ferramentas limitadas, fase avançada

## Comandos planejados

| Frase | Ação | O que faz |
|---|---|---|
| "abre o VS Code" | `open_app` | Abre o VS Code |
| "modo trabalho" | `start_work_setup` | PhpStorm, Docker Desktop e Chrome com e-mail e GitHub |
| "modo jogo" | `start_game_mode` | Fecha apps de trabalho e abre a Steam |
| "bloqueia o PC" | `lock_computer` | Bloqueia a tela do Windows |
| "papai chegou" | `arrived_home` | Setup de trabalho e "bem-vindo de volta" |
| "abre o YouTube" (frase livre) | `free_text` → Claude → `open_url` | Abre o YouTube no Chrome |

Exemplo do comando que viaja pelo broker:

```json
{ "action": "open_app", "target": "vscode", "request_id": "a1b2c3" }
```

## Por que esse caminho

| Caminho | Esforço | Controle | Problema |
|---|---|---|---|
| TRIGGERcmd (agente pronto + skill deles) | Baixo, funciona em 30 min | Baixo | Frase fixa, plano grátis com 1 PC e 1 comando por minuto |
| Home Assistant + HASS.Agent | Médio | Médio | Sem Nabu Casa, exige HTTPS público na 443 + Lambda. Muita infra só para isso |
| **Skill própria + MQTT + Claude** | Alto | **Alto** | Eu escrevo tudo, mas controlo frases, voz e ações. E vira portfólio |

## Segurança, a parte que importa

Um assistente de voz que mexe no PC é uma superfície de ataque. As
regras do desenho:

- O agente só executa ações da **allowlist**. Texto de voz nunca vira
  comando de terminal.
- O Claude **escolhe** a ferramenta, quem executa é meu código, depois
  de validar ferramenta e parâmetros.
- Nenhuma ferramenta apaga, move ou sobrescreve arquivo.
- `open_url` só aceita `https://`. `create_project` só cria dentro de
  uma pasta fixa e falha se o nome já existir.
- Usuários separados no broker: a skill só publica em `commands`, o PC
  só lê `commands` e escreve em `events`.
- Senhas e chave de API em `.env`, fora do Git. Nenhuma porta aberta no
  roteador.
- Frase sem ação correspondente: "não sei fazer isso ainda", e nada é
  executado. Toda decisão vai para o log.

## Limites da plataforma que moldam o desenho

- **~8 segundos** é o tempo que a skill tem para responder. Por isso ela
  publica o comando e responde na hora, sem esperar PC nem Claude.
- **Palavra de ativação** é só as opções da Amazon: Alexa, Echo, Amazon,
  Computer. Não dá para trocar por "Jarvis". A frase vira "Alexa, pede
  pro Jarvis...".
- **Skill em desenvolvimento** fica disponível só nos Echos da minha
  conta. Não precisa publicar na loja.
- **Sem caixa de som no PC**: o retorno falado vem sempre do Echo.
- Áudio personalizado curto, em MP3 hospedado em HTTPS, no formato do
  SSML.

## Roadmap, passos de formiga

- [ ] **Etapa 0, opcional**: sentir a ideia em 30 min com TRIGGERcmd.
- [ ] **Etapa 1**: o PC obedece a uma mensagem, sem Alexa. Broker,
      agente imprimindo o que chega, teste pelo MQTT Explorer.
- [ ] **Etapa 2**: primeira ação de verdade, `open_app` com allowlist e
      resultado publicado em `events`.
- [ ] **Etapa 3**: a Alexa entra. Skill Custom pt-BR, `OpenAppIntent`,
      teste no simulador e no Echo.
- [ ] **Etapa 4**: mais ações fixas, modo trabalho, modo jogo, bloquear.
      Um teste unitário por ação, caminho feliz e triste.
- [ ] **Etapa 5**: voz própria em SSML e a rotina "papai chegou".
- [ ] **Etapa 6**: o Claude entra nas frases livres, uma ferramenta por
      vez, com testes de frase certa, frase sem ação e frase perigosa.
- [ ] **Etapa 7**: agente iniciando com o Windows, reconexão automática,
      confirmação de execução e vídeo curto para o portfólio.

## Stack

| Peça | Tecnologia |
|---|---|
| Agente no PC | Python, paho-mqtt, subprocess, SDK do Claude |
| Skill | Alexa-hosted, Python, ASK SDK, pt-BR |
| Broker | MQTT gerenciado com TLS, ex. HiveMQ Cloud |
| Cérebro | Claude com tool use, uma ferramenta por ação da allowlist |
| Voz | SSML com voz neural pt-BR, depois MP3 pré-gerado |
| Fase avançada, opcional | Windows-MCP + Claude Code com ferramentas limitadas |

## Projetos de referência

Nenhum entrega o pacote inteiro, Alexa + PC + Claude. O caminho é
escrever skill e agente aproveitando peças prontas onde faz sentido:

- [CursorTouch/Windows-MCP](https://github.com/CursorTouch/Windows-MCP):
  servidor MCP que deixa o Claude mexer no Windows. Base da fase
  avançada, sempre com ferramentas limitadas, porque o acesso é total.
- [awilhelmer/alexa-mqtt-skill](https://github.com/awilhelmer/alexa-mqtt-skill):
  mesma ideia de skill publicando em MQTT. Antigo, serve de referência
  de desenho, não de base.
- [hass-agent/HASS.Agent](https://github.com/hass-agent/HASS.Agent):
  agente Windows com comandos e sensores via MQTT. Plano B pelo Home
  Assistant e inspiração de comandos.
- [AlbertMN/AssistantComputerControl](https://github.com/AlbertMN/AssistantComputerControl):
  lista pronta de ações de PC para copiar ideias. A ligação usa IFTTT,
  não serve como base.
- [majorminorlabs/hermes-voice](https://github.com/majorminorlabs/hermes-voice):
  troca a Alexa de dentro do Echo por um agente próprio, Whisper,
  Piper e Home Assistant. Só 8 modelos servem e gravar o software pode
  inutilizar o aparelho. Referência da alternativa radical. Aqui a
  escolha é a rota segura: skill própria, sem mexer no firmware.
- [codeWithNitish01/OpenUltron](https://github.com/codeWithNitish01/OpenUltron):
  assistente de voz no microfone do PC, em cima do OpenJarvis de
  Stanford, modelo grátis na nuvem com reserva local offline. Projeto
  novo, um mantenedor só, não serve de base. Ideias aproveitadas com
  crédito: caminho instantâneo local sem chamar modelo, confirmação
  antes de ação destrutiva e visão de tela local. A diferença daqui:
  escuta pelo Echo em qualquer cômodo, não só na frente do PC, e o
  cérebro é o Claude dentro de uma allowlist.

## Ideias para depois

- "Alexa, pede pro Jarvis ligar o PC": Wake-on-LAN.
- A Alexa falar quando algo acontecer no PC: build terminou, impressão
  3D acabou.
- Resposta falada depois de tarefa longa do Claude, via notificação.

## Referências

- [Resposta progressiva e o limite de ~8 s](https://developer.amazon.com/en-US/docs/alexa/custom-skills/send-the-user-a-progressive-response.html)
- [Como invocar skills](https://developer.amazon.com/pt-BR/docs/alexa/custom-skills/understanding-how-users-invoke-custom-skills.html)
- [Home Assistant + Alexa Smart Home](https://www.home-assistant.io/integrations/alexa.smart_home/)
- [Planos do TRIGGERcmd](https://triggercmd.com/en/pricing.html)

---

Projeto pessoal de [Matheus Patricio](https://github.com/MatheusPatricioo),
backend PHP/Laravel, Python e IA aplicada. Irmão da
[capivara-ia](https://github.com/MatheusPatricioo/capivara-ia), o agente
autônomo que vive num mundinho 3D.
