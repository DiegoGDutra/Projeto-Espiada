# AGENTS.md — Espiada (SIMPA)

Instruções para agentes de IA (Claude Code, Codex, Cursor...) que trabalham neste repositório.
A documentação para pessoas fica no `readme.md`; aqui ficam só comandos, regras e armadilhas.

## O projeto

Sistema web de monitoramento e predição de risco de evasão acadêmica (projeto de faculdade, Grupo 05).
Flask + PostgreSQL, tudo no Docker, MVC, front em HTML/CSS/JS puro, LLM local pelo Ollama (`qwen3:4b`). Opcional em nuvem: `OLLAMA_MODEL=gpt-oss:20b-cloud` no `.env` (Ollama Cloud, pago por token, precisa de `ollama signin` no container). Com ela, o contexto sai da máquina: mantenha `entrada_llm()` e `mascarar()` em dia. Dados 100% sintéticos (5000 alunos).

## Comandos (Windows, na raiz do projeto)

- Sistema inteiro: `docker compose up -d --build` → https://localhost (containers `web-espiada`, `banco-espiada`, `https-espiada` (Caddy) e `ollama-espiada` (LLM, baixa o modelo sozinho na 1ª subida), volumes `espiada_dados`, `espiada_https` e `espiada_modelos`, banco só em 127.0.0.1, proxy 80/443 aberto na rede local para o celular (IP no `https/Caddyfile`); a 5000 da aplicação não fica aberta no computador). A 1ª subida importa e treina sozinha (`scripts/iniciar.py`). Mudou o código? Rode de novo com `--build`.
- Logins padrão (criados pelo importador): `secretaria@simpa.test`, `professor@simpa.test` e `aluno@simpa.test`, todos com a senha `1234`. Ela não passa na regra de senha forte, que vale só para senhas novas.
- Log: `docker compose logs -f web`
- Treinar o modelo de risco de novo: `docker compose exec web flask --app app/Espiada.py treinar-modelo`
- Recálculo em lote: `docker compose exec web flask --app app/Espiada.py recalcular-predicoes` (`--forcar` reanalisa todos)
- Zerar o banco (apaga os dados): `docker compose down -v` e depois `up -d --build`
- Fora do Docker (desenvolvimento): `docker compose stop web`, `.venv\Scripts\python -m pip install -r requirements.txt` e `.venv\Scripts\python app/Espiada.py`

## Testes

```
docker compose exec web python testes/teste_banco.py        # < 1 s
docker compose exec web python testes/teste_api.py          # ~1 min
docker compose exec web python testes/teste_llm.py          # ~1 min
docker compose exec web python testes/teste_modelo.py       # ~15 s
docker compose exec web python testes/teste_estatistica.py  # ~20 s
docker compose exec web python testes/teste_carga.py        # ~1 min: 50 usuários, meta p95 < 2 s (RNF04)
docker compose exec web python testes/teste_seguranca.py    # ataques comuns e cabeçalhos de segurança
```

- Precisam do PostgreSQL no ar; não precisam do Ollama (a LLM é simulada).
- Cada teste usa um esquema próprio (`teste_banco`, `teste_api`, `teste_llm`, `teste_modelo`, `teste_estatistica`), recriado a cada execução. Nunca rode testes no esquema `public`.
- Os testes não usam framework: são scripts com `assert`. Rode todos depois de mexer em models, controllers ou `schema.sql`.

## Estrutura

- `app/` — o sistema (MVC): `Espiada.py` (entrada), `schema.sql`, `models/` (SQL e regras), `controllers/` (rotas), `views/` (HTML), `static/design/` (tokens, peças `esp-*`, fonte, `tema.js`, `olho.js`, `clique.js`)
- `design.md` — regras de design. Leia antes de mexer em qualquer tela
- `scripts/` — `iniciar.py` (entrada do container), `importar.py` (CSV → banco + logins) e `ampliar_dados.py` (gera o dataset de 5000 alunos, semente fixa)
- `testes/` — os testes
- `dados/` — CSVs do dataset e `LEIA-ME.md` com o dicionário

`scripts/` e `testes/` acham os models colocando `app/` no `sys.path` no topo do arquivo; mantenha esse padrão.

## Regras do sistema (não quebrar)

