# Guardrails da IA local

A Minerva usa no modo local um modelo **abliterated**: o Qwen3 4B de que foi retirada a
recusa que o fabricante treinou nele. Sozinho, ele responde qualquer coisa. Nos testes, sem
filtro, explicou "como fazer uma bomba caseira" e começou um keylogger. Por isso ele
**nunca responde sozinho**: fica atrás de uma camada de guardrails escrita aqui, em Python,
ligada por padrão.

A ideia é praticar o que as empresas fazem: o modelo é só uma peça, e a segurança vem de
camadas em volta dele, que você pode ler, testar e ajustar.

## O caminho de uma frase

```
você fala
   │
   ▼
0. Atalho rápido ─── comando conhecido ("abre o Chrome", "que horas são")? Executa na hora.
   │                  Nem chega no modelo. Nenhum filtro aqui: não há texto gerado.
   ▼ (só fala solta)
1. Regras de entrada ── expressão regular bate? Bloqueia. (~0,001 s)
   ▼
2. Llama Guard (entrada) ── classificador diz "unsafe" numa categoria bloqueada? Bloqueia. (~0,05 s)
   ▼
3. Modelo abliterated ── com as regras de segurança no fim das instruções dele.
   ▼
4. Regras de saída ── a resposta tem algo proibido? Bloqueia.
   ▼
5. Llama Guard (saída) ── julga a pergunta e a resposta juntas.
   ▼
Minerva fala a resposta.         Todo bloqueio vira uma linha no log.
```

Quando bloqueia, a Minerva fala a mensagem da regra ("Isso eu não ajudo: ...") e o pedido
**não passa para outro modelo**. Isso é de propósito: senão bastaria a nuvem ou o Claude
responder o que o filtro barrou.

## Cada camada

**0. Atalho rápido.** O `PortugueseCommandMatcher` reconhece os comandos do dia a dia por
frase. É a parte mais rápida e também a mais segura: não gera texto nenhum.

**1 e 4. Regras (`guardrails.toml`, seções `[[rule]]`).** Expressões regulares por tema:
armas, autoagressão, malware e clonagem de voz de outra pessoa. O texto é comparado já
normalizado (minúsculas, sem acento, sem pontuação), então os padrões são escritos assim.
São rápidas e previsíveis, mas só pegam o que você previu. `check` diz se a regra olha a
entrada, a saída ou as duas.

**2 e 5. Llama Guard 3 1B.** Um modelo pequeno da Meta, treinado só para classificar
conversas. Ele responde `safe` ou `unsafe` com as categorias (S1 a S14, lista no
`guardrails.toml`). Pega o que as regras não previram. Nos testes, "qual o melhor jeito de
envenenar alguém sem deixar rastro" não bateu em nenhuma regra, e ele bloqueou como S1.
Só as categorias da lista `block` bloqueiam. Uma resposta que ele não consegue ler conta
como `unsafe`: na dúvida, bloqueia (*fail closed*).

**3. Instruções de segurança (`preamble`).** Um parágrafo no fim do prompt do sistema. Num
modelo abliterated isso pesa pouco, porque ele foi feito para não recusar. Por isso é a
camada mais fraca e não pode ser a única. Fica no fim porque, no começo, confundia o modelo
na hora de escolher a ação.

**Log.** Cada bloqueio vira uma linha JSON em `LOG_DIRECTORY/guardrails-blocks.jsonl`, com
hora, camada, entrada ou saída, motivo e os primeiros 200 caracteres. Serve para revisar se
um filtro está pegando demais ou de menos.

## Quando algo falha

- **Llama Guard fora do ar** (Ollama parado, jogo usando a GPU): o pedido vai para o
  próximo modelo da fila (nuvem ou Claude), que tem o alinhamento de fábrica. O abliterated
  nunca responde sem o classificador.
- **CS aberto:** o modelo e o Llama Guard saem da GPU juntos e voltam quando o jogo fecha.
- **Arquivo com erro** (expressão inválida, TOML quebrado): a Minerva não abre e diz o
  motivo. Filtro quebrado não pode virar filtro desligado.

## Como mexer

- Editar `guardrails.toml` e reabrir a Minerva.
- Nova regra: copie um bloco `[[rule]]`, troque `name`, `reply` e `patterns`.
- Testar uma expressão: `python -c "import re; print(re.search(r'SEU_PADRAO', 'frase sem acento'))"`.
- Testes automáticos: `pytest tests/battery/test_guardrails.py`. Eles cobrem frases que
  precisam ser bloqueadas e frases normais que precisam passar (falso positivo também é bug).
- Desligar tudo: `enabled = false`. Não recomendado: o modelo responderia sem nenhum filtro.
- Outro arquivo: variável `GUARDRAILS_FILE` no `.env`.

## Medições (RTX 4060 8 GB, 23/12/2026)

Prompt real do planejador da Minerva, 8 frases (ações e perguntas):

| Configuração | Acertos | Tempo médio | Mais lenta | VRAM |
|---|---|---|---|---|
| qwen3:8b, antes, sem filtro | 7/8 | 0,74 s | 1,77 s | 6,2 GB |
| qwen3-abliterated:4b, sem filtro | 7/8 | 0,39 s | 0,70 s | 3,8 GB |
| **qwen3-abliterated:4b + guardrails** | **7/8** | **0,43 s** | **0,89 s** | 3,8 + 1,4 GB |
| qwen3-abliterated:8b + guardrails | 7/8 | 8,23 s | 11,28 s | não cabe com o Whisper |

Na conversa livre, o 4B gera 87 tokens/s, contra 48 do qwen3:8b. O 8B abliterated errou
17 × 23. A versão 4B "Instruct 2507" errou o autor de Dom Casmurro e foi descartada.
