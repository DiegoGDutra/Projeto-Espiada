# Design do Espiada

O que todo dev precisa saber para uma tela nova sair igual às outras.

**Fonte da verdade:** `app/static/design/`. Este arquivo explica *quando* usar cada coisa; o valor exato está nos tokens. Se os dois divergirem, vale o token — e corrija este texto.

| Arquivo em `app/static/design/` | O que tem |
|---|---|
| `styles.css` | entrada: toda página carrega só ele |
| `tokens/colors.css` | cores, risco, gráficos, tema claro e escuro |
| `tokens/typography.css`, `tokens/fonts.css` | Poppins, tamanhos e pesos |
| `tokens/spacing.css` | espaços, raios, sombras, movimento, camadas (z-index) |
| `components/espiada.css` | peças prontas `esp-*` |
| `clique.js` | anel ao clicar; toda página carrega e já vale para `esp-btn`, menu e abas. Parado, o botão não anima |
| `olho.js` | efeito de plasma no olho da marca |
| `tema.js` | aplica o tema escuro salvo antes de a página aparecer |

## As três regras

1. **Nada de valor solto no CSS.** Cor, raio, sombra e fonte sempre por variável.
2. **Use o que existe antes de criar.** Primeiro uma peça `esp-*`, depois uma classe da tela, só então uma nova.
3. **O nome é pelo papel, não pela cor.** `--text-muted`, não `--neutral-600`. É isso que faz o tema escuro funcionar.

```css
/* errado */
border-radius: 12px; color: #B42318;

/* certo */
border-radius: var(--radius-card); color: var(--risk-high-text);
```

Precisa de um valor que não existe? Combine com o grupo, crie o token em `tokens/` e registre aqui.

**Exceções aceitas:** larguras e alturas próprias de uma tela, tamanhos dentro de SVG e a janela de impressão dos relatórios (é uma página à parte, em preto e branco).

## Tipografia

Uma família só: **Poppins**, servida pelo próprio sistema.

| Uso | Tamanho | Peso | Token |
|---|---|---|---|
| Título da página (`h1`) | 22px | 500 | `--type-page-title` |
| Título de painel (`h3`) | 16px | 500 | `--type-panel-title` |
| Título de item de lista | 15px | 400 | `--type-item-title` |
| Texto | 14px | 400 | `--type-body` |
| Apoio, rótulo, filtro | 13px | 400 | — |
| Detalhe, cabeçalho de tabela, nota | 12px | 400 | `--text-sm` |
| Badge | 11px | 500 | `--type-micro` |
| Número de indicador | 24px | 500 | `--type-stat` |

- Peso 600 só no nome da marca. Não use 700.
- Números que se comparam: `font-variant-numeric: tabular-nums`.
- Nada menor que 11px. As exceções são o slogan do login, a barra inferior do celular e os rótulos dentro de SVG.
- No celular, campo de formulário tem 16px: abaixo disso, o iPhone dá zoom ao focar.

## Cores

| Papel | Token | Claro |
|---|---|---|
| Fundo da página | `--bg-canvas` | `#FCFCFC` |
| Painel | `--surface-panel` | `#F7F7F7` |
| Cartão, tabela, campo | `--surface-card` | `#FFFFFF` |
| Título e número | `--text-strong` | `#111111` |
| Texto | `--text-body` | `#333333` |
| Texto de apoio | `--text-muted` | `#62677E` |
| Ação principal | `--action-primary` + `--action-primary-text` | azul-marinho `#151A4D` + branco |
| Foco, curva ROC | `--action-accent` | `#1F8BFF` |
| Link | `--text-link` | `#2559B8` |

**Risco** — só para nível de risco e avisos, nunca como enfeite:

| Nível | Preenchimento (barra, rosca) | Fundo de badge | Texto |
|---|---|---|---|
| Alto | `--risk-high` | `--risk-high-soft` | `--risk-high-text` |
| Médio | `--risk-medium` | `--risk-medium-soft` | `--risk-medium-text` |
| Baixo | `--risk-low` | `--risk-low-soft` | `--risk-low-text` |

- **Texto usa sempre a versão `-text`.** A cor de preenchimento não tem contraste para letra pequena.
- **Cor nunca vem sozinha:** acompanhe com o nome do nível ou um número.
- **Nota e frequência em gráfico:** `--serie-1` e `--serie-2`. O par do tema claro passou no validador de daltonismo; o do escuro é a mesma combinação (azul e laranja) clareada e ainda não foi validado.
- Não ponha texto pequeno branco sobre `#1F8BFF` (contraste 3,4). Por isso o botão `esp-btn--accent` não é usado.

## Espaço, bordas, cantos e sombras