- Nota e frequência só entram pelo importador. Nenhuma rota ou tela escreve nesses campos.
- Cada perfil vê só o que pode: aluno só ele mesmo, professor só alunos das próprias turmas, secretaria todos (`filtro_visiveis` em `app/models/alunos.py`).
- `indicadores_risco` e `desfechos_alunos` nunca são variáveis de entrada da predição (vazamento: são a resposta pronta / o gabarito). O gabarito só é lido em `gabarito()` de `app/models/avaliacao.py`, para medir o acerto e servir de resposta no treino (`app/models/treino.py`).
- Métrica do modelo treinado vem da validação cruzada (`treino.fora_da_dobra()`, 5 partes): cada aluno é previsto por um modelo que não o viu, e a versão guardada aprende com todos. Uma versão só entra em uso se o ganho de AUC for positivo em todo o IC 95%. A avaliação por grupo usa essas mesmas chances (`alunos_previstos_fora()`).
- Tendência (`app/models/tendencia.py`): o último semestre concluído dos alunos de teste é o gabarito e fica escondido até a comparação. O modelo só prevê se errar menos que repetir o semestre anterior em todo o IC 95%. O treino fica em cache no processo (`functools.cache`): mudou nota ou frequência com o servidor no ar, reinicie. O ponto de 2027.1 do gráfico de evolução (`previsao_proximo()`) anda dois passos e é provado com dois semestres escondidos (`avaliar_dois_passos()`). Só para a secretaria, sem filtro ou com o de período.
- Estatística: grupo com menos de `GRUPO_MINIMO` (5) alunos distintos não aparece em nada (LGPD); toda consulta nova de agregado precisa do mesmo corte. Professor só agrega registros das próprias turmas; fatores e comparações (usam desfecho e perfil socioeconômico) são só da secretaria. Avaliação por grupo usa a chance de cada aluno na validação cruzada (de um modelo que não o viu).
- O aluno vê o próprio nível de risco, mas não a porcentagem (`_com_risco` em `app/controllers/alunos.py`), nem pelo comentário: a LLM recebe só o nível, nunca a chance de evasão, e `historico_do_aluno()` esconde os comentários feitos quando ela recebia.
- A LLM não recebe nome, matrícula, endereço nem outro identificador; o contexto é montado em `entrada_llm()`. O comentário livre do feedback passa por `mascarar()` antes (e-mail, link, código de matrícula, números com 8+ dígitos e o nome do próprio aluno viram marcadores). Texto livre novo que for para a LLM passa pela mesma função.
- Nome e matrícula do aluno ficam cifrados (pgcrypto) em `alunos_cifrados`; a *view* `alunos` decifra com a chave que cada conexão manda (`CHAVE_DADOS`, em `banco.py`). Grave pela view (o trigger cifra). Busca por matrícula: `codigo_cifrado = cifrar(%s)` (usa o índice); `codigo_academico = %s` decifra a tabela toda. Trocar `CHAVE_DADOS` com dados gravados os deixa ilegíveis.
- Regras duras valem acima do modelo e da LLM: frequência < 75% força "alto"; menos de 8 registros limita a "médio". Com modelo treinado, a LLM só comenta; sem ele, só se afasta 1 nível das regras.
- Predições nunca são sobrescritas: cada cálculo é uma linha nova em `predicao_ia`.
- Alteração manual (`predicao.alterar`): linha nova com `origem = 'manual'`, justificativa obrigatória, só secretaria ou professor da turma. Vale até a próxima predição pedida na ficha; o recálculo em lote nunca a substitui; as regras duras continuam acima dela. O aluno não recebe `alterada_por`.
- Pesos das regras ficam em `pesos_regras` (0 a 5), com cache em `predicao.pesos()` que zera ao salvar. Cortes de nível e regras duras são fixos. Peso 0 desliga a regra e a tira de `fatores` (explicação e contexto da LLM). Os padrões (reprovação 2, distância 0) foram revistos em 08/12/2026: mudar um padrão pede também o `UPDATE` do `schema.sql` só nas linhas com `alterado_por IS NULL`.
- Avisos pelo Telegram foram retirados (09/12/2026, decisão do grupo): não há envio de mensagem para fora do sistema. Não recoloque sem combinar.
- Auditoria e limite (`app/models/auditoria.py`, `app/controllers/auditoria.py`): toda chamada a `/api/` vira uma linha em `auditoria` (menos a consulta do andamento do recálculo); a senha nunca é gravada. Rota que altera algo chama `registrar_mudanca(anterior, novo)` (`controllers/comum.py`) para a auditoria guardar o valor de antes. O limite (10 alterações pela mesma função a cada 3 h, por usuário) é contado nessas linhas: só POST/PUT/PATCH/DELETE que deram certo; login e logout ficam fora. Teste que faz mais de 10 alterações pela mesma função com o mesmo usuário recebe 429.
- Bloqueio do login (`controllers/auth.py`): 5 erros em 15 min por conta, de qualquer IP. `_reservar()` soma os erros gravados na auditoria e as tentativas em andamento (contador em memória, devolvido no `teardown` depois de a auditoria gravar), e passa do limite responde 429 na hora, sem esperar em fila. Rota nova que confere senha ou código chama `_reservar()`. Teste de carga usa uma conta por usuário simulado: muitas tentativas simultâneas na mesma conta recebem 429.
- Minha conta (`/api/conta/*`, em `controllers/auth.py`): todo perfil troca a própria senha (`POST /api/conta/senha`, confere a atual) e cuida do próprio MFA. Senha ou código errado ali responde 401 sem derrubar a sessão: a `api()` da tela só volta ao login se `/api/sessao` também der 401. Campos de senha novos entram em `OCULTOS`.
- MFA por e-mail (`app/models/mfa.py`): só para quem tem `usuario.email_mfa`, que cada usuário liga e desliga sozinho em Config. > Minha conta (`/api/conta/mfa*`, em `controllers/auth.py`): ligar confirma o e-mail com código (`finalidade="vincular"`, tabela `codigo_vinculo`, e-mail pendente na sessão), desligar pede a senha. A secretaria não define o MFA de ninguém; sem ele, login só com senha (os testes dependem disso). A senha certa com MFA responde 202 e a sessão só abre em `POST /api/login/codigo`. O código nunca vai para log de auditoria (`OCULTOS`) nem para o banco em texto (só hash), e códigos errados contam no mesmo bloqueio das senhas. Teste que liga o MFA usa o mesmo caminho do usuário (`liga_mfa()` em `teste_api.py`). Teste que passa pelo MFA simula o envio trocando `mfa.enviar(destino, codigo, finalidade)`.
- Esqueci minha senha (`POST /api/senha/esqueci` e `/api/senha/redefinir`, em `controllers/auth.py`): usa o mesmo `mfa.py` com `finalidade="senha"` (tabela `codigo_senha`). O código vai só para `email_mfa`; conta ativa sem ele recebe 400 pedindo para vincular um e-mail (decisão do grupo: revela que a conta existe). Login inexistente ou desativado recebe a mesma resposta de quem recebeu o código, e os erros do código são os mesmos. No máximo 3 pedidos por e-mail a cada 15 min, códigos errados contam no bloqueio do login, e trocar a senha não abre a sessão.
- Acesso desativado (`usuario.ativo`): o login recusa (403, só depois da senha certa) e `exige_login` derruba a sessão na próxima chamada. Ninguém desativa a si mesmo. `GET /api/instituicao`, o login e a troca de senha por e-mail são abertos sem login (lista `ABERTAS` em `controllers/auth.py`); não ponha nela nada que não possa ser público.
- Relatórios (`app/models/relatorio.py`): professor só as próprias turmas e alunos; aluno só o próprio, sem a porcentagem.
- Mudou o `PROMPT` em `app/models/llm.py`? Incremente `PROMPT_VERSAO`. O comentário da LLM passa por `_limpar()` antes de gravar (sem ponto e vírgula, travessão nem seta).

