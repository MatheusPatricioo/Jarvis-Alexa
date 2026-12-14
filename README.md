# Jarvis-Alexa

> "Alexa, pede pro Jarvis abrir o VS Code."

Falo com o Echo de casa e ele executa ações no meu PC: abrir programas e
sites, montar o setup de trabalho, bloquear a tela, iniciar um projeto.
Para frases livres, o Claude decide qual ação executar, sempre dentro de
uma lista fechada de ações permitidas. A resposta sai no próprio Echo,
com uma voz diferente da Alexa.

**Status: em planejamento.** O código ainda vai ser escrito. Este README
é o desenho do projeto, com as decisões e os limites já mapeados.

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
