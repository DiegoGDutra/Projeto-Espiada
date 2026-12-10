# Design do Espiada

O que todo dev precisa saber para uma tela nova sair igual às outras.

**Fonte da verdade:** `app/static/design/`. Este arquivo explica *quando* usar cada coisa. O valor exato está nos tokens. Se os dois divergirem, vale o token, e corrija este texto.

| Arquivo em `app/static/design/` | O que tem |
|---|---|
| `styles.css` | entrada: toda página carrega só ele |
| `tokens/colors.css` | cores, risco, gráficos, tema claro e escuro |
| `tokens/typography.css`, `tokens/fonts.css` | Poppins, tamanhos e pesos |
| `tokens/spacing.css` | espaços, raios, sombras, movimento, camadas (z-index) |
| `components/espiada.css` | peças prontas `esp-*` |
| `clique.js` | anel ao clicar. Toda página carrega e já vale para `esp-btn`, menu e abas. Parado, o botão não anima |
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
| Apoio, rótulo, filtro | 13px | 400 | |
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
| Foco, diferença detectada (Grupos) | `--action-accent` | `#1F8BFF` |
| Link | `--text-link` | `#2559B8` |

**Risco**: só para nível de risco e avisos, nunca como enfeite:

| Nível | Preenchimento (barra, rosca) | Fundo de badge | Texto |
|---|---|---|---|
| Alto | `--risk-high` | `--risk-high-soft` | `--risk-high-text` |
| Médio | `--risk-medium` | `--risk-medium-soft` | `--risk-medium-text` |
| Baixo | `--risk-low` | `--risk-low-soft` | `--risk-low-text` |

- **Texto usa sempre a versão `-text`.** A cor de preenchimento não tem contraste para letra pequena.
- **Cor nunca vem sozinha:** acompanhe com o nome do nível ou um número.
- **Nota e frequência em gráfico:** `--serie-1` e `--serie-2`. O par do tema claro passou no validador de daltonismo. O do escuro é a mesma combinação (azul e laranja) clareada e ainda não foi validado.
- **Número dentro de um bloco colorido** (barra de 100% do Painel): `--chart-rotulo`, quase preto e igual nos dois temas, porque as cores de risco também não mudam. Se o número não couber no bloco, ele some e fica no balão.
- **Gráfico de risco:** grade de 1px contínua em `--border-subtle`, eixo em `--border-strong`, barra ou coluna de no máximo 24px com canto de 4px só na ponta, 2px de intervalo entre blocos e fatias, legenda sempre que houver mais de um nível e balão (`data-dica` dentro de `.est-grafico`) em toda marca. Vermelho, amarelo e verde se confundem para quem tem protanopia (amarelo e verde, principalmente), por isso o nível nunca depende só da cor: legenda na ordem alto, médio, baixo, número escrito e balão com o nome.
- Não ponha texto pequeno branco sobre `#1F8BFF` (contraste 3,4). Por isso o botão `esp-btn--accent` não é usado.

## Espaço, bordas, cantos e sombras

- **Espaço:** múltiplos de 4. Entre painéis, 16px. Dentro do painel, 16px. Margem da página, 24px (16px no celular).
- **Borda:** 1px. `--border-subtle` em cartão e tabela. `--border-default` em campo e botão secundário. `--border-strong` em eixo de gráfico.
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
| Selecionado | `aria-current="page"` no menu, `aria-selected` nas abas. O CSS lê o atributo |
| Carregando | texto "Carregando…" em `.vazio`. Botão vira "Gerando…" e fica desabilitado. Espera longa sem andamento real (predição com a LLM): `barraPredicao()`, `esp-progress--ativo` com brilho correndo e a etapa escrita embaixo |
| Vazio | frase em `.vazio` dizendo o que falta ("Nenhuma turma encontrada.") |
| Erro | `.erro-msg` com a mensagem da API |
| Deu certo / falhou ao salvar | `.msg` com `role="status"`, logo abaixo do formulário |

Movimento é curto: 120ms (mouse), 320ms (toda troca de tela, até entre sub-abas da mesma seção: `abrirRota()` reinicia `main.trocando`), 320ms (gaveta, sub-aba e painel novo esmaecem subindo 6px: `surgir`), 700ms (`--dur-grafico`: todo gráfico cresce do zero até o valor real. Barras com `--i` entram uma após a outra, linhas se desenham com `pathLength="1"` + `.traco`, pontos com `.ponto`). Gráfico novo usa essas classes. Quem pede menos movimento no sistema operacional não vê animação. Isso já está no CSS.