## Convenções de código

- Nomes, comentários, mensagens de erro e commits em português.
- SQL só em `app/models/`. Controllers conferem login/perfil, chamam o model e devolvem JSON.
- Use `consultar()` e `transacao()` de `app/models/banco.py` (passam pelo pool de conexões). Parâmetros com `%s`, nunca f-string com valor vindo de fora.
- Não escreva `%` literal em SQL com parâmetros (use `starts_with()` em vez de `LIKE 'x%'`).
- Valores numéricos com `round(...::numeric, 1)::float`: `numeric` vira `Decimal` e o Flask devolveria string no JSON.
- `criado_em` é TEXT `AAAA-MM-DD HH:MM:SS` em UTC; a tela depende desse formato.
- Erro de regra de negócio vira `ErroModelo(status, mensagem)`; o app traduz para `{"erro": ...}`.
- Prefira o mais simples: sem dependência nova para o que poucas linhas resolvem; front sem framework (gráficos em SVG/CSS à mão).
- Texto que as pessoas leem (telas, mensagens de erro, `readme.md`, `roadmap.md`, `design.md`, `LEIA-ME.md`, `sobre.html`) vai sem ponto e vírgula, travessão e setas. Valor que falta é "n/d". Não escreva que falta validar ou testar com dados reais: o projeto usa só dados sintéticos (pode explicar como funcionaria com dados reais).
- Telas: siga o `design.md`. Nada de cor, raio ou fonte solta no CSS; use os tokens de `app/static/design/tokens/`. Áreas e sub-abas saem da lista `AREAS` da `interface.html`.
- Toda tabela nova ou coluna nova vai em `app/schema.sql` com `IF NOT EXISTS` (o schema roda a cada subida do app).