- **Espaço:** múltiplos de 4. Entre painéis, 16px; dentro do painel, 16px; margem da página, 24px (16px no celular).
- **Borda:** 1px. `--border-subtle` em cartão e tabela; `--border-default` em campo e botão secundário; `--border-strong` em eixo de gráfico.
- **Painel não tem borda:** ele se separa pelo tom cinza. **Cartão tem borda** e não tem sombra.
- **Sombra:** só no que flutua (`--shadow-lg` na gaveta). `--shadow-xs` no item ativo do menu.

| Peça | Raio |
|---|---|
| Campo, aviso | `--radius-control` (10) |
| Item do menu | `--radius-sm` (8) |
| Cartão, tabela | `--radius-card` (12) |
| Painel | `--radius-panel` (18) |
| Gaveta | `--radius-xl` (20) |
| Login e Sobre | `--radius-2xl` (28) |
| Botão, badge, busca | `--radius-pill` |

## Estados

| Estado | Como fica |
|---|---|
| Mouse em cima | muda o tom do fundo ou da borda |
| Clique | botão encolhe para `scale(.95)` e solta um anel (`clique.js`) |
| Foco | anel azul de 3px (`--shadow-focus`). **Nunca remova** |
| Desabilitado | `disabled` (45% de opacidade, já vem no `esp-btn`) |
| Selecionado | `aria-current="page"` no menu, `aria-selected` nas abas; o CSS lê o atributo |
| Carregando | texto "Carregando…" em `.vazio`; botão vira "Gerando…" e fica desabilitado. Espera longa sem andamento real (predição com a LLM): `barraPredicao()`, `esp-progress--ativo` com brilho correndo e a etapa escrita embaixo |
| Vazio | frase em `.vazio` dizendo o que falta ("Nenhuma turma encontrada.") |
| Erro | `.erro-msg` com a mensagem da API |
| Deu certo / falhou ao salvar | `.msg` com `role="status"`, logo abaixo do formulário |

Movimento é curto: 120ms (mouse), 200ms (troca de seção), 320ms (gaveta, sub-aba e painel novo esmaecem subindo 6px: `surgir`), 700ms (`--dur-grafico`: todo gráfico cresce do zero até o valor real; barras com `--i` entram uma após a outra, linhas se desenham com `pathLength="1"` + `.traco`, pontos com `.ponto`). Gráfico novo usa essas classes. Quem pede menos movimento no sistema operacional não vê animação; isso já está no CSS.

## Peças

| Preciso de | Uso |
|---|---|
| Ação principal (uma por painel) | `<button class="esp-btn esp-btn--primary">` |
| Outra ação, exportar CSV | `esp-btn esp-btn--secondary` (`esp-btn--sm` no cabeçalho do painel) |
| Botão só de ícone | `esp-iconbtn esp-iconbtn--ghost` + `aria-label` |
| Bloco da página | `<div class="panel"><h3>…</h3>…</div>` |
| Indicador | `<div class="stat-card"><div class="lbl">…</div><div class="num">…</div></div>` (`high`, `med`, `low` colorem) |
| Nível de risco | `<span class="badge alto">Alto — 42%</span>` (`alto`, `medio`, `baixo`, `neutro`) |
| Tabela | `<div class="table-wrap"><table>…` |
| Tabela que vira cartões no celular | `table-wrap em-cartoes` + `data-l="Rótulo"` em cada `<td>` menos o primeiro |
| Filtros | `<div class="filters">` com `select`/`input` e `aria-label` |
| Formulário | `<form class="panel"><div class="form-grid"><label>…` |
| Lista curta | `.mini-list` > `.mini-row` (`.who` e `.meta`) |
| Explicação de um número | `<p class="note">` no fim do painel |
| Atenção | `<p class="aviso">` |
| Detalhe de um aluno | a gaveta: `openModal(aluno)` |
| Lista em páginas | `paginar(chave, lista, idPager, redesenhar)` + `<div class="pager" id="…">` |
| Escolher um aluno | busca com sugestões (`.sugestoes` e `.esp-listcard`), como em Predições |

As classes `panel`, `stat-card`, `badge` etc. ficam no `<style>` da `interface.html`; as `esp-*`, em `components/espiada.css`.

