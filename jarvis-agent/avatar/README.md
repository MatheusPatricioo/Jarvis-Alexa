# Avatar da Minerva

Esta pasta é o visual do avatar. Para trocar o desenho, substitua os arquivos. Não precisa mexer em código.

Um arquivo por estado, com o nome do estado:

| Arquivo | Quando aparece |
|---|---|
| `idle.*` | parado, esperando |
| `listening.*` | alguém começou a falar |
| `thinking.*` | ouviu "Minerva" e está decidindo |
| `speaking.*` | respondendo |

Formatos aceitos: `.svg`, `.png`, `.apng`, `.gif`, `.webp`, `.jpg`, `.jpeg` (imagem) e `.webm`, `.mp4` (vídeo, toca em loop e sem som).
Use quadrado com fundo transparente ou escuro. O nome tem que ser exatamente o do estado, por exemplo `idle.png` ou `speaking.webm`.
Se houver dois arquivos para o mesmo estado, vale o primeiro em ordem alfabética. Se faltar um, a tela mostra o nome do estado.

O ícone da bandeja do app de desktop é o `icon.png`, quadrado e com fundo transparente.

Depois de trocar, aperte F5 na janela do avatar.

Para ver os quatro estados sem microfone, rode o modo de prévia (veja o README do jarvis-agent).

Os SVGs que estão aqui agora são provisórios.