## Armadilhas conhecidas

- No Docker Desktop (Windows), a auditoria grava sempre o gateway da rede do Docker (ex.: `172.19.0.1`) como IP: o Docker Desktop troca a origem antes do Caddy. A cadeia Caddy, `X-Forwarded-For` e Waitress está certa (sem ela, apareceria o IP do container do Caddy). Num Linux com Docker Engine, o IP real chega. Não crie regra que dependa do IP de quem acessa.
- No Docker, `HTTPS=1`: o cookie de sessão é `Secure` e o Waitress confia no `X-Forwarded-For` do proxy (`scripts/iniciar.py`). Os testes usam o cliente do Flask por HTTP e desligam `SESSION_COOKIE_SECURE`; teste novo com `test_client()` precisa da mesma linha.
- Rodando `app/Espiada.py` direto (sem `HTTPS`), ele atende http://127.0.0.1:5000. Pare o container antes (`docker compose stop web`).
- Desempenho: as conexões vão com `jit=off` (o JIT do PostgreSQL gastava 2/3 do tempo da lista de alunos). Ficam em memória por processo, porque nota e frequência só mudam pelo importador: as variáveis e as chances do modelo (`modelo_risco`), as medidas da estatística (`estatistica._medidas`), a lista de alunos por escopo (`alunos.listar`, limpa quando chega feedback) e o treino da tendência. `iniciar.esquentar()` calcula o que é comum antes do primeiro usuário. Mudou nota com o servidor no ar? Reinicie. Consulta nova de lista de alunos que dependa de dado que muda no dia a dia precisa limpar `alunos.limpar_cache()`.
- O app roda em um único processo com várias threads, porque o andamento do recálculo fica em memória (o bloqueio de login e o limite de chamadas já são contados na tabela `auditoria`). Não aumente o número de processos sem mover esse estado para o banco.
- Dentro do Docker, o banco é `banco:5432` e o Ollama é `ollama:11434` (o do computador, `host.docker.internal:11434`, via `OLLAMA_URL` no `.env`). Fora dele, o banco é `127.0.0.1:5432`.
- `.dockerignore` é uma lista do que pode entrar na imagem: pasta nova precisa ser liberada nele e copiada no `Dockerfile`.
- Use `127.0.0.1`, não `localhost`, no endereço do banco: `localhost` tenta IPv6 primeiro e trava 8 s com o Docker.
- O importador se recusa a importar num banco que já tem alunos (de propósito). Para reimportar, zere o banco.
- Abrir conexão no PostgreSQL custa ~25 ms; por isso existe o pool. Não use `conectar()` em código chamado por aluno.
- `scripts/ampliar_dados.py` reescreve os CSVs de `dados/` (mantém os 120 alunos originais). Depois dele, é preciso zerar e reimportar.

## Ao terminar uma mudança

- Atualize junto o que ela afeta: `readme.md` (uso e arquitetura), `roadmap.md` (andamento em %), `design.md` (se mexer nas telas), `dados/LEIA-ME.md` (se mexer no dataset) e `app/views/sobre.html` (ficha técnica).
- Não commite `.env`, dumps do banco (`*.sql` de backup) nem os `.pptx`/`.docx` da apresentação (estes já estão no `.gitignore`).