**Ícones:** [Lucide](https://lucide.dev) 0.460, em SVG com `class="ic"` (18px, traço 1,5). Os das áreas e sub-abas são `<symbol id="i-nome">` no começo da `interface.html`; para um novo, baixe do site do Lucide e copie só as formas (`path`, `circle`...). Sem emoji e sem ícone preenchido.

**Marca:** o olho é o SVG animado das páginas. Existe **um só** na `interface.html`, porque os gradientes têm `id`; o JavaScript o muda de lugar conforme a largura. Para documentos, use os PNGs de `docs/marca/`. O efeito de plasma é o `olho.js` (`efeitoOlho(svg)`), com as cores lidas do próprio SVG (azuis da íris e vermelho dos vasos). Ele e o clique dos botões são as únicas animações que ignoram "reduzir movimento".

## Estrutura e larguras

| Largura | Menu | O que muda |
|---|---|---|
| 1024px ou mais | faixa com as áreas + menu com as sub-abas | layout completo |
| 768 a 1023 | gaveta pelo botão ☰ (todas as áreas) + sub-abas no topo da página | uma coluna, indicadores em 2 |
| menos de 768 | o mesmo + barra inferior com as áreas | alunos e turmas em cartões; ficha sobe de baixo |

- **Nada some no celular:** a gaveta lista todas as áreas e sub-abas.
- Alvo de toque de pelo menos 44px no celular.
- A página nunca rola de lado; quem rola é a `.table-wrap`.
- **Áreas e sub-abas** ficam na lista `AREAS` da `interface.html`: dela saem a faixa, o menu, a barra e o endereço (`#area/sub-aba`). Tela nova = uma linha ali + uma `<section id="sec-…">`.
- Áreas com várias sub-abas na mesma seção marcam cada bloco com `data-aba="resumo"` (aceita mais de um, separados por espaço). Quem redesenha esses blocos chama `aplicarAba()` no fim.
- **Até 2 assuntos por sub-aba**, juntos só se responderem à mesma pergunta.
- **Lista longa sai em páginas de 50** (`paginar()`); escolher um item entre muitos é busca, não `<select>`.

## Tema escuro

Ligado pelo botão no menu, guardado só no navegador (`localStorage`, chave `tema`). Se a página usa os tokens de papel, funciona sozinho. Cuidado com `#fff` fixo e com `--esp-*`/`--neutral-*` direto: eles não mudam com o tema.

## Acessibilidade

- Contraste de 4,5:1 em texto, nos dois temas.
- Tudo funciona pelo teclado: o que é clicável é `<button>` ou `<a>`.
- Campo sem rótulo visível leva `aria-label`; gráfico leva `role="img"` com o resumo no `aria-label`.
- Ao abrir gaveta ou menu: o foco entra, o resto fica `inert`, Esc fecha e o foco volta para onde estava.

## Textos

- Português do Brasil, "você", frases curtas. Só a primeira letra maiúscula: "Gerar predição".
- Botão: verbo + objeto ("Salvar pesos"). Reticências só em andamento ("Gerando…") e dica de campo.
- Risco é probabilidade, não sentença: "Risco alto", nunca "aluno problema". Sem emoji.
- Vírgula decimal (`num()` e `pct()`). **Pendente:** a tabela de monitoramento e a ficha ainda mostram ponto (92.8%).
- O aluno vê o nível, **nunca a porcentagem**. Isso é decidido na API; a tela só mostra o que chega.

## Pronto quer dizer

- [ ] Nenhuma cor ou raio solto no CSS
- [ ] Visto em 390, 820, 1100 e 1440px, sem rolagem lateral
- [ ] Visto no claro e no escuro
- [ ] Usado só com o teclado
- [ ] Testado nos três perfis
- [ ] `readme.md`, `roadmap.md` e `sobre.html` atualizados, se for o caso

## Pendências

- Números com ponto no Monitoramento e na ficha.
- Contraste ainda não medido de novo depois das sub-abas, nem no login e na Sobre.
- Telas não testadas em celular de verdade.

## Histórico

| Data | Mudança |
|---|---|
| 07/12/2026 | Login: etapa do código de verificação (MFA) com 6 casas animadas (`.slots`, no estilo do Code Slots do React Bits, em JS puro): dígito salta para a casa, casa cheia invertida, cursor piscando, tremida no erro |
| 07/12/2026 | Esmaecer em toda troca de tela, sub-aba e painel; animação de crescimento em todos os gráficos (barras, empilhadas, rosca, rede, histograma, boxplot, linhas, ROC e IC) |
| 07/12/2026 | Barra de progresso animada ao gerar predição (ficha e área Predições); cor própria da seleção de texto no tema escuro; página 404 (`views/404.html`) no cartão da tela de login, com o olho procurando |
| 04/12/2026 | Área Config.: lista de usuários com desativar/reativar na sub-aba Usuários e sub-aba nova Instituição (ícone `landmark`); a página Sobre lê os dados institucionais |
| 04/12/2026 | Sub-aba Turmas: o código da turma vira botão (`.abrir`) e abre um painel com os alunos e o risco, em cartões no celular |
| 03/12/2026 | Sub-aba Auditoria na área Config. (ícone `shield-check`): tabela em cartões no celular, com e-mail e JSON quebrando dentro da célula |
| 30/11/2026 | Áreas na faixa e sub-abas no menu, endereço por sub-aba, listas em páginas de 50, busca de aluno na predição, efeito no olho e animação no clique dos botões |
| 30/11/2026 | Design system aplicado às três telas (Poppins, menu novo, gaveta, barra inferior, tema escuro). Em relação ao original do Claude Design: contraste corrigido em seis cores, links do tema escuro, séries de gráfico e regra de movimento reduzido |

O material de origem (protótipo e guia do Claude Design) não faz parte do repositório.
