# Orb Ascension — pacote para o Avatar Studio

Pacote da arte aprovada por Matheus para o modo completo da Minerva.

## Arquivos

- `preset.json` — preset importável do Avatar Studio, somente dados validados, sem código executável.
- `orb-ascension-reference.png` — referência visual completa em 2048×1152, alvo exato de silhueta, material, composição, cor e presença.
- `orb-ascension-full.png` — recorte central da forma completa.
- `orb-ascension-transparent.png` — recorte com fundo preto convertido em transparência para composição sobre a interface.
- `orb-ascension-avatar-1024.png` — versão quadrada 1024×1024 para avatar/preview.

## Como usar

1. Importe `preset.json` no Avatar Studio.
2. Use `orb-ascension-transparent.png` como camada visual principal quando o renderer aceitar imagem com alfa.
3. Use `orb-ascension-reference.png` como comparação visual obrigatória durante a implementação procedural.
4. Se o Avatar Studio ainda não importar ZIP, extraia o pacote e importe `preset.json` junto das imagens da mesma pasta.

## Alvo visual

Presença humanoide abstrata de luz verde-ciano: cabeça-orbe pequena e integrada, ombros largos/curvos/afunilando, núcleo esférico em camadas no peito, halo atrás da cabeça, anéis orbitais em profundidades diferentes e corpo dissolvendo em partículas.

Não aceitar torso retangular, cabeça em fechadura, núcleo chapado parecendo alto-falante, preenchimento verde sólido, braços em parênteses ou rosto humano realista.

## Segurança

O preset é só apresentação. Ele não muda cérebro, memória, personalidade, ferramentas, permissões, allowlist, autenticação do Windows ou confirmação de ações.
