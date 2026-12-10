# Espiada: Sistema de Monitoramento e Predição de Risco de Evasão Acadêmica (SIMPA)

Projeto do curso de Inteligência Artificial da Universidade Evangélica de Goiás (UniEVANGÉLICA), Anápolis, Goiás.

O Espiada é um sistema web que acompanha o desempenho dos alunos e aponta quem corre risco de evadir. Ele reúne notas, frequência e perfil de cada aluno num único banco, calcula um nível de risco (baixo, médio ou alto) e mostra num painel os alunos que precisam de atenção, para que a coordenação e os professores possam agir antes da evasão acontecer. Cada perfil de acesso enxerga só os alunos que pode ver.

## Autores

- Diego Garcez: full stack e documentação
- André Ribeiro: banco de dados e integração de llm

## O que o sistema faz

- **Importação dos dados acadêmicos:** notas, frequência, endereço e perfil socioeconômico entram no banco só pelo importador (`scripts/importar.py`), a partir de um dataset sintético com 5000 alunos e 450 docentes de Engenharia de Software (2023-1 a 2026-2). Todo semestre tem alunos do 1º ao 8º período: 4020 estão no curso hoje e 980, que entraram de 2019-2 a 2022-2, já se formaram. Formados não aparecem na lista nem recebem predição, mas as notas deles continuam na estatística e no treino da tendência. Os 120 alunos originais foram ampliados por `scripts/ampliar_dados.py`, na proporção de 18 docentes a cada 200 alunos. Nenhum registro é de uma pessoa real, e nenhuma tela permite editar nota ou frequência.
- **Navegação:** as áreas ficam na faixa lateral (Início, Estatística, Acadêmico e Config.) e as sub-abas de cada uma, no menu ao lado. Cada sub-aba tem endereço próprio, então Voltar e F5 funcionam, e toda troca de tela esmaece o conteúdo. No celular, as áreas vão para a barra inferior e as sub-abas, para o topo da página. Cada perfil vê só as áreas que pode usar. Há modo escuro. Para achar um aluno pelo nome, use a busca do Monitoramento ou a de Predições.
- **Painel geral:** cards com o total de alunos e quantos estão em risco alto, médio e baixo, a lista dos alunos em risco crítico e seis tipos de gráfico, escolhidos em pílulas acima do gráfico: colunas (% de alto risco por período, com a média geral tracejada), barras de 100% (alto, médio e baixo por período, com a parte de cada nível escrita no bloco), rosca (distribuição geral, com quantidade e parte na legenda), radar (risco alto e médio por período) e histogramas da frequência e da nota média dos alunos, com a linha do corte (75% de frequência força risco alto, nota abaixo de 60 soma pontos) e quantos ficam abaixo dele. Também mostra média, mediana, desvio padrão e quartis de nota e frequência. O filtro por período vale para o painel inteiro. Os gráficos são desenhados à mão em CSS e SVG, sem biblioteca.
- **Monitoramento:** tabela com todos os alunos visíveis, com período, frequência, nota, reprovações e risco. Tem busca por nome, filtros por período e por nível de risco e mostra 50 alunos por página. Clicar no aluno abre a ficha dele numa gaveta lateral (no celular, ela sobe de baixo).
- **Ficha do aluno:** notas e frequência de cada disciplina, separadas por semestre, a evolução com a tendência e o histórico de predições de risco.
- **Predição de risco:** o professor ou a secretaria busca um aluno pelo nome ou pela matrícula e gera a classificação. O modelo treinado calcula a chance de evasão, que aparece junto do nível (por exemplo, "Risco alto (62%)"), as regras duras têm a palavra final e uma LLM local escreve o comentário. A tela também mostra os fatores e os ajustes das regras duras. O aluno vê o próprio nível, mas não a porcentagem, nem pelo comentário da LLM. A seção [Como o risco é calculado](#como-o-risco-é-calculado) explica cada passo.
- **Recálculo em lote:** a secretaria pode recalcular a predição de todos os alunos de uma vez, em segundo plano, pelo botão Recalcular da área Config., que mostra o andamento. Quem não mudou desde a última análise é pulado. Uma mudança no prompt da LLM faz o lote seguinte reanalisar todos, menos quem teve o nível alterado à mão.
- **Histórico que não se perde:** cada predição vira uma linha nova no banco. Nada é sobrescrito, então dá para ver como o risco de um aluno mudou ao longo do tempo.
- **Perfis de acesso:** o aluno vê só o próprio desempenho. O professor vê só os alunos que passaram pelas turmas dele. A secretaria vê todos e cadastra usuários. Qualquer tentativa fora disso é negada e registrada na auditoria.
- **Feedback do aluno:** na sub-aba Feedback, o aluno avalia o curso ou a instituição (nota de 1 a 5 e comentário opcional) e vê a lista dos feedbacks que já enviou. O professor e a secretaria veem os feedbacks na ficha do aluno. Avaliação 1 ou 2 conta como reclamação no cálculo de risco.
- **Modelo:** não tem mais área própria (saiu em 09/12/2026). A explicação de como o modelo decide o risco fica na aba LLM da página Sobre, e a previsão de nota e frequência aparece no gráfico de Estatística > Evolução e na ficha do aluno. As medidas de acerto (matriz de confusão, precisão, revocação, F1, curva ROC, IC 95%, acerto por período e turma e a comparação entre regras e LLM) seguem calculadas pela API (`GET /api/avaliacao`) e pelos testes. A seção [Avaliação do modelo de risco](#avaliação-do-modelo-de-risco) explica as regras.
- **Tendência:** a ficha do aluno mostra a nota e a frequência previstas para o próximo semestre, e o gráfico de Estatística > Evolução mostra o semestre seguinte previsto, com quanto a previsão acerta num teste com semestres escondidos. A seção [Tendência de nota e frequência](#tendência-de-nota-e-frequência) explica como.
- **Estatística:** medidas descritivas, histogramas, boxplots, aprovação e reprovação, evolução por semestre e exportação em CSV, com filtros por período, semestre e turma (menos na Evolução, que mostra sempre todos os semestres: cada turma existe em um semestre só) e disciplina, divididos nas sub-abas Resumo, Desempenho e Evolução. A variável e o agrupamento do boxplot e o recorte da aprovação são escolhidos em pílulas. O professor vê só as próprias turmas. A secretaria também vê os fatores ligados à evasão e a comparação entre grupos, mostrada numa tabela com as duas médias, um selo ("Faz diferença" ou "Sem diferença clara") e uma frase. As telas evitam termos estatísticos: os números completos dos testes (valores-p, intervalos de confiança, tamanho de efeito) saem no CSV de cada painel. A seção [Estatística](#estatística) explica cada cálculo.
- **Turmas:** a sub-aba Turmas lista as turmas com disciplina, docente, semestre, turno, modalidade e vagas, com busca, filtro por semestre e 50 por página. Clicar no código da turma mostra os alunos dela, com nota, frequência, situação e risco, do maior risco para o menor. Clicar no aluno abre a ficha. O professor vê só as próprias turmas.
- **Cadastro de usuários:** a secretaria cadastra aluno, professor ou secretaria pela área Config.
- **Perfis de acesso:** na área Config., sub-aba Usuários, a secretaria busca usuários por e-mail, nome ou perfil, vê o que cada perfil pode ver e desativa ou reativa um acesso. Desativar não apaga nada: a pessoa só deixa de entrar, e quem estava logado cai na próxima ação. Ninguém desativa a si mesmo.
- **Dados institucionais:** na sub-aba Instituição, a secretaria preenche nome, cidade, CNPJ (conferido pelos dígitos verificadores), encarregado de dados e prazo de guarda. A página Sobre e a Política de Privacidade mostram esses valores. Campo vazio continua com o aviso de "a preencher".
- **Auditoria e limite de chamadas:** toda chamada à API fica gravada na tabela `auditoria` (quem, o quê, quando, resultado e IP), inclusive login errado e acesso negado. Nas alterações, guarda também o que foi enviado, sem a senha, e o valor que foi substituído (os pesos antigos, ou o nível de risco antes de uma predição ou alteração manual). A secretaria consulta o registro na área Config., sub-aba Auditoria. Cada usuário faz no máximo 10 alterações pela mesma função a cada 3 h. A seguinte é recusada com o tempo de espera. Consultas e login ficam fora desse limite (o login tem o bloqueio próprio por senha errada, também contado na tabela `auditoria`, então ele continua depois de reiniciar o servidor).
- **Relatórios:** na sub-aba Relatórios, o professor e a secretaria geram o relatório do curso (todos os alunos que acompanham, com indicadores e risco), de uma turma (notas, frequência, situação e risco de cada aluno, o professor só vê as próprias turmas) ou de um aluno. Cada um pode ser baixado em CSV, que abre direto no Excel, ou impresso e salvo em PDF pelo próprio navegador. A situação aparece em palavras ("Em curso", "Reprovado por nota"), nunca o código do banco, e prova ou projeto sem nota aparece como "Não realizado", também na ficha do aluno. O aluno baixa o próprio relatório de desempenho na sub-aba Relatório, com o nível de risco e sem a porcentagem.
- **Pesos das regras:** a secretaria muda o peso de cada regra de risco, de 0 a 5, na área Config. Os cortes de nível e as regras duras não mudam. Com modelo treinado, o risco mostrado continua vindo dele. Os pesos valem para o cálculo por regras.

## Como o risco é calculado

**Com modelo treinado** (o caso normal), o nível vem da chance de evasão calculada por ele: abaixo de 15% é baixo, de 15% a 30% é médio e a partir de 30% é alto. As regras duras têm a palavra final e a LLM só escreve o comentário. A versão 2 do modelo está em uso desde 08/12/2026. A seção [Treinamento do modelo de risco](#treinamento-do-modelo-de-risco) explica como ele aprende.

**Sem modelo treinado**, o cálculo tem três camadas: uma pontuação por regras, uma opinião da LLM e as regras duras. A pontuação e os fatores mostram **por que** o sistema apontou risco. A LLM é uma análise complementar.

**Pontuação por regras.** Cada sinal de alerta soma pontos: frequência média abaixo de 75% (+2), nota média abaixo de 60 (+2), reprovação no histórico (+2) e reclamação no feedback, ou seja, avaliação 1 ou 2 (+1). Morar a mais de 30 km do campus também é uma regra, mas com peso 0, que a desliga: ela quase não separa quem evade (14% contra 11%). Esses pesos foram revistos em 08/12/2026 nos alunos de treino do modelo. A reprovação subiu de 1 para 2 porque separa bem (22% de evasão com ela, 4% sem), e a distância caiu de 1 para 0. Nos alunos de teste, a AUC do nível foi de 0,723 para 0,758. Com esses pesos, ninguém fica com 3 pontos sem reclamação, o que resolveu o caso dos 3 pontos com evasão parecida com a de 4. Com 4 pontos ou mais o risco é alto, com 2 ou 3 é médio, e abaixo disso é baixo. Um indicador sem dado, como o de um aluno ainda sem notas, não soma ponto. Esses são os pesos padrão, da lista `REGRAS` de `app/models/predicao.py`. Os pesos em uso ficam na tabela `pesos_regras` e a secretaria muda cada um, de 0 a 5, na área Config. (0 desliga a regra). Os cortes de 4 e 2 pontos e as regras duras não mudam.

**Opinião da LLM.** A LLM recebe os indicadores do aluno, o resumo de cada semestre (nota média, frequência média e reprovações), os três últimos comentários dele e a pré-análise das regras. Com isso ela enxerga o que as médias escondem: a tendência entre os semestres e o tom dos comentários. Ela devolve um nível e um comentário curto, num JSON com formato obrigatório. Não é um chat: o prompt é fixo e ninguém digita nada para ela. O comentário do aluno entra como dado, e o prompt manda ignorar qualquer ordem escrita nele. Antes de gravar a resposta, o sistema tira do comentário ponto e vírgula, travessão e setas, como no resto do texto que as pessoas leem (`_limpar()` em `app/models/llm.py`).

**Limite da LLM.** Sem modelo treinado, a LLM pode mudar o nível das regras em no máximo um degrau (`LLM_PASSO_MAXIMO`). Se as regras dizem "baixo", ela pode chegar no máximo a "médio".

**Regras duras.** Valem por cima do modelo, da pontuação e da LLM. Por isso, um aluno pode aparecer como "Risco alto (22%)": a porcentagem continua sendo a estimativa do modelo, e o nível subiu por causa da regra:

- frequência abaixo de 75% deixa o risco em **alto**.
- menos de 8 registros acadêmicos (`HISTORICO_MINIMO`) limitam o risco a **médio**, porque ainda não há dados suficientes para cravar "alto".
- quando as duas valem ao mesmo tempo, o histórico curto vence e o risco fica **médio**.

**Sem a LLM.** Se o Ollama estiver fora do ar ou a resposta vier fora do formato, a predição sai sem comentário, usando o modelo treinado (ou só as regras, se não houver modelo), fica marcada com `origem = regras` e a tela mostra o aviso com o motivo. O sistema nunca deixa de funcionar por causa da LLM.

**Alteração manual.** A secretaria, ou o professor que dá aula para o aluno, pode trocar o nível na ficha do aluno, sempre com uma justificativa (até 1000 caracteres). A alteração vira uma linha nova em `predicao_ia`, com `origem = manual`, quem alterou e a justificativa, e passa a ser o risco mostrado nas telas, sem porcentagem. Ela vale até alguém clicar em **Gerar predição** de novo. O recálculo em lote não passa por cima dela. As regras duras continuam valendo: um nível que elas não permitem é recusado. O aluno vê a justificativa no próprio histórico, mas não quem alterou. A avaliação LLM x regras ignora os alunos alterados manualmente.

### A LLM

**Nos nossos testes locais usamos o `qwen3:4b`** (4 bilhões de parâmetros), rodando na própria máquina pelo [Ollama](https://ollama.com). Nenhum dado vai para a nuvem.

**Opção em nuvem:** `OLLAMA_MODEL=gpt-oss:20b-cloud` no `.env` usa a `gpt-oss:20b` da OpenAI pelo Ollama Cloud (o container local repassa o pedido, e o contexto do aluno sai da máquina). Testamos em 08/12/2026: a conexão funciona, mas o Ollama Cloud não tem cota grátis, cobra por token (US$ 0,07 por milhão de entrada e US$ 0,30 por milhão de saída), e sem créditos responde 402. A gpt-oss local não cabe neste computador (precisa de uns 16 GB livres de memória). Como ela não desliga o raciocínio, `llm.py` pede raciocínio baixo (`think="low"`) e dá mais espaço à resposta (`num_predict` 1500).

A escolha do modelo muda pouco a predição, desde que ele tenha **pelo menos 2 bilhões de parâmetros**. O motivo está no próprio desenho: a LLM só pode mover o nível das regras em um degrau, e as regras duras valem por cima dela. Para usar outro modelo, basta definir a variável de ambiente `OLLAMA_MODEL` antes de subir o servidor (por exemplo, no PowerShell, `$env:OLLAMA_MODEL = "qwen3:4b"`).

O `qwen3:4b` foi usado **só em testes locais**. Os dados enviados a ele **não passaram por tratamento de acordo com a LGPD**: o sistema não manda nome, matrícula nem endereço, e o texto livre do feedback passa por `mascarar()` (`app/models/predicao.py`), que troca e-mail, link, código de matrícula, números com 8 ou mais dígitos (telefone, CPF, RG) e o nome do próprio aluno por marcadores como "[e-mail]". Nomes de outras pessoas escritos no comentário ainda passam. Isso não foi avaliado como anonimização nos termos da lei. A chance de evasão também não vai para a LLM (só o nível), porque o aluno lê o comentário e não pode ver a porcentagem. Os comentários antigos, feitos quando ela ia, ficam ocultos para o aluno.

A temperatura é 0 e a semente é fixa, então a mesma entrada dá a mesma resposta. O modelo fica carregado na memória por 30 minutos depois de cada uso. A primeira chamada é a mais lenta, porque carrega o modelo. As outras variáveis opcionais são `OLLAMA_URL` (padrão `http://localhost:11434`) e `OLLAMA_TIMEOUT` (padrão 120 segundos).

**Recálculo em lote.** Pelo terminal, `flask --app app/Espiada.py recalcular-predicoes` analisa todos os alunos (`--forcar` reanalisa também quem não mudou). Pela API, a secretaria usa `POST /api/predicoes/recalcular` e acompanha o andamento em `GET /api/predicoes/recalculo`. Para saber quem mudou, o sistema guarda a cada análise um resumo (hash) do que a LLM recebeu, junto com o modelo e a versão do prompt. Se o resumo for igual ao da última análise, o aluno é pulado. Antes de começar, o sistema confere se o Ollama responde, e se a LLM falhar três vezes seguidas, o lote para.

## Avaliação do modelo de risco

A área **Modelo** (só a secretaria) tem só a sub-aba **Tendência**, com a previsão de nota e frequência. A explicação passo a passo de como o modelo decide o risco saiu dali em 09/12/2026 e fica na aba LLM da página Sobre (`/sobre.html#modelo`). As medidas descritas nesta seção (matriz de confusão, ROC, avaliação por grupo, LLM x regras) continuam calculadas pela API e pelos testes, mas saíram da tela em 08/12/2026 para deixar a área mais simples na apresentação. A avaliação compara o risco previsto com o que de fato aconteceu. A tabela `desfechos_alunos` é o gabarito: diz quem evadiu na janela de 12 meses (505 dos 4020 alunos no curso, 12,6%, formados não têm desfecho). O código fica em `app/models/avaliacao.py`, e o gabarito só é lido ali, para medir o acerto e servir de resposta no treinamento. Ele nunca é variável de entrada do cálculo do risco.

**As regras da avaliação**

1. **O que conta como acerto.** Evasão é o caso "positivo". Para virar uma previsão de sim ou não, o nível de risco passa por um **corte**, escolhido na tela: **médio ou alto** (padrão: médio e alto contam como "previu evasão") ou **só alto** (mais exigente).
2. **Matriz de confusão.** Cada aluno cai numa de quatro caixas: **verdadeiro positivo** (previu e evadiu), **falso positivo** (previu e o aluno ficou: alarme falso), **falso negativo** (não previu e o aluno evadiu: escapou) e **verdadeiro negativo** (não previu e o aluno ficou).
3. **Métricas**, todas tiradas da matriz (VP, FP, FN e VN são as quatro caixas):

   | Métrica | Conta | O que responde |
   |---|---|---|
   | Acurácia | (VP + VN) / total | Quantos alunos o modelo classificou certo |
   | Precisão | VP / (VP + FP) | De quem o modelo apontou, quantos evadiram de fato |
   | Revocação (sensibilidade) | VP / (VP + FN) | De quem evadiu, quantos o modelo apontou antes |
   | Especificidade | VN / (VN + FP) | De quem ficou, quantos o modelo não apontou |
   | F1 | 2 × precisão × revocação / (precisão + revocação) | Equilíbrio entre precisão e revocação |

   Quando a conta divide por zero (por exemplo, precisão com ninguém apontado), o resultado aparece como "n/d".
4. **A acurácia engana aqui.** Como só 12,6% evadem, quem "chuta" que ninguém evade já acerta 87,4% sem prever nada. Por isso as medidas que importam são revocação, precisão, F1 e AUC.
5. **AUC e curva ROC.** A AUC é a chance de um aluno que evadiu, sorteado, ter pontuação de risco maior que um aluno que ficou (empate conta meio). 0,5 é o mesmo que sortear. 1 separa todo mundo. O cartão da tela mostra a AUC do **nível final** (baixo, médio, alto), que é o que o sistema entrega. A AUC da pontuação (0 a 7, antes das regras duras) acompanha a curva ROC, em que cada ponto é um corte da pontuação: quanto mais a curva sobe à esquerda da diagonal, melhor.
6. **Evasão real por nível.** Mostra a taxa de evasão dos alunos de cada nível. Se o modelo ordena bem, ela sobe de baixo para alto.
7. **LLM x regras.** Entram só os alunos cuja última predição guardada veio da LLM, e as regras são medidas **nesses mesmos alunos**, para a comparação ser justa. Predições feitas com o modelo treinado não entram, porque nelas a LLM só comenta. Com menos de 10 alunos que evadiram ou 10 que ficaram (`EVENTOS_MINIMOS`), a tela avisa que não dá para concluir nada. Se só parte dos alunos tiver predição da LLM, a tela avisa que o resultado vale apenas para esse grupo, porque ele pode não ser uma amostra aleatória.
8. **Intervalo de confiança de 95% (IC 95%).** Mostra a faixa de valores plausíveis para cada medida, dada a quantidade de alunos. As proporções usam o método de **Wilson** e a AUC usa o de **DeLong**, que trata empates. O F1 fica sem intervalo. O IC cobre só a incerteza da amostra. Como os dados são sintéticos e o desfecho foi gerado a partir de indicadores parecidos com os das regras, ele mede o acerto sobre este dataset. Com dados reais, o mesmo cálculo mostraria a incerteza sobre os alunos da instituição.

**Resultado atual das regras (4020 alunos no curso)**

| Nível | Alunos | Evadiram | Taxa de evasão |
|---|---|---|---|
| Alto | 644 | 260 | 40,4% |
| Médio | 1287 | 163 | 12,7% |
| Baixo | 2089 | 82 | 3,9% |

| Corte | Precisão | Revocação | F1 |
|---|---|---|---|
| Médio ou alto | 21,9% | 83,8% | 0,347 |
| Só alto | 40,4% | 51,5% | 0,453 |

A AUC do nível final é 0,769 (IC 95%: 0,747 a 0,791) e a da pontuação é 0,772 (IC 95%: 0,750 a 0,794). As regras ordenam bem (no nível alto a evasão é cerca de 10 vezes a do baixo) e deixam escapar 82 evasões classificadas como baixo risco (16% delas). Com os pesos antigos eram 154 (30%).

## Treinamento do modelo de risco

Treinar é fazer o computador descobrir os pesos do cálculo olhando alunos cujo resultado já é conhecido. O modelo é uma **regressão logística**, escrita sem biblioteca nova em `app/models/treino.py`. Para treinar, com o banco no ar:

```
flask --app app/Espiada.py treinar-modelo
```

1. **Variáveis.** Nota e frequência médias, nota do semestre atual, taxa e quantidade de reprovações, período e tendência (inclinação de nota e frequência por semestre, queda de nota e mudança no último semestre). Não entram nome, matrícula, gênero, renda, endereço, `indicadores_risco` nem o próprio gabarito.
2. **Prova por validação cruzada (desde 09/12/2026).** Os alunos são divididos em 5 partes, com a mesma proporção de evasão em todas. Em 5 rodadas, o modelo aprende com 4 partes e prevê a que ficou de fora. Assim cada um dos 4020 alunos (505 evasões) recebe uma chance de um modelo que não o viu, e a prova usa todos, em vez de só 20%.
3. **Versão guardada.** Depois da prova, o modelo aprende com todos os alunos, e são esses pesos que vão para uso. A prova mediu a receita com 80% dos alunos em cada rodada, então o número tende a ser um pouco pessimista, o que é seguro.
4. **Aprovação.** A nova versão só entra em uso se o ganho de AUC sobre a referência (as regras ou o modelo em uso) for positivo em todo o intervalo de confiança de 95% (bootstrap pareado). Quando a referência é um modelo que aprendeu com todos os alunos, ele já os viu, e a comparação o favorece: a troca é cautelosa e só acontece com ganho claro (por exemplo, com dados novos). Toda tentativa fica guardada na tabela `modelo_risco`.
5. **Avaliação por período e por turma.** Usa a chance que cada aluno recebeu na validação cruzada (`treino.alunos_previstos_fora()`), então todos os alunos entram, e todos os 8 períodos têm evasões suficientes para medir o acerto.

**Por que a troca.** Na prova separada antiga, só 20% dos alunos (804, com 101 evasões) mediam o acerto, e a margem de erro ficava larga. Com todos na prova, ela caiu cerca de 60%:

| Prova | Alunos (evasões) | AUC do modelo (IC 95%) | AUC das regras (IC 95%) | Ganho do modelo (IC 95%) |
|---|---|---|---|---|
| Separada, 20% (até a versão 2) | 804 (101) | 0,787 (0,733 a 0,842) | 0,756 (0,703 a 0,809) | 0,031 (0,007 a 0,057) |
| Validação cruzada, todos | 4020 (505) | 0,797 (0,775 a 0,818) | 0,772 (0,750 a 0,794) | 0,025 (0,015 a 0,034) |

Para conferir se o IC 95% acerta, a prova separada foi repetida com 200 sorteios diferentes de alunos: a faixa conteve o valor da validação cruzada em 95,5% das vezes para o modelo, 96,5% para as regras e 96% para o ganho, perto dos 95% prometidos.

**Versão em uso.** A versão 2 foi aprovada em 08/12/2026 pela prova separada (ganho de 0,031 sobre as regras, IC 95% de 0,007 a 0,057). A porcentagem é calibrada: no grupo de maior risco do teste, o modelo previu 39,1% de evasão e 37,9% evadiram. A versão 3, a primeira pela validação cruzada, ganhou das regras (0,025, IC 0,015 a 0,034), mas não da versão 2 (−0,004, IC −0,007 a −0,001): a versão 2 já tinha visto 80% desses alunos, e por isso levava vantagem na comparação. As duas usam a mesma receita, e a 3 aprendeu com todos os alunos, então o grupo decidiu ativá-la manualmente em 09/12/2026 (`UPDATE modelo_risco SET aprovado = true WHERE modelo_id = 3`). **A versão 3 está em uso desde então.**

## Tendência de nota e frequência

Além do risco, o sistema prevê a **média de nota e de frequência do próximo semestre** de cada aluno (na ficha) e do curso ou de um período (no gráfico de Estatística > Evolução). O código fica em `app/models/tendencia.py`, e o treino é feito sozinho na primeira vez que a previsão é pedida.

1. **Modelo.** Uma regressão linear com regularização (ridge), escrita sem biblioteca nova, uma para a nota e outra para a frequência. É aprendizado supervisionado: cada exemplo é o histórico do aluno até um semestre, e a resposta certa é a média do semestre seguinte.
2. **Variáveis.** Média do último semestre, média de todos os semestres, inclinação da reta (de nota e de frequência), reprovações do último semestre e quantidade de semestres. Só entram semestres concluídos, porque nota parcial não se compara com a final. Não entram nome, matrícula, perfil socioeconômico, `indicadores_risco` nem `desfechos_alunos`.
3. **Gabarito escondido.** Os alunos são divididos em 80% para treino e 20% para teste, sempre da mesma forma. O modelo aprende com todos os semestres dos alunos de treino. Dos alunos de teste, o último semestre concluído fica escondido: o modelo prevê esse semestre só com os anteriores, e só depois a previsão é comparada com o que aconteceu.
4. **Referências.** O modelo é comparado com dois jeitos simples de prever: repetir a média do semestre anterior e seguir a reta dos semestres. Ele só é usado se errar menos que repetir o semestre anterior em todo o intervalo de confiança de 95% (bootstrap pareado). Senão, a previsão repete o semestre anterior.
5. **Direção.** Mudança de até 2 pontos conta como estável. Acima disso, a nota ou a frequência sobe ou desce.

**Resultado (741 alunos de teste, semestre escondido 2026.1)**

| No semestre escondido | Nota: erro médio | Nota: erro de até 5 | Nota: direção certa | Frequência: erro médio |
|---|---|---|---|---|
| Modelo | 3,01 | 81,9% | 54,8% | 2,08 |
| Repetir o semestre anterior | 3,76 | 71,4% | 30,1% | 2,32 |
| Seguir a reta dos semestres | 3,89 | 71,5% | 43,6% | 2,80 |

O modelo erra 0,75 ponto a menos na nota (IC 95%: 0,54 a 0,94) e 0,25 a menos na frequência (IC 95%: 0,15 a 0,35), então é ele que faz a previsão. Na média de cada período, a nota prevista ficou a até 3 pontos da real. O modelo tende a puxar as previsões para a média geral: quem foi muito bem no último semestre costuma aparecer com uma leve queda prevista, e quem foi mal, com uma leve alta. Com dados reais, a mesma comparação seria feita sobre o histórico da instituição.

**O semestre depois do que está em curso (gráfico de evolução).** Na Estatística > Evolução, a secretaria vê, depois do semestre em curso (2026.2, ainda com notas parciais), um ponto a mais com a previsão de 2027.1. Como 2026.2 ainda não terminou, a previsão anda dois passos: o modelo prevê o fim de 2026.2, junta essa previsão ao histórico como se o semestre estivesse concluído (as reprovações repetem as do semestre anterior) e prevê 2027.1. O ponto é a média dos alunos que seguem no curso e já têm um semestre concluído. Quem está no último período (conclui o curso agora) fica de fora, e com o filtro de período entra quem vai estar naquele período em 2027.1. Só aparece sem filtro ou com o de período, para grupos de pelo menos 5 alunos, e não aparece para o professor (usa todas as disciplinas dos alunos).

A prova é a mesma ideia do gabarito escondido, com dois semestres: dos alunos de teste, os dois últimos semestres concluídos ficam escondidos, o modelo prevê o primeiro, usa essa previsão para prever o segundo e só depois o segundo é comparado com o real (`tendencia.avaliar_dois_passos()`). Resultado nos 614 alunos de teste: nota prevista 67,3 na média contra 67,5 real, erro médio de 3,7 pontos por aluno (repetir o semestre daria 4,8), e frequência prevista 86,4% contra 86,6%, erro médio de 2,0 (repetir daria 2,4). A tela mostra essa tabela embaixo do gráfico, com o título "Previsões".

## Estatística

A área **Estatística** usa `app/models/estatistica.py` (consultas e organização) e `app/models/inferencia.py` (testes estatísticos feitos à mão, sem biblioteca nova). O professor vê só os registros das próprias turmas. A secretaria vê todos e é a única que acessa fatores de evasão e comparação entre grupos, porque eles usam o desfecho e o perfil socioeconômico. O desfecho é lido só por `avaliacao.gabarito()` e nunca volta para a predição.

**Como cada resultado é calculado**

- **Unidade de análise.** Medidas, distribuições e aprovação contam registros (uma matrícula em uma disciplina). Fatores e comparações contam alunos, um por pessoa, para que quem cursou mais disciplinas não pese mais.
- **Medidas descritivas.** Quartis por interpolação linear (`percentile_cont`), desvio padrão amostral e moda só quando algum valor se repete. Na disciplina em curso vale a nota parcial. Valor atípico é o que fica a mais de 1,5 intervalo interquartil dos quartis.
- **Aprovação.** As taxas usam só matrículas concluídas, com intervalo de Wilson. O ranking de turmas exige pelo menos 20 matrículas concluídas.
- **Grupo mínimo.** Qualquer grupo com menos de 5 alunos distintos fica de fora das medidas, distribuições, aprovação, evolução, fatores, comparações e avaliação por grupo (LGPD).
- **Evolução.** A tendência é a inclinação da regressão linear das médias por semestre. O semestre em curso aparece no gráfico, mas fica fora da conta, porque nota parcial não se compara com nota final. O filtro por período usa o período em que o aluno estava naquele semestre (calculado pelo ingresso), então 2023-1 tem do 1º ao 8º período. Os cartões do Painel usam o período de hoje e só os alunos no curso.
- **Fatores.** Taxa de evasão por grupo com IC 95%, razão de chances (Woolf), qui-quadrado e V de Cramér, que mede o tamanho da associação. Correlações de Pearson e Spearman com a evasão.
- **Comparação entre grupos.** Diferença de médias com IC 95%, teste t de Welch, Mann-Whitney e d de Cohen. A tela só marca diferença quando os dois testes concordam.
- **Vários testes de uma vez.** Os valores-p usam a correção de Holm dentro de cada tabela, para reduzir falsos achados.
- **Avaliação por período e turma.** Usa só os alunos que o modelo não viu no treino. Se os dados mudaram e a divisão não reproduz a AUC guardada, a API pede um novo treino. Grupo com menos de 10 evasões ou permanências não recebe AUC. Hoje isso vale para o 1º período e para todas as turmas.
- **LLM x regras.** O teste de McNemar compara os dois nos mesmos alunos: binomial exato até 25 discordâncias e qui-quadrado acima disso.
- **CSV.** Cada tabela sai com ponto e vírgula e vírgula decimal, para abrir direto no Excel em português, e respeita os filtros e o perfil.

**Como ler os resultados.** Associação não prova causa, e os dados são sintéticos. Com 5000 alunos, até um efeito muito pequeno fica estatisticamente significativo, então o tamanho do efeito importa tanto quanto o valor-p. A razão de chances da tabela não é ajustada: morar a mais de 30 km aparece com 1,22 sozinho, mas cai para 1,08 ao considerar nota, frequência e reprovações, porque quem mora longe tende a ter frequência menor.

## Tecnologias

Docker e Docker Compose para rodar o sistema inteiro, Python 3.14 na imagem (3.10+ fora dela), Flask, Waitress (servidor da aplicação no Docker), Werkzeug (hash de senha e erros HTTP), Click (comandos de terminal), PostgreSQL 17 (com o driver `psycopg`), Ollama com o cliente `ollama` para Python e HTML, CSS e JavaScript puro nas telas. O visual segue um design system próprio (`design.md`), com a fonte Poppins servida pelo próprio sistema e tema claro e escuro. A arquitetura é MVC: os models guardam os dados e as regras, as views são as telas e os controllers recebem os pedidos, conferem login e perfil e devolvem JSON.

## Como executar

O sistema inteiro roda no Docker: a aplicação (`web-espiada`) e o PostgreSQL (`banco-espiada`). Não é preciso instalar Python nem PostgreSQL.

1. Instale e abra o [Docker Desktop](https://www.docker.com/products/docker-desktop/).
2. Baixe o código (botão **Code** e depois **Download ZIP**) e extraia em uma pasta. Se preferir, clone o repositório com o git:

   ```
   git clone https://github.com/DiegoGDutra/Projeto-Espiada
   ```

3. (Recomendado) Copie `.env.example` para `.env` e preencha `SECRET_KEY` e `POSTGRES_PASSWORD`. Sem a `SECRET_KEY`, reiniciar o container desloga todo mundo. Sem a `POSTGRES_PASSWORD`, a senha do banco fica `espiada`, que serve só para desenvolvimento. Use só letras e números. O PostgreSQL só lê essa senha ao criar o banco: para trocar a de um banco que já existe, rode `docker compose exec banco psql -U espiada -c "ALTER USER espiada PASSWORD 'NovaSenha123'"`, ponha a mesma no `.env` e suba de novo.
4. Abra o terminal na pasta do projeto, a que contém o `docker-compose.yml`, e suba tudo:

   ```
   docker compose up -d --build
   ```

   Na primeira vez, o sistema cria as tabelas, importa o dataset, cria os logins e treina o modelo de risco, sozinho e em poucos segundos depois de baixar as imagens. Nas próximas, ele não mexe nos dados que já existem.

5. Abra no navegador:

   ```
   https://localhost
   ```

   Na primeira vez, o navegador avisa que a conexão não é confiável, porque o certificado é de uma autoridade criada no próprio computador. Para tirar o aviso, veja [HTTPS](#https) logo abaixo.

Os containers voltam sozinhos sempre que o Docker inicia. Ative no Docker Desktop a opção de iniciar com o Windows para o sistema subir junto com o computador. Pelo Docker Desktop, ligue e pare pelo grupo **espiada** da aba *Containers*. O botão *Run* da aba *Images* ignora o `docker-compose.yml` e cria containers que não funcionam.

**Comandos do dia a dia**

| Para | Comando |
|---|---|
| Aplicar uma mudança no código | `docker compose up -d --build` |
| Ver o log da aplicação | `docker compose logs -f web` |
| Parar sem apagar nada | `docker compose stop` |
| Ligar de novo | `docker compose start` |
| Treinar o modelo de novo | `docker compose exec web flask --app app/Espiada.py treinar-modelo` |
| Recalcular as predições | `docker compose exec web flask --app app/Espiada.py recalcular-predicoes` |
| Rodar um teste | `docker compose exec web python testes/teste_api.py` |
| Teste de carga (50 usuários ao mesmo tempo) | `docker compose exec web python testes/teste_carga.py` |
| Testes de segurança | `docker compose exec web python testes/teste_seguranca.py` |
| Zerar o banco (**apaga os dados**) | `docker compose down -v` e depois `docker compose up -d --build` |

Os testes são `teste_banco.py`, `teste_api.py`, `teste_llm.py`, `teste_modelo.py`, `teste_estatistica.py`, `teste_carga.py` e `teste_seguranca.py`. Eles não precisam do Ollama e usam esquemas próprios do banco, recriados a cada execução, sem mexer nos dados de verdade.

**Testes de segurança.** O `teste_seguranca.py` tenta de propósito o que um atacante tentaria e confere que o sistema recusa: rota sem login, injeção de SQL nos filtros e na busca, sessão forjada, um perfil fazendo o que é de outro (aluno vendo outro aluno, professor fora das próprias turmas), campos a mais no corpo da requisição, script no comentário do aluno, envio a partir de outro site, senha na resposta ou na auditoria, caminho para fora da pasta pública, erro interno mostrando detalhes, fórmula em CSV e senha errada repetida. Também confere os cabeçalhos de segurança que toda resposta leva (`X-Content-Type-Options`, `X-Frame-Options`, `Content-Security-Policy` e `Referrer-Policy`).

**Teste de carga.** O `teste_carga.py` monta o esquema `teste_carga` com os 5000 alunos (4020 no curso) e treina o modelo (com os dados atuais ele é aprovado, então o risco vem dele), sobe o mesmo servidor do container (Waitress, 8 threads, auditoria ligada) num processo à parte e faz 50 usuários (25 da secretaria e 25 professores) entrarem ao mesmo tempo e abrirem, em 3 rodadas, a lista de alunos com o risco, as medidas do Painel, as turmas e a ficha de um aluno. A meta (RNF04) é 95% das respostas de cada tela abaixo de 2 s. Resultado em 08/12/2026, num computador comum e com o modelo em uso: 650 respostas em cerca de 10 s, com p95 de 1,45 s na lista de alunos e 1,4 s nas medidas (as telas mais pesadas), 0,6 s nas turmas e 0,7 s na ficha. Dá para mudar o número de usuários e de rodadas: `python testes/teste_carga.py 100 5`.

**HTTPS.** O container `https-espiada` (Caddy) fica na frente da aplicação: atende `https://localhost`, `https://127.0.0.1` e o IP do computador na rede local, redireciona `http://` para `https://` e repassa para a aplicação, que não fica mais aberta na porta 5000. O certificado é emitido por uma autoridade criada no próprio computador, guardada no volume `espiada_https`, sem domínio e sem internet. O cookie de login só viaja por HTTPS, e a auditoria grava o IP de quem acessou, repassado pelo proxy. No Docker Desktop do Windows, esse IP sai sempre como o gateway da rede do Docker (por exemplo, `172.19.0.1`): o Docker Desktop recebe a conexão no Windows e abre outra até o container, então o Caddy nunca vê o IP real, e o celular e o computador aparecem iguais na auditoria. A aplicação repassa o IP corretamente, e num servidor Linux, com o Docker comum, o IP real chega sem mudar nada. O bloqueio de login não depende do IP, porque conta os erros por conta. Para o navegador parar de avisar, instale a autoridade no Windows uma vez:

```
docker compose cp https:/data/caddy/pki/authorities/local/root.crt espiada-raiz.crt
```

Depois, abra o arquivo `espiada-raiz.crt`, clique em **Instalar Certificado**, escolha **Máquina Local** e a pasta **Autoridades de Certificação Raiz Confiáveis**, e reabra o navegador.

**Acesso pelo celular.** As portas 80 e 443 do proxy ficam abertas para a rede local (o banco continua só no próprio computador). Com o celular no mesmo Wi-Fi, abra `https://192.168.1.10` (o IP do computador na rede, que aparece no `ipconfig`). Se o roteador trocar esse IP, troque-o também no `https/Caddyfile` e rode `docker compose up -d` de novo. Para o celular não avisar do certificado, mande para ele o mesmo `espiada-raiz.crt` e instale como certificado de autoridade (no Android, em Segurança, Instalar certificado; no iPhone, instale o perfil e depois ative a confiança em Ajustes, Geral, Sobre, Confiança de Certificados). Se não abrir, libere a porta 443 no firewall do Windows para a rede privada. Qualquer aparelho da mesma rede alcança a tela de login, então use só em rede confiável ou troque as senhas padrão. Para voltar a aceitar só o próprio computador, ponha `127.0.0.1:` na frente das portas em `ports` do serviço `https`.

Se as portas 80 ou 443 já estiverem em uso no computador, troque-as em `ports` do serviço `https` no `docker-compose.yml`. Num servidor de verdade, com um domínio, basta trocar `localhost, 127.0.0.1` pelo domínio no `https/Caddyfile` e tirar o `tls internal`: o Caddy pede sozinho um certificado público.

**A LLM.** Sem ela, a predição sai normalmente, só que sem o comentário. O `docker compose up` também sobe o Ollama no container `ollama-espiada`, que baixa o modelo do `.env` (ou o `qwen3:4b`, sem ele) sozinho na primeira subida e o guarda no volume `espiada_modelos`. São cerca de 6 GB baixados uma vez só, e no Docker do Windows uma placa AMD não é aproveitada, então a LLM roda no processador. O container não abre porta no computador: só a aplicação fala com ele, pela rede interna do Docker. Para acompanhar o download do modelo:

```
docker compose logs -f ollama
```

Modelo em nuvem (`gpt-oss:20b-cloud`, opcional): o container precisa estar conectado a uma conta do Ollama com créditos. Rode `docker compose exec ollama ollama signin`, abra o link que aparece e entre com a conta. A chave fica no volume `espiada_modelos` e vale nas próximas subidas. Sem o login a nuvem responde 401, sem créditos 402, e a predição sai sem o comentário.

Quem preferir o [Ollama](https://ollama.com/download) instalado no computador coloca `OLLAMA_URL=http://host.docker.internal:11434` no `.env` e baixa o modelo nele (`ollama pull qwen3:4b`). No Linux, esse Ollama precisa aceitar conexões do Docker (`OLLAMA_HOST=0.0.0.0`).

**Rodar fora do Docker (para desenvolver).** Com Python 3.10+, deixe só o banco no Docker e libere a porta 5000:

```
docker compose stop web
```

```
pip install -r requirements.txt
```

```
python app/Espiada.py
```

Nesse modo, o sistema usa o banco em `127.0.0.1:5432` (ou o endereço da variável `DATABASE_URL`) e o servidor de desenvolvimento do Flask, que recarrega ao salvar o código. Se o banco estiver vazio, rode antes `python scripts/importar.py` e `flask --app app/Espiada.py treinar-modelo`.

## Acesso ao sistema

O importador cria um login padrão de cada perfil:

- Secretaria: `secretaria@simpa.test`, senha `1234` (vê os 4020 alunos no curso)
- Professor: `professor@simpa.test`, senha `1234` (vê os 504 alunos no curso que passaram pelas turmas dele)
- Aluno: `aluno@simpa.test`, senha `1234` (Estudante Sintético 001, matrícula `AES0001`)

Os demais alunos no curso e os docentes também ganham login, com a senha padrão do perfil: `aes0002@simpa.test` a `aes5000@simpa.test`, menos os formados (senha `1234`) e `docente2@simpa.test` a `docente450@simpa.test` (senha `1234`).

Essas senhas existem apenas para facilitar os testes. Outros usuários são cadastrados pelo terminal, com `docker compose exec web flask --app app/Espiada.py criar-usuario fulano@exemplo.com professor "Fulano" --vinculo 2`, pela rota `POST /api/usuarios` ou pela área Config. (só secretaria).

A senha precisa ter 8 ou mais caracteres, com maiúscula, minúscula, número e caractere especial, e fica guardada no banco apenas como hash. Depois de 5 senhas erradas seguidas, o login fica bloqueado por 15 minutos. O bloqueio é da conta, venha a tentativa de qualquer IP ou navegador. Tentativas feitas ao mesmo tempo também entram na conta: o limite soma as erradas já gravadas e as que ainda estão em andamento, e quem passa dele recebe a recusa na hora, sem ficar esperando numa fila (`_reservar()` em `controllers/auth.py`). Antes disso, 30 senhas mandadas no mesmo instante, de 30 IPs diferentes, eram todas conferidas. Agora só 5 são, e `teste_seguranca.py` confere isso. O mesmo vale para o código de verificação, o pedido de código e a troca de senha pelo e-mail.

**Trocar a própria senha.** Em **Config. > Minha conta**, qualquer perfil troca a própria senha: digita a atual e a nova duas vezes (`POST /api/conta/senha`). A atual errada conta no bloqueio do login, a nova segue a regra de senha forte e precisa ser diferente da atual, e a sessão continua aberta. As senhas nunca vão para a auditoria.

**Verificação em duas etapas (MFA) por e-mail.** Vale só para quem tem um **e-mail de verificação**, e é escolha de cada usuário, não da secretaria: em **Config. > Minha conta** (para todos os perfis) a pessoa informa o e-mail, recebe um código nele e só depois de digitar o código a verificação liga (`POST /api/conta/mfa/codigo` e `/api/conta/mfa/confirmar`, tabela `codigo_vinculo`). Para desligar, ela digita a senha atual e confirma um aviso de que a ação diminui a segurança do login (`POST /api/conta/mfa/desligar`). Códigos e senhas errados nesse caminho contam no mesmo bloqueio do login. A secretaria só vê, na lista de usuários, se a verificação está ligada ou desligada. Quem não tem entra só com a senha, como os logins de teste. Com o e-mail cadastrado, a senha certa responde 202 e manda um código de 6 dígitos para esse e-mail. A tela mostra 6 casas animadas (no estilo do Code Slots do React Bits, feitas em JS puro), aceita colar o código e envia sozinha ao completar. O código vale 10 minutos e 5 tentativas, no banco fica só o hash dele (tabela `codigo_mfa`), nunca entra na auditoria, e códigos errados contam para o mesmo bloqueio das senhas erradas. O envio usa SMTP (`SMTP_HOST`, `SMTP_PORTA`, `SMTP_USUARIO`, `SMTP_SENHA` e `SMTP_REMETENTE` no `.env`. No Gmail, uma senha de app). Sem `SMTP_HOST`, o código aparece só no log do servidor (`docker compose logs web`), o que serve apenas para desenvolvimento. O código fica em `app/models/mfa.py`. A sessão fica num cookie assinado e protegido (`HttpOnly`, `SameSite=Strict`). Em uso real, defina a variável de ambiente `SECRET_KEY`. Sem ela, o servidor gera uma chave nova a cada vez que sobe e todo mundo precisa entrar de novo.

**Esqueci minha senha.** O link "Esqueceu o seu usuário ou senha?" da tela de login pede o e-mail de acesso e manda um código de 6 dígitos para o e-mail vinculado à conta (o e-mail de verificação, que cada um liga em Config. > Minha conta). Se a conta não tiver e-mail vinculado, a tela avisa que não há para onde mandar o código e que a pessoa deve procurar a secretaria. Com o código, a pessoa escolhe a senha nova, que precisa seguir a mesma regra de senha forte, e depois entra normalmente com ela. Para um login que não existe a resposta é a mesma de quem recebeu o código (esse aviso, porém, mostra que a conta existe). O código usa o mesmo mecanismo do MFA (`app/models/mfa.py`, tabela `codigo_senha`): vale 10 minutos e 5 tentativas, fica no banco só como hash, nunca entra na auditoria, e códigos errados contam no mesmo bloqueio das senhas erradas. Cada e-mail recebe no máximo 3 códigos a cada 15 minutos. Trocar a senha cancela um código de login que estivesse pendente. Sem SMTP configurado, o código aparece no log do servidor, como o do MFA. As rotas são `POST /api/senha/esqueci` (`{"login"}`) e `POST /api/senha/redefinir` (`{"codigo", "senha"}`), as duas sem login.

## Privacidade e LGPD

O Espiada trata dados acadêmicos e socioeconômicos de alunos, protegidos pela Lei nº 13.709/2018 (LGPD). Por isso o sistema tem a página `/sobre.html`, acessível sem login pelo rodapé de qualquer tela, com as abas Termos de Uso, Privacidade (LGPD), Cookies e Contato.

A política de privacidade descreve os dados coletados, a finalidade, a base legal, as decisões automatizadas (o aluno pode pedir revisão da classificação de risco e saber quais critérios foram usados), o armazenamento e os direitos do titular (artigo 18 da LGPD). Cada perfil recebe só os dados dos alunos que pode ver, e a LLM roda local, sem mandar nada para a nuvem. As estatísticas e os CSV trazem só resultados agregados, sem nome nem matrícula. A análise que usa o perfil socioeconômico é só da secretaria. Para que um agregado não identifique ninguém, grupo com menos de 5 alunos distintos (`GRUPO_MINIMO` em `app/models/estatistica.py`) não aparece em nenhuma tabela, gráfico ou CSV. Se o recorte inteiro tiver menos que isso, a área Estatística avisa e não mostra números. Os dados enviados à LLM ainda **não passaram por tratamento de acordo com a LGPD** (veja [A LLM](#a-llm)).

**Nome e matrícula cifrados.** No banco, o nome e a matrícula de cada aluno ficam cifrados com AES (extensão `pgcrypto` do PostgreSQL) na tabela `alunos_cifrados`. A chave não fica no banco: vem de `CHAVE_DADOS` no `.env` e cada conexão da aplicação a envia. A *view* `alunos` decifra na leitura, então o resto do sistema consulta como antes. Quem copiar o banco ou um backup sem a chave vê só bytes. A matrícula usa uma cifra que permite a busca exata pelo índice (cerca de 1 ms). O nome leva um vetor aleatório por linha, para que dois nomes iguais não fiquem iguais no disco. A busca por parte do nome decifra os nomes na hora, o que nos 5000 alunos continua rápido. **Defina `CHAVE_DADOS` antes da primeira subida:** trocar a chave depois deixa os dados já gravados ilegíveis. Bancos criados antes da cifra são convertidos sozinhos na subida.

## Termos de uso e créditos

A mesma página `/sobre.html` tem as abas Sobre e Equipe, com a ficha técnica do projeto e os autores, e a aba LLM (`/sobre.html#modelo`), que explica sem termos técnicos o que o modelo olha, como calcula a chance, como ela vira nível, as regras que valem acima dele, como ele foi testado, o papel da LLM, o que o sistema faz com o resultado e os limites. Os Termos de Uso deixam claro que o nível de risco é um **apoio à decisão**, não uma conclusão sobre o aluno, e que qualquer ação deve ser avaliada por uma pessoa.

O código e o conteúdo do Espiada pertencem aos autores. Os componentes de terceiros seguem as próprias licenças: a fonte Poppins, sob a SIL Open Font License 1.1 (`app/static/design/OFL-Poppins.txt`), os ícones Lucide, sob a licença ISC (`app/static/design/LICENSE-Lucide.txt`), e o Flask, sob a licença BSD-3-Clause.

## Estrutura do projeto

```
Projeto-Espiada/
├── requirements.txt                 # dependências
├── docker-compose.yml               # sistema inteiro: aplicação, PostgreSQL, proxy HTTPS e Ollama
├── https/Caddyfile                  # configuração do proxy HTTPS (Caddy)
├── Dockerfile                       # imagem da aplicação
├── .dockerignore                    # lista do que pode entrar na imagem
├── .env.example                     # modelo do .env (chaves, senha do banco, LLM e e-mail)
├── design.md                        # regras de design para os devs
├── roadmap.md                       # andamento de cada funcionalidade
├── dados/                           # dataset sintético em CSV e o dicionário das colunas
├── docs/                            # PDFs da documentação exportados do Canva: ATA, Especificação, Arquitetura e Acompanhamento
│   └── marca/                       # logo e símbolo em PNG
├── scripts/                         # ferramentas que rodam à parte do sistema
│   ├── iniciar.py                   # entrada do container: prepara o banco e sobe o servidor
│   ├── importar.py                  # carrega o dataset no banco e cria os logins
│   └── ampliar_dados.py             # amplia o dataset de dados/ para 5000 alunos
├── testes/
│   ├── teste_banco.py               # testes das regras do banco
│   ├── teste_api.py                 # testes das rotas e permissões
│   ├── teste_llm.py                 # testes da LLM com um Ollama simulado
│   ├── teste_modelo.py              # testes do treinamento e da porcentagem de risco
│   ├── teste_estatistica.py         # testes das contas, dos totais, das permissões e do CSV
│   ├── teste_carga.py               # 50 usuários ao mesmo tempo nas telas principais (meta: p95 abaixo de 2 s)
│   └── teste_seguranca.py           # ataques comuns (injeção, sessão forjada, perfil errado...) e cabeçalhos de segurança
└── app/                             # o sistema, em MVC
    ├── Espiada.py                   # ponto de entrada: cria o app, registra os controllers, trata erros
    ├── schema.sql                   # tabelas e regras do banco
    ├── models/                      # M: dados e regras de negócio
    │   ├── banco.py                 # conexão PostgreSQL, transações e erros
    │   ├── usuario.py               # cadastro, autenticação e troca de senha
    │   ├── mfa.py                   # código por e-mail: verificação no login e troca de senha esquecida
    │   ├── academico.py             # cursos, disciplinas, docentes e turmas
    │   ├── alunos.py                # resumo com indicadores, ficha e quem pode ver quem
    │   ├── predicao.py              # regras, regras duras, decisão final, recálculo e histórico
    │   ├── modelo_risco.py          # variáveis do aluno e chance de evasão pelo modelo treinado
    │   ├── treino.py                # treina, testa e aprova o modelo de risco
    │   ├── tendencia.py             # prevê nota e frequência do próximo semestre e mede o acerto num semestre escondido
    │   ├── llm.py                   # cliente do Ollama: prompt fixo e resposta validada
    │   ├── avaliacao.py             # compara o risco previsto com o gabarito (matriz de confusão, F1, AUC, IC 95%)
    │   ├── estatistica.py           # medidas, distribuições, aprovação, evolução, fatores e CSV
    │   ├── inferencia.py            # testes estatísticos (qui-quadrado, Welch, Mann-Whitney, Holm, McNemar)
    │   ├── relatorio.py             # relatórios por curso, turma e aluno
    │   ├── auditoria.py             # registro de cada chamada à API e limite de 10 alterações a cada 3 h
    │   ├── instituicao.py           # dados institucionais mostrados na página Sobre
    │   └── feedback.py              # comentários do aluno
    ├── controllers/                 # C: rotas HTTP
    │   ├── comum.py                 # leitura de JSON e checagem de perfil
    │   ├── auth.py                  # login, verificação por e-mail, troca de senha, logout, sessão, cadastro e comando criar-usuario
    │   ├── auditoria.py             # grava cada chamada, aplica o limite e lista o registro
    │   ├── configuracoes.py         # dados institucionais e perfis de acesso (lista e desativação)
    │   ├── paginas.py               # entrega as telas
    │   ├── academico.py             # cursos, disciplinas, docentes e turmas
    │   ├── alunos.py                # lista, ficha, feedback e predição
    │   ├── predicoes.py             # recálculo em lote, pesos, avisos e comandos recalcular-predicoes e treinar-modelo
    │   ├── estatisticas.py          # rotas de estatística e exportação em CSV
    │   └── relatorios.py            # relatórios em JSON e CSV
    ├── views/                       # V: telas
    │   ├── login.html               # login, código de verificação e troca de senha esquecida
    │   ├── 404.html                 # endereço não encontrado (fora de /api/; a API responde 404 em JSON)
    │   ├── interface.html           # todas as áreas do sistema, com as sub-abas na lista AREAS
    │   └── sobre.html               # sobre, LLM (como o modelo funciona), equipe, termos, privacidade, cookies e contato
    └── static/design/               # design system: tokens, peças esp-*, fonte Poppins, tema escuro e licenças
```

Uma requisição sempre faz o mesmo caminho: a tela chama a API, o controller confere login e perfil, o model consulta ou grava no banco e aplica a regra, o controller devolve JSON e a tela desenha o resultado.

## Fluxo do sistema

### Visão geral

Os dados acadêmicos vêm do dataset sintético, importado por `scripts/importar.py` (ninguém edita nota ou frequência à mão). O servidor guarda tudo no PostgreSQL, calcula a chance de evasão e o nível de risco de cada aluno, pede para a LLM local explicar o resultado e mostra o resultado no painel conforme o perfil de quem entrou.

```mermaid
flowchart LR
    AVA["Dataset sintético (dados/)<br/>notas, frequência, perfil"] -->|importar.py| DB
    subgraph Servidor["Servidor Flask (app/Espiada.py)"]
        API["API /api/..."]
        CALC["Cálculo de risco<br/>modelo treinado + regras duras"]
        API --> CALC
    end
    API <--> DB[("PostgreSQL<br/>docker-compose.yml")]
    CALC <-->|contexto do aluno| LLM["LLM Ollama<br/>(local, qwen3:4b nos testes)"]
    CALC -->|grava predição| DB
    U["Usuário<br/>aluno, professor, secretaria"] -->|login.html| API
    API -->|interface.html| PAINEL["Painel<br/>dashboard, filtros, gráficos"]
    PAINEL --> U
```

### Login e perfis

Cada perfil vê só o que pode.

```mermaid
flowchart TD
    A["Tela de login"] --> B{"E-mail e senha<br/>conferem com o hash?"}
    B -->|não| E["Mensagem de erro"] --> A
    B -->|sim| C{"Perfil do usuário"}
    C -->|aluno| AL["Próprio desempenho<br/>enviar feedback"]
    C -->|professor| PR["Alunos das turmas que leciona<br/>gera predição, vê estatística das próprias turmas,<br/>não altera dados"]
    C -->|secretaria| SE["Visão de todas as turmas<br/>predição, estatística, avaliação,<br/>cadastro de usuários"]
```

### Predição de risco

Roda quando alguém clica em **Gerar predição** (um aluno) e no **recálculo em lote**, que pula quem não mudou desde a última análise da LLM. Enquanto a predição de um aluno é gerada, a tela mostra uma barra de progresso com a etapa (a LLM leva uns 6 s, e cerca de 20 s na primeira vez, quando carrega o modelo na memória, no Windows, ela roda dentro do Docker e aparece no Gerenciador de Tarefas como Vmmem). Cada predição vira uma linha nova em `predicao_ia`, então o histórico do aluno nunca se perde. Os detalhes de cada passo estão em [Como o risco é calculado](#como-o-risco-é-calculado).

```mermaid
flowchart TD
    N["Dados novos, recálculo em lote<br/>ou botão Gerar predição"] --> I["Calcula indicadores<br/>frequência, nota, reprovações"]
    I --> R["Modelo treinado calcula a chance de evasão<br/>(sem modelo: pontuação por regras)"]
    R --> H["Regras duras têm a palavra final"]
    H --> L["LLM escreve o comentário<br/>(sem modelo: pode mover 1 nível)"]
    L -->|Ollama fora ou resposta inválida| R2["Predição sai sem comentário<br/>origem = regras"]
    L --> S
    R2 --> S["Salva predição no histórico<br/>nível e chance de evasão"]
```

## Banco de dados e API

O banco tem 23 tabelas, criadas a partir de `app/schema.sql`. As regras de validação ficam no próprio banco: nota e frequência, por exemplo, só aceitam valores de 0 a 100. As tabelas formam quatro grupos:

- **Estrutura acadêmica:** `cursos`, `periodos_curriculares`, `disciplinas`, `turmas` e `docentes`. A turma liga uma disciplina e um docente num semestre.
- **O aluno:** `alunos_cifrados` (nome e matrícula cifrados, lidos pela *view* `alunos`, em que o `codigo_academico`, como `AES0001`, é a matrícula), `matriculas_curso`, `registros_academicos` (notas e frequência por turma e tentativa), `enderecos_alunos`, `cidades`, `perfis_socioeconomicos`, `tipos_bolsa` e `bolsas_alunos`.
- **Avaliação:** `indicadores_risco` traz um risco já calculado pelo dataset e **não** entra na predição, porque seria copiar a resposta. `desfechos_alunos` diz quem de fato evadiu em 12 meses e serve só para medir se a predição acerta.
- **Do sistema:** `usuario`, `feedback`, `predicao_ia`, o histórico de predições com o nível, a origem (`llm`, `regras` ou `manual`), quem alterou e a justificativa, o modelo e os detalhes do cálculo, `modelo_risco`, as versões do modelo treinado (aprovadas ou não) com os pesos e as métricas, `pesos_regras`, os pesos das regras em uso, `codigo_mfa` e `codigo_senha`, os códigos mandados por e-mail (só o hash) para o login e para a troca de senha, `auditoria`, o registro de cada chamada à API, que também conta o limite de chamadas e as senhas erradas, e `instituicao`, os dados institucionais. A coluna `ativo` de `usuario` diz se o acesso está liberado.

```mermaid
erDiagram
    cursos ||--o{ periodos_curriculares : "tem"
    periodos_curriculares ||--o{ disciplinas : "tem"
    disciplinas ||--o{ turmas : "é dada em"
    docentes ||--o{ turmas : "leciona"
    alunos ||--o{ matriculas_curso : "se matricula"
    cursos ||--o{ matriculas_curso : "recebe"
    matriculas_curso ||--o{ registros_academicos : "tem"
    turmas ||--o{ registros_academicos : "registra"
    alunos ||--|| enderecos_alunos : "mora"
    cidades ||--o{ enderecos_alunos : "fica em"
    alunos ||--o{ perfis_socioeconomicos : "tem"
    alunos ||--o{ bolsas_alunos : "recebe"
    tipos_bolsa ||--o{ bolsas_alunos : "é"
    matriculas_curso ||--o{ indicadores_risco : "tem"
    matriculas_curso ||--o{ desfechos_alunos : "tem"
    matriculas_curso ||--o{ predicao_ia : "recebe"
    modelo_risco |o--o{ predicao_ia : "calcula"
    alunos ||--o{ feedback : "envia"
    alunos |o--o| usuario : "loga como"
    docentes |o--o| usuario : "loga como"
```

Na ponta de cada ligação, `||` quer dizer exatamente um, `o|` zero ou um e `o{` zero ou muitos. Por exemplo, `cursos ||--o{ periodos_curriculares` diz que um curso tem zero ou muitos períodos e cada período pertence a exatamente um curso. As relações de muitos para muitos passam por uma tabela intermediária: alunos e cursos por `matriculas_curso`, alunos e bolsas por `bolsas_alunos`, matrículas e turmas por `registros_academicos`.

A API fica toda em `/api/...`, usa JSON na entrada e na saída e exige login em todas as rotas, menos as do login e da troca de senha por e-mail. Os erros vêm sempre como `{"erro": "..."}`, com o status HTTP correspondente (400 dado inválido, 401 sem login, 403 sem permissão, 404 não encontrado, 409 já existe, 429 login bloqueado ou limite de chamadas, 503 Ollama fora no recálculo). As rotas são:

- **Sessão e usuários:** `POST /api/login`, `POST /api/login/codigo`, `POST /api/senha/esqueci`, `POST /api/senha/redefinir`, `POST /api/logout`, `GET /api/sessao` e `POST /api/usuarios` (só secretaria).
- **Estrutura acadêmica:** `GET /api/cursos`, `/api/disciplinas`, `/api/docentes` e `/api/turmas` (o professor recebe só as próprias turmas).
- **Alunos:** `GET /api/alunos` (lista com indicadores e risco atual), `GET /api/alunos/{matricula}` (ficha com as disciplinas) `POST /api/alunos/{matricula}/feedback` (só o próprio aluno) e `GET` na mesma rota (feedbacks do aluno, para quem pode vê-lo).
- **Predições:** `POST /api/alunos/{matricula}/predicao` gera e grava uma predição, e `GET` na mesma rota devolve o histórico. `POST /api/alunos/{matricula}/predicao/alteracao` com `{"nivel", "justificativa"}` altera o nível manualmente (secretaria ou professor da turma). `POST /api/predicoes/recalcular` e `GET /api/predicoes/recalculo` cuidam do recálculo em lote, e `GET /api/avaliacao` mede o acerto das predições (só secretaria).
- **Estatística:** `GET /api/estatisticas` (tudo da aba, com filtros `periodo`, `semestre`, `disciplina` e `turma`), `/api/estatisticas/opcoes`, `/api/estatisticas/descritiva` e `/api/estatisticas/exportar/{tabela}` para professor e secretaria. `/api/estatisticas/evasao` e `/api/estatisticas/avaliacao` só para a secretaria. A ficha do aluno (`GET /api/alunos/{matricula}`) também traz a previsão de tendência do próximo semestre.

- **Relatórios:** `GET /api/relatorios/curso`, `/api/relatorios/turma?turma=ID` e `/api/relatorios/aluno?matricula=X` devolvem título, resumo, colunas e linhas em JSON. Com `&formato=csv`, baixam o CSV. Curso e turma são de professor e secretaria. O aluno pede só o próprio.
- **Configurações (só secretaria):** `GET` e `PUT /api/config/pesos` (corpo `{regra: peso}`), `GET /api/auditoria` (as 200 chamadas mais recentes, `?login=` filtra por usuário e `?alteracoes=1` deixa só as alterações), `GET` e `PUT /api/config/instituicao` (dados institucionais), `GET /api/usuarios` (`?busca=` e `?perfil=`, até 200 linhas) e `PUT /api/usuarios/{login}/ativo` com `{"ativo": true|false}`. `GET /api/instituicao` é a única rota, além do login, que não pede login: a página Sobre usa.

## Limitações conhecidas

**O que a avaliação mede.** O desfecho do dataset foi sorteado a partir de uma fórmula que usa nota, frequência, reprovações e distância, quase as mesmas variáveis das regras. A AUC mede, portanto, o quanto as regras se aproximam do gerador dos dados (o score do próprio gerador chega a 0,796). Com dados reais, a mesma avaliação mediria o acerto sobre os alunos da instituição, sem mudar o código.

**A tendência ainda não mostrou ganho.** O modelo calcula a tendência de notas e frequência, mas, em validação cruzada, ela não mudou a AUC (diferença de 0,000, IC 95%: -0,003 a 0,003). O dataset tem um único desfecho por aluno, e todas as evasões são de 2027. Com um desfecho por semestre, a mesma validação mediria o efeito dela.

**Regras e cortes.** As regras seguem como reserva e explicação dos fatores, com pesos definidos à mão e revistos em 08/12/2026. Morar a mais de 30 km não tem efeito significativo depois de considerar nota, frequência e reprovações (razão de chances de 1,08, IC 95%: 0,90 a 1,30), por isso o peso dessa regra é 0. Os cortes do modelo (15% e 30%) foram fixados antes do teste e devem ser confirmados com a coordenação, conforme a quantidade de alunos que ela consegue atender.

**A LLM ainda não foi comparada em escala.** Com o modelo treinado em uso, a LLM só escreve o comentário. A comparação LLM x regras (`GET /api/avaliacao`, campo `llm`) considera apenas predições feitas sem modelo, e hoje são poucas, então ainda não se sabe se a LLM melhoraria o acerto.

**Dados da LLM sem tratamento de LGPD.** A LLM foi usada só em testes locais com o `qwen3:4b`. O contexto enviado não leva nome, matrícula nem endereço, e o feedback é mascarado, mas isso não passou por um tratamento de dados de acordo com a lei. Com o modelo em nuvem, o contexto sairia da máquina, e com dados reais isso pediria um contrato de tratamento com o provedor.

**Histórico mínimo provisório.** O corte de 8 registros para permitir risco alto é uma escolha provisória. No dataset, qualquer valor de 6 a 10 pega os mesmos 502 alunos do 1º período.

**Dados que o dataset não tem.** Entrega de atividades não existe no dataset, então não entra no cálculo. Cada período tem cerca de 500 alunos no curso, divididos em seções de turma (A, B, C...) de 35 a 45 alunos, mas o Painel agrupa pelo período atual. Como todos do mesmo período entraram juntos, período e ano de ingresso dão o mesmo agrupamento. Na Estatística, o filtro de período é o período em que o aluno estava em cada semestre.

**Auditoria sem limpeza.** A tabela `auditoria` só cresce: ainda não há prazo de guarda nem limpeza dos registros antigos, que dependem do prazo definido pela instituição.

**Recálculo em memória.** O andamento do recálculo em lote fica na memória do servidor (o limite de chamadas e o bloqueio do login não: eles são contados na tabela `auditoria`). Por isso o container roda um único processo com várias threads. Reiniciar o container zera esse estado, e fora do Docker o modo de desenvolvimento do Flask pode interromper o lote ao recarregar o código.

**Uso local.** No Docker, a aplicação roda no Waitress, sem modo debug, o banco só aceita conexões do próprio computador e o proxy HTTPS aceita também a rede local (para o celular, veja [HTTPS](#https)). O HTTPS usa um certificado local, que o navegador só aceita depois de instalar a autoridade (veja [HTTPS](#https)). As senhas padrão dos logins (e a do banco, se o `.env` não trouxer outra) servem só para o ambiente acadêmico. O Ollama não tem autenticação: se `OLLAMA_URL` apontar para outra máquina, use só em rede confiável, porque os dados viajam sem criptografia.

## Próximos passos

- Confirmar com a coordenação os cortes de 15% e 30% do nível de risco.
- Comparar com o Ollama nos 5000 alunos se a LLM melhora o acerto do modelo. Ajustar o prompt com esse resultado.
- Tratar os dados enviados à LLM de acordo com a LGPD.
- Recalcular automaticamente quando chegarem dados novos.
- Medir o recálculo em lote com a LLM real.

O andamento de cada funcionalidade está em [`roadmap.md`](roadmap.md).