## Peças

| Preciso de | Uso |
|---|---|
| Ação principal (uma por painel) | `<button class="esp-btn esp-btn--primary">` |
| Outra ação, exportar CSV | `esp-btn esp-btn--secondary` (`esp-btn--sm` no cabeçalho do painel) |
| Botão só de ícone | `esp-iconbtn esp-iconbtn--ghost` + `aria-label` |
| Bloco da página | `<div class="panel"><h3>…</h3>…</div>` |
| Indicador | `<div class="stat-card"><div class="lbl">…</div><div class="num">…</div></div>` (`high`, `med`, `low` colorem). A parte do total vai num `badge` dentro do `.lbl`, à direita |
| Escolher entre poucas vistas do mesmo gráfico | `pilulas(id, rótulo, opções, atual)` e `valorPilula(id)`: trilho em `--surface-sunken`, a escolhida em `--action-primary`, avisa com o evento `change`. Gráfico não usa `<select>` para isso |
| Nível de risco | `<span class="badge alto">Alto (42%)</span>` (`alto`, `medio`, `baixo`, `neutro`) |
| Tabela | `<div class="table-wrap"><table>…`. Até 640px de altura (70% da tela, o que for menor): passando disso, rola dentro da caixa com o cabeçalho fixo, e a página não cresce. Em cartões (celular), quem rola é a página |
| Tabela que vira cartões no celular | `table-wrap em-cartoes` + `data-l="Rótulo"` em cada `<td>` menos o primeiro |
| Filtros | `<div class="filters">` com `select`/`input` e `aria-label`. Têm o visual das pílulas: trilho em `--surface-sunken`, raio `--radius-pill`, seta desenhada no CSS. O `select` com opção "todos" (`value=""`) continua cinza quando outro valor é escolhido, só com o texto em `--text-strong` e peso 500 (o normal é 400) |
| Formulário | `<form class="panel"><div class="form-grid"><label>…` |
| Lista curta | `.mini-list` > `.mini-row` (`.who` e `.meta`) |
| Comparar grupos ou mostrar um teste | tabela `est-tabela` com os números que um leigo entende (porcentagens, médias) e uma coluna de resultado: selo "Faz diferença" ou "Sem diferença clara" mais uma frase |
| Explicação em passos | `<ol class="como-decide">` com o título de cada passo em `<b>` |
| Explicação de um número | `<p class="note">` no fim do painel |
| Atenção | `<p class="aviso">` |
| Detalhe de um aluno | a gaveta: `openModal(aluno)` |
| Lista em páginas | `paginar(chave, lista, idPager, redesenhar)` + `<div class="pager" id="…">` |
| Escolher um aluno | busca com sugestões (`.sugestoes` e `.esp-listcard`), como em Predições |

As classes `panel`, `stat-card`, `badge` etc. ficam no `<style>` da `interface.html`. As `esp-*`, em `components/espiada.css`.

