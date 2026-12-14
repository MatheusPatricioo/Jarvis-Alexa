# jarvis-agent

O agente que roda no PC. Ele conecta no broker MQTT (só conexão de saída),
escuta `jarvis/pc/commands`, executa apenas ações da allowlist e publica o
resultado em `jarvis/pc/events`.

Cobre as **Etapas 1 e 2** do roadmap: o PC obedece a uma mensagem e a
primeira ação de verdade, `open_app`.

> Tudo fica no disco **D:**, porque o C: não tem espaço.

## Como o código está dividido

| Arquivo | Responsabilidade |
|---|---|
| `jarvis_agent/command.py` | Lê o JSON que chega e vira um `Command` |
| `jarvis_agent/action_registry.py` | A allowlist: só roda ação registrada |
| `jarvis_agent/actions/open_app.py` | Abre um app do `apps.json` |
| `jarvis_agent/command_handler.py` | Junta tudo e monta o evento de resposta |
| `jarvis_agent/config.py` | Lê o `.env` e o `apps.json` |
| `jarvis_agent/mqtt_listener.py` | Conexão com o broker, recebe e publica |
| `jarvis_agent/main.py` | Ponto de entrada |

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

### 6. Configurar o broker

```powershell
copy .env.example .env
```

Preencha `MQTT_HOST`, `MQTT_USERNAME` e `MQTT_PASSWORD` com os dados do
usuário do PC no broker. O `.env` fica fora do Git.

### 7. Ligar o agente

```powershell
py -m jarvis_agent.main
```

O log aparece no terminal e em `D:\dev\jarvis-alexa\jarvis-agent\logs\jarvis-agent.log`.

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
