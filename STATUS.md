# Status do projeto

Atualizado em 14/12/2026. Não coloque senhas nem chaves neste arquivo: o repositório vai
para o GitHub.

## Resumo

O PC já obedece a comandos enviados pela internet. Falta ligar a Alexa a ele. O
impedimento é onde hospedar a skill: a Amazon encerrou a opção gratuita que o projeto
usaria.

## O que já funciona

- **Agente no PC:** conecta ao broker com TLS e executa comandos. Testado de verdade em
  14/12: abriu o Chrome e recusou `run_shell`, que está fora da allowlist.
- **Broker:** EMQX Cloud Serverless, na América do Norte, com limite de gasto em US$ 0. O
  endereço está em `jarvis-agent/.env`.
- **Usuários e permissões do broker:** `jarvis-pc` só lê `jarvis/pc/commands` e só publica
  em `jarvis/pc/events` (testado). `jarvis-skill` só pode publicar em `jarvis/pc/commands`
  (regra criada, ainda não testada). O resto é bloqueado.
- **Configuração local:** `.env`, `apps.json` e `routines.json` criados, fora do Git.
- **Testes unitários:** 83 no agente e 36 na skill, todos passando.

## Impedimento

**A skill não tem onde rodar.** Desde 8/12/2026 a Amazon não deixa criar skills novas
hospedadas por ela (Alexa-hosted). No console só resta **Provision your own**, ou seja,
hospedagem própria.

| Opção | Situação |
|---|---|
| **PC como servidor + Tailscale Funnel** | Recomendada. Endereço HTTPS sem abrir porta no roteador |
| Vercel (plano Hobby) | Plano B. O primeiro pedido pode demorar, e a Alexa espera uns 8 segundos |
| AWS Lambda | Descartada: deve pedir cartão, e a conta grátis fecha em 6 meses |
| Celular Android antigo | Adiada: o Android encerra programas em segundo plano. Pode servir para ligar o PC por voz |

Requisito: não cadastrar cartão. Falta confirmar no site oficial do Tailscale que o plano
gratuito não pede.

## O que falta

### Para falar com a Alexa

1. [ ] Criar a skill no console da Alexa: **Custom**, **Provision your own**, **Start from
       Scratch**, Portuguese (BR), com a mesma conta Amazon do Echo.
2. [ ] Colar `jarvis-skill/skill-package/interactionModels/custom/pt-BR.json` no **JSON
       Editor** e fazer o build.
3. [ ] Copiar o **Skill ID** (`amzn1.ask.skill...`).
4. [ ] Criar o servidor HTTPS da skill. Ele precisa recusar todo pedido sem a assinatura da
       Amazon ou de outro Skill ID. O pacote `ask-sdk-webservice-support` ajuda nisso.
5. [ ] Testar o servidor só localmente.
6. [ ] Instalar o Tailscale, ligar o Funnel e colocar o endereço em **Endpoint** na skill.
7. [ ] Testar na aba **Test** do console e depois no Echo.

### Pendências de segurança

- [ ] Trocar a senha do `jarvis-pc` no EMQX e no `.env`, porque ela passou pelo chat.
      Depois, reiniciar o agente.

### Código do roadmap

- [ ] Agente, e servidor da skill, iniciando com o Windows.
- [ ] Modo jogo fechando os apps de trabalho.
- [ ] Alexa avisando quando a ação terminou.

### Ainda não testado de verdade

- Rotinas, bloqueio de tela e criação de projeto.
- Frases livres com o Claude: `ANTHROPIC_API_KEY` está vazia.

### Documentação e Git

- [ ] Commitar o `README.md` novo e este arquivo. Colocar `.idea/` no `.gitignore`.
- [ ] Trocar as menções a Alexa-hosted e HiveMQ Cloud nos READMEs, no `.env.example` da
      skill e em `lambda_function.py`. O HiveMQ Cloud Serverless gratuito também acabou.
- [ ] Gravar o vídeo curto para o portfólio.

O VS Code não foi encontrado neste PC, então saiu do `routines.json`. Os exemplos dos
READMEs ainda o citam.

## Como ligar o agente

```powershell
cd D:\projetos\jarvis-alexa\jarvis-agent
..\.venv\Scripts\python.exe -m minerva_agent.main
```

Use só uma instância por vez: duas usam o mesmo ID no broker e uma derruba a outra. O log
fica em `jarvis-agent\logs\minerva-agent.log`.

## Por onde retomar

Pelos itens 1 a 3 de "Para falar com a Alexa", no navegador. O servidor da skill (item 4)
pode ser escrito em paralelo.