**Ícones:** [Lucide](https://lucide.dev) 0.460, em SVG com `class="ic"` (18px, traço 1,5). Os das áreas e sub-abas são `<symbol id="i-nome">` no começo da `interface.html`. Para um novo, baixe do site do Lucide e copie só as formas (`path`, `circle`...). Sem emoji e sem ícone preenchido.

**Marca:** o olho é o SVG animado das páginas. Existe **um só** na `interface.html`, porque os gradientes têm `id`. O JavaScript o muda de lugar conforme a largura. Para documentos, use os PNGs de `docs/marca/`. O efeito de plasma é o `olho.js` (`efeitoOlho(svg)`), com as cores lidas do próprio SVG (azuis da íris e vermelho dos vasos). Ele e o clique dos botões são as únicas animações que ignoram "reduzir movimento".

## Estrutura e larguras

| Largura | Menu | O que muda |
|---|---|---|
| 1024px ou mais | faixa com as áreas + menu com as sub-abas | layout completo |
| 768 a 1023 | gaveta pelo botão ☰ (todas as áreas) + sub-abas no topo da página | uma coluna, indicadores em 2 |
| menos de 768 | o mesmo + barra inferior com as áreas | alunos e turmas em cartões. Ficha sobe de baixo |

- **Nada some no celular:** a gaveta lista todas as áreas e sub-abas.
- Alvo de toque de pelo menos 44px no celular.
- A página nunca rola de lado. Quem rola é a `.table-wrap`, de lado e, em tabela longa, também para baixo.
- **Áreas e sub-abas** ficam na lista `AREAS` da `interface.html`: dela saem a faixa, o menu, a barra e o endereço (`#area/sub-aba`). Tela nova = uma linha ali + uma `<section id="sec-…">`.
- Áreas com várias sub-abas na mesma seção marcam cada bloco com `data-aba="resumo"` (aceita mais de um, separados por espaço). Quem redesenha esses blocos chama `aplicarAba()` no fim.
- **Até 2 assuntos por sub-aba**, juntos só se responderem à mesma pergunta.
- **Lista longa sai em páginas de 50** (`paginar()`). Escolher um item entre muitos é busca, não `<select>`.

## Tema escuro

Ligado pelo botão no menu, guardado só no navegador (`localStorage`, chave `tema`). Se a página usa os tokens de papel, funciona sozinho. Cuidado com `#fff` fixo e com `--esp-*`/`--neutral-*` direto: eles não mudam com o tema.

## Acessibilidade

- Contraste de 4,5:1 em texto, nos dois temas.
- Tudo funciona pelo teclado: o que é clicável é `<button>` ou `<a>`.
- Campo sem rótulo visível leva `aria-label`. Gráfico leva `role="img"` com o resumo no `aria-label`.
- Ao abrir gaveta ou menu: o foco entra, o resto fica `inert`, Esc fecha e o foco volta para onde estava.

## Textos

- Português do Brasil, "você", frases curtas. Só a primeira letra maiúscula: "Gerar predição".
- Botão: verbo + objeto ("Salvar pesos"). Reticências só em andamento ("Gerando…") e dica de campo.
- **Para leigo:** a tela não mostra termo estatístico (valor-p, IC 95%, d de Cohen, V de Cramér, razão de chances, AUC, quartil, desvio padrão, regressão). Diga o que o número quer dizer em frase ("Evadem mais: Instável (16,8%)", "metade entre 61 e 82", "valor do meio"). Os números técnicos ficam no CSV exportado e no `readme.md`.
- Risco é probabilidade, não sentença: "Risco alto", nunca "aluno problema". Sem emoji.
- Sem ponto e vírgula, travessão (o traço longo ou médio) e setas em texto que as pessoas leem: telas, mensagens de erro, documentos e o comentário da LLM. Use ponto, vírgula ou dois pontos. Hífen só dentro de palavra ("e-mail").
- Valor que falta aparece como "n/d". Nível com porcentagem: "Alto (42%)". Título da aba: "Painel · Espiada". Rodapé: "Espiada (SIMPA)".
- Vírgula decimal (`num()` e `pct()`). **Pendente:** a tabela de monitoramento e a ficha ainda mostram ponto (92.8%).
- O aluno vê o nível, **nunca a porcentagem**. Isso é decidido na API. A tela só mostra o que chega.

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
| 09/12/2026 | Área Config.: saiu a sub-aba Avisos (Telegram) e o ícone `bell` |
| 09/12/2026 | Filtros no visual das pílulas (trilho cinza, pílula escura quando há um valor escolhido) em todas as telas. Saíram os textos de rodapé do Resumo e do Desempenho |
| 09/12/2026 | Evolução: sem os filtros de semestre e de turma (`data-aba="resumo desempenho"` nos selects), porque com um semestre só não há evolução, as notas não têm mês e cada turma existe em um semestre só. A API também ignora esses filtros na evolução (`da_evolucao()`). A tabela da previsão se chama "Previsões" e saíram os textos de explicação embaixo do gráfico |
| 09/12/2026 | Minha conta ganhou o painel Senha (atual, nova e repetida). A `api()` da tela só volta ao login num 401 se a sessão acabou mesmo, para senha ou código errado aparecerem como mensagem |
| 09/12/2026 | Saiu a busca de aluno da barra do topo: o Monitoramento e Predições já têm a própria busca por nome |
| 09/12/2026 | Config. passou a aparecer para todos os perfis, com a sub-aba Minha conta (ícone `user`): o próprio usuário liga a verificação por e-mail (e-mail, depois o código) e desliga com a senha atual e `confirm()` avisando que a segurança diminui. As outras sub-abas de Config. seguem só da secretaria, e a lista de usuários mostra a verificação só como selo Ligada ou Desligada (saíram o botão Desligar e o campo no cadastro) |
| 09/12/2026 | Tabelas longas rolam dentro da `.table-wrap` (altura máxima de 640px ou 70% da tela) com o cabeçalho fixo (`position: sticky`). A linha de baixo do cabeçalho virou sombra, porque a borda some ao rolar |
| 09/12/2026 | Config. > Usuários: botão Desligar na coluna de verificação por e-mail, com `confirm()` avisando que a ação diminui a segurança do login (o mesmo padrão de Desativar acesso) |
| 09/12/2026 | Saiu a área Modelo (faixa, ícone `brain-circuit` e a seção `sec-avaliacao`): a tendência já aparece no gráfico de Evolução da Estatística, em linha do tempo. A rota `/api/estatisticas/tendencia` também saiu |
| 09/12/2026 | Área Modelo: saiu a sub-aba Como decide (e a classe `.como-decide`), a explicação fica só na página Sobre. A aba "Como o modelo funciona" da Sobre passou a se chamar LLM, para as abas caberem sem rolagem no computador. Na tabela dos níveis da Sobre, a coluna do nível não quebra linha (`.nowrap`) |
| 09/12/2026 | Evolução: ponto de previsão do semestre seguinte, em losango ligado por pontilhado, com o rótulo "previsão" acima, sem fundo próprio (fica na cor do painel). Embaixo, a tabela "Previsões" (`.prova-previsao`), com média prevista e real, sem texto de explicação. Legenda do ponto vazado virou "semestre em andamento, com notas parciais" |
| 09/12/2026 | Sobre: aba nova Como o modelo funciona (`#modelo`), em linguagem para leigo, com tabela dos níveis e listas `ul`/`ol` no mesmo estilo |
| 09/12/2026 | Linguagem para leigo: Fatores, Correlação e Grupos mostram só as porcentagens, as médias, um selo ("Faz diferença" ou "Sem diferença clara") e uma frase. Saíram das telas valor-p, IC 95%, d de Cohen, V de Cramér, razão de chances, Pearson e Spearman (continuam no CSV). Resumo sem moda, desvio padrão e atípicos, quartis viram "metade dos alunos entre", mediana vira "valor do meio". Aprovação sem a coluna de IC. Modelo explica o AUC em frase. Barras de evasão por grupo sem o traço do IC |
| 09/12/2026 | Estatística > Grupos volta para a tabela (uma linha por fator e variável), porque os cartões com eixo ficaram confusos. Saíram as classes `.cmp-*`. Médias de frequência com %, selo "Diferença detectada" ou "Sem diferença" |
| 09/12/2026 | Painel: os três primeiros gráficos redesenhados. "% alto" virou colunas em SVG com eixo em porcentagem, valor no topo e a média geral tracejada. "Empilhado" virou barras de 100% de 24px, com 2px entre os blocos e a parte de cada nível escrita dentro (token novo `--chart-rotulo`). A rosca virou SVG, com anel mais fino, intervalo entre as fatias, total com separador de milhar e legenda em colunas (nível, quantidade, parte). Os três têm balão ao passar o mouse. A grade dos gráficos da Estatística deixou de ser tracejada |
| 08/12/2026 | Textos sem ponto e vírgula, travessão e setas em todas as telas e documentos. Valor vazio passa do traço longo para "n/d", nível com porcentagem vira "Alto (42%)", tendência mostra "sobe", "desce" e "estável" sem seta, e o título da aba usa "·" |
| 08/12/2026 | Login: "Esqueceu o seu usuário ou senha?" abre a troca de senha no mesmo cartão (e-mail, depois as 6 casas do código e a senha nova). Cada bloco do cartão diz em `data-etapas` em quais etapas aparece. Mensagem verde de sucesso em `.ok` (`--status-success-text`) |
| 08/12/2026 | Painel: a rosca ficou maior (240 px) e, como a rede, fica no meio do painel, na altura do painel ao lado. A rede mostra duas áreas, risco alto em vermelho e risco médio em amarelo, com legenda e balão com os dois números |
| 08/12/2026 | Painel: histogramas de frequência e de nota média dos alunos, reaproveitando `graficoHistograma` da Estatística. O eixo começa perto do menor valor (o corte fica sempre à vista) e uma linha tracejada vermelha marca o corte (75% e 60) |
| 08/12/2026 | Área Modelo: só a sub-aba Tendência, que abre com o painel "Como o modelo decide o risco" (lista numerada `.como-decide`, a versão e as medidas vêm do modelo em uso). Saíram Resultado, Acerto, Por grupo e LLM x regras, com o CSS da matriz de confusão e da curva ROC |
| 08/12/2026 | Saiu o número de destaque do Painel e da Estatística, com o token `--type-hero`. Ficam os selos nos indicadores, as pílulas e o esmaecer na troca de tela |
| 08/12/2026 | Painel: "Alunos em risco crítico" volta para a cor dos outros painéis (saiu o `panel--escuro`) |
| 08/12/2026 | Área Modelo: "Como o modelo decide o risco" saiu da Tendência e virou a sub-aba Como decide (ícone `list`), a primeira da área. A Tendência fica só com a previsão de nota e frequência |
| 08/12/2026 | Estilo do Painel levado às telas com gráfico: número de destaque em cada sub-aba da Estatística (nota mediana, reprovação, último semestre, taxa de evasão, diferenças detectadas) e pílulas no lugar dos selects do boxplot e da aprovação. Toda troca de tela esmaece de novo (`trocar-tela` em `main`) |
| 08/12/2026 | Painel no estilo de um dashboard de SaaS (referência: case Keel no Behance, só a linguagem visual): número de destaque grande e leve (`--type-hero`, token novo), selos de porcentagem nos indicadores, tipo de gráfico em pílulas (`.pilulas`) no lugar do select e "Alunos em risco crítico" em painel escuro (`panel--escuro`). Tudo com os tokens existentes. O total do destaque fica em `--text-muted` porque o cinza claro não passava no contraste |
| 08/12/2026 | Estatística > Grupos: a tabela virou um cartão por fator (`.cmp-card`). Cada variável mostra as duas médias, a diferença com o IC 95% num eixo centrado no zero (mesma escala para a mesma variável), um selo e uma frase do resultado. Os números dos testes ficam numa linha pequena embaixo |
| 07/12/2026 | Login: etapa do código de verificação (MFA) com 6 casas animadas (`.slots`, no estilo do Code Slots do React Bits, em JS puro): dígito salta para a casa, casa cheia invertida, cursor piscando, tremida no erro |
| 07/12/2026 | Esmaecer em toda troca de tela, sub-aba e painel. Animação de crescimento em todos os gráficos (barras, empilhadas, rosca, rede, histograma, boxplot, linhas, ROC e IC) |
| 07/12/2026 | Barra de progresso animada ao gerar predição (ficha e área Predições). Cor própria da seleção de texto no tema escuro. Página 404 (`views/404.html`) no cartão da tela de login, com o olho procurando |
| 04/12/2026 | Área Config.: lista de usuários com desativar/reativar na sub-aba Usuários e sub-aba nova Instituição (ícone `landmark`). A página Sobre lê os dados institucionais |
| 04/12/2026 | Sub-aba Turmas: o código da turma vira botão (`.abrir`) e abre um painel com os alunos e o risco, em cartões no celular |
| 03/12/2026 | Sub-aba Auditoria na área Config. (ícone `shield-check`): tabela em cartões no celular, com e-mail e JSON quebrando dentro da célula |
| 30/11/2026 | Áreas na faixa e sub-abas no menu, endereço por sub-aba, listas em páginas de 50, busca de aluno na predição, efeito no olho e animação no clique dos botões |
| 30/11/2026 | Design system aplicado às três telas (Poppins, menu novo, gaveta, barra inferior, tema escuro). Em relação ao original do Claude Design: contraste corrigido em seis cores, links do tema escuro, séries de gráfico e regra de movimento reduzido |

O material de origem (protótipo e guia do Claude Design) não faz parte do repositório.
