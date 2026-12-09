-- Banco do SIMPA (PostgreSQL). Roda inteiro a cada subida do app: tudo aqui é IF NOT EXISTS.
-- Parte 1: tabelas do dataset sintético (pasta dados/), com a mesma estrutura dele,
-- mais os CHECK de notas/frequência. Os dados entram só pelo scripts/importar.py, ninguém edita à mão.
-- Parte 2: tabelas do próprio sistema (login, feedback, histórico de predições).

CREATE TABLE IF NOT EXISTS cursos (
  curso_id INTEGER PRIMARY KEY,
  nome TEXT NOT NULL,
  grau TEXT NOT NULL,
  total_periodos INTEGER NOT NULL,
  disciplinas_por_periodo INTEGER NOT NULL,
  modalidade TEXT NOT NULL,
  cidade_sede TEXT NOT NULL,
  uf_sede TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS periodos_curriculares (
  periodo_id INTEGER PRIMARY KEY,
  curso_id INTEGER NOT NULL REFERENCES cursos(curso_id),
  numero_periodo INTEGER NOT NULL,
  quantidade_disciplinas INTEGER NOT NULL,
  carga_horaria_prevista INTEGER NOT NULL,
  UNIQUE (curso_id, numero_periodo)
);

CREATE TABLE IF NOT EXISTS disciplinas (
  disciplina_id INTEGER PRIMARY KEY,
  periodo_id INTEGER NOT NULL REFERENCES periodos_curriculares(periodo_id),
  codigo TEXT NOT NULL,
  nome TEXT NOT NULL,
  carga_horaria INTEGER NOT NULL,
  tipo TEXT NOT NULL,
  indice_dificuldade_sintetico DOUBLE PRECISION NOT NULL,
  UNIQUE (codigo)
);

CREATE TABLE IF NOT EXISTS cidades (
  cidade_id INTEGER PRIMARY KEY,
  nome TEXT NOT NULL,
  uf TEXT NOT NULL,
  distancia_rodoviaria_aprox_km DOUBLE PRECISION NOT NULL,
  UNIQUE (nome, uf)
);

CREATE TABLE IF NOT EXISTS docentes (
  docente_id INTEGER PRIMARY KEY,
  nome_sintetico TEXT NOT NULL,
  titulacao TEXT NOT NULL,
  regime_trabalho TEXT NOT NULL
);

-- Nome e matrícula do aluno ficam cifrados (AES, extensão pgcrypto) na tabela alunos_cifrados. A chave não fica no
-- banco: cada conexão do app manda a dela (espiada.chave, que vem de CHAVE_DADOS no .env). Quem copiar o banco ou um
-- backup sem a chave vê só bytes. O resto do sistema usa a view alunos, que decifra na leitura e cifra na gravação,
-- com as mesmas colunas de antes: codigo_academico (a matrícula, que a API usa nas rotas) e nome_sintetico.
-- A matrícula usa cifra determinística (a mesma matrícula dá sempre os mesmos bytes), para continuar única e buscável.
-- O nome usa um vetor aleatório por linha (IV): dois nomes parecidos não deixam rastro igual no disco.
-- Decifrar os 5000 alunos leva uns 7 ms.
CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public;

CREATE OR REPLACE FUNCTION chave_dados() RETURNS bytea LANGUAGE plpgsql STABLE AS $$
DECLARE chave text := current_setting('espiada.chave', true);
BEGIN
  IF coalesce(chave, '') = '' THEN
    RAISE EXCEPTION 'chave dos dados não informada: a conexão precisa de -c espiada.chave (CHAVE_DADOS no .env)';
  END IF;
  RETURN convert_to(chave, 'UTF8');
END $$;
CREATE OR REPLACE FUNCTION cifrar(texto text) RETURNS bytea LANGUAGE sql STABLE AS
  $$ SELECT public.encrypt(convert_to(texto, 'UTF8'), chave_dados(), 'aes') $$;
-- buscar por várias matrículas de uma vez (= ANY): cifra a lista e usa o índice da coluna cifrada
CREATE OR REPLACE FUNCTION cifrar_varios(textos text[]) RETURNS bytea[] LANGUAGE sql STABLE AS
  $$ SELECT array_agg(cifrar(t)) FROM unnest(textos) t $$;
CREATE OR REPLACE FUNCTION decifrar(dado bytea) RETURNS text LANGUAGE sql STABLE AS
  $$ SELECT convert_from(public.decrypt(dado, chave_dados(), 'aes'), 'UTF8') $$;
-- com IV aleatório: os 16 primeiros bytes guardados são o IV
CREATE OR REPLACE FUNCTION cifrar_com_iv(texto text) RETURNS bytea LANGUAGE sql VOLATILE AS
  $$ SELECT iv || public.encrypt_iv(convert_to(texto, 'UTF8'), chave_dados(), iv, 'aes')
       FROM (SELECT public.gen_random_bytes(16) AS iv) x $$;
CREATE OR REPLACE FUNCTION decifrar_com_iv(dado bytea) RETURNS text LANGUAGE sql STABLE AS
  $$ SELECT convert_from(public.decrypt_iv(substring(dado FROM 17), chave_dados(), substring(dado FOR 16), 'aes'), 'UTF8') $$;

-- bancos criados antes da cifra: a tabela alunos (com nome e matrícula abertos) vira alunos_cifrados, cifrada aqui.
-- As chaves estrangeiras seguem a tabela renomeada.
DO $$
BEGIN
  IF (SELECT relkind FROM pg_class WHERE oid = to_regclass('alunos')) = 'r' THEN
    ALTER TABLE alunos RENAME TO alunos_cifrados;
    ALTER TABLE alunos_cifrados ADD COLUMN codigo_cifrado BYTEA, ADD COLUMN nome_cifrado BYTEA;
    UPDATE alunos_cifrados SET codigo_cifrado = cifrar(codigo_academico), nome_cifrado = cifrar_com_iv(nome_sintetico);
    ALTER TABLE alunos_cifrados DROP COLUMN codigo_academico, DROP COLUMN nome_sintetico;
    ALTER TABLE alunos_cifrados ALTER COLUMN codigo_cifrado SET NOT NULL, ALTER COLUMN nome_cifrado SET NOT NULL,
      ADD UNIQUE (codigo_cifrado);
  END IF;
END $$;

CREATE TABLE IF NOT EXISTS alunos_cifrados (
  aluno_id INTEGER PRIMARY KEY,
  data_nascimento TEXT NOT NULL,
  genero_autodeclarado TEXT NOT NULL,
  origem_dado TEXT NOT NULL,
  codigo_cifrado BYTEA NOT NULL UNIQUE,
  nome_cifrado BYTEA NOT NULL
);

CREATE OR REPLACE VIEW alunos AS
SELECT aluno_id, decifrar(codigo_cifrado) AS codigo_academico, decifrar_com_iv(nome_cifrado) AS nome_sintetico,
       data_nascimento, genero_autodeclarado, origem_dado, codigo_cifrado
  FROM alunos_cifrados;
-- Buscar pela matrícula: use codigo_cifrado = cifrar(%s), que vai direto no índice. Comparar codigo_academico = %s
-- também funciona, mas decifra a tabela inteira a cada busca (uns 6 ms por consulta).

-- gravar na view (o importador usa COPY alunos) grava cifrado na tabela
CREATE OR REPLACE FUNCTION alunos_gravar() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  INSERT INTO alunos_cifrados (aluno_id, data_nascimento, genero_autodeclarado, origem_dado, codigo_cifrado, nome_cifrado)
  VALUES (NEW.aluno_id, NEW.data_nascimento, NEW.genero_autodeclarado, NEW.origem_dado,
          cifrar(NEW.codigo_academico), cifrar_com_iv(NEW.nome_sintetico));
  RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER alunos_gravar INSTEAD OF INSERT ON alunos FOR EACH ROW EXECUTE FUNCTION alunos_gravar();

CREATE TABLE IF NOT EXISTS enderecos_alunos (
  endereco_id INTEGER PRIMARY KEY,
  aluno_id INTEGER NOT NULL REFERENCES alunos_cifrados(aluno_id),
  cidade_id INTEGER NOT NULL REFERENCES cidades(cidade_id),
  logradouro_sintetico TEXT NOT NULL,
  numero_sintetico INTEGER NOT NULL,
  complemento_sintetico TEXT,
  bairro_sintetico TEXT NOT NULL,
  cep_sintetico TEXT NOT NULL,
  tempo_deslocamento_min INTEGER NOT NULL,
  UNIQUE (aluno_id)
);

CREATE TABLE IF NOT EXISTS perfis_socioeconomicos (
  perfil_id INTEGER PRIMARY KEY,
  aluno_id INTEGER NOT NULL REFERENCES alunos_cifrados(aluno_id),
  data_referencia TEXT NOT NULL,
  renda_pessoal_mensal DOUBLE PRECISION NOT NULL,
  renda_familiar_mensal DOUBLE PRECISION NOT NULL,
  pessoas_domicilio INTEGER NOT NULL,
  trabalha INTEGER NOT NULL,
  horas_trabalho_semana INTEGER NOT NULL,
  dependentes INTEGER NOT NULL,
  primeira_geracao_superior INTEGER NOT NULL,
  qualidade_internet TEXT NOT NULL,
  escola_publica_origem INTEGER NOT NULL,
  UNIQUE (aluno_id, data_referencia)
);

CREATE TABLE IF NOT EXISTS tipos_bolsa (
  tipo_bolsa_id INTEGER PRIMARY KEY,
  nome TEXT NOT NULL,
  categoria TEXT NOT NULL,
  percentual DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS bolsas_alunos (
  bolsa_aluno_id INTEGER PRIMARY KEY,
  aluno_id INTEGER NOT NULL REFERENCES alunos_cifrados(aluno_id),
  tipo_bolsa_id INTEGER NOT NULL REFERENCES tipos_bolsa(tipo_bolsa_id),
  data_inicio TEXT NOT NULL,
  data_fim TEXT,
  status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS matriculas_curso (
  matricula_curso_id INTEGER PRIMARY KEY,
  aluno_id INTEGER NOT NULL REFERENCES alunos_cifrados(aluno_id),
  curso_id INTEGER NOT NULL REFERENCES cursos(curso_id),
  data_ingresso TEXT NOT NULL,
  ano_ingresso INTEGER NOT NULL,
  semestre_ingresso INTEGER NOT NULL,
  periodo_atual INTEGER NOT NULL,
  turno TEXT NOT NULL,
  status TEXT NOT NULL,
  forma_ingresso TEXT NOT NULL,
  data_referencia TEXT NOT NULL,
  UNIQUE (aluno_id, curso_id)
);

-- Professor só vê as próprias turmas.
CREATE TABLE IF NOT EXISTS turmas (
  turma_id INTEGER PRIMARY KEY,
  disciplina_id INTEGER NOT NULL REFERENCES disciplinas(disciplina_id),
  docente_id INTEGER NOT NULL REFERENCES docentes(docente_id),
  ano_letivo INTEGER NOT NULL,
  semestre_letivo INTEGER NOT NULL,
  codigo_turma TEXT NOT NULL,
  turno TEXT NOT NULL,
  modalidade TEXT NOT NULL,
  vagas INTEGER NOT NULL,
  carga_horaria INTEGER NOT NULL,
  UNIQUE (codigo_turma)
);

-- Uma linha por aluno, turma e tentativa. Notas e frequência de 0 a 100.
CREATE TABLE IF NOT EXISTS registros_academicos (
  registro_id INTEGER PRIMARY KEY,
  matricula_curso_id INTEGER NOT NULL REFERENCES matriculas_curso(matricula_curso_id),
  turma_id INTEGER NOT NULL REFERENCES turmas(turma_id),
  tentativa INTEGER NOT NULL,
  situacao TEXT NOT NULL,
  nota_n1 DOUBLE PRECISION NOT NULL CHECK (nota_n1 BETWEEN 0 AND 100),
  nota_n2 DOUBLE PRECISION CHECK (nota_n2 BETWEEN 0 AND 100),
  nota_projeto DOUBLE PRECISION CHECK (nota_projeto BETWEEN 0 AND 100),
  nota_parcial DOUBLE PRECISION CHECK (nota_parcial BETWEEN 0 AND 100),
  nota_final DOUBLE PRECISION CHECK (nota_final BETWEEN 0 AND 100),
  frequencia_percentual DOUBLE PRECISION CHECK (frequencia_percentual BETWEEN 0 AND 100),
  faltas_horas INTEGER NOT NULL,
  carga_horaria_cursada INTEGER NOT NULL,
  data_atualizacao TEXT NOT NULL,
  UNIQUE (matricula_curso_id, turma_id, tentativa)
);

-- Risco já calculado pelo dataset. Não usar como entrada da predição (vazamento: é a resposta pronta).
CREATE TABLE IF NOT EXISTS indicadores_risco (
  indicador_id INTEGER PRIMARY KEY,
  matricula_curso_id INTEGER NOT NULL REFERENCES matriculas_curso(matricula_curso_id),
  data_referencia TEXT NOT NULL,
  media_historica DOUBLE PRECISION NOT NULL,
  media_periodo_atual DOUBLE PRECISION NOT NULL,
  frequencia_media DOUBLE PRECISION NOT NULL,
  reprovacoes INTEGER NOT NULL,
  tendencia_nota_por_periodo DOUBLE PRECISION NOT NULL,
  score_risco_percentual DOUBLE PRECISION NOT NULL,
  classificacao_risco TEXT NOT NULL,
  motivos_risco TEXT NOT NULL,
  UNIQUE (matricula_curso_id, data_referencia)
);

-- Gabarito: evasão que de fato aconteceu na janela de 12 meses.
CREATE TABLE IF NOT EXISTS desfechos_alunos (
  desfecho_id INTEGER PRIMARY KEY,
  matricula_curso_id INTEGER NOT NULL REFERENCES matriculas_curso(matricula_curso_id),
  inicio_janela TEXT NOT NULL,
  fim_janela TEXT NOT NULL,
  evasao_observada INTEGER NOT NULL,
  tipo_desfecho TEXT NOT NULL,
  data_evento_ou_censura TEXT NOT NULL,
  UNIQUE (matricula_curso_id, inicio_janela)
);

-- ---------- Parte 2: tabelas do sistema ----------

-- Quem faz login: aluno, professor ou secretaria. Senha só em hash.
CREATE TABLE IF NOT EXISTS usuario (
  login      TEXT PRIMARY KEY,                       -- e-mail
  perfil     TEXT NOT NULL CHECK (perfil IN ('aluno', 'professor', 'secretaria')),
  nome       TEXT NOT NULL,
  senha_hash TEXT NOT NULL,
  aluno_id   INTEGER UNIQUE REFERENCES alunos_cifrados(aluno_id),
  docente_id INTEGER UNIQUE REFERENCES docentes(docente_id),
  CHECK ((perfil = 'aluno') = (aluno_id IS NOT NULL) AND (perfil = 'professor') = (docente_id IS NOT NULL))
);
-- o nome do aluno não fica aberto aqui: vem cifrado da view alunos (o login e a lista de usuários juntam as duas)
UPDATE usuario SET nome = '' WHERE perfil = 'aluno' AND nome <> '';

-- Aluno só comenta sobre o próprio curso ou a instituição.
CREATE TABLE IF NOT EXISTS feedback (
  feedback_id     INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
  aluno_id        INTEGER NOT NULL REFERENCES alunos_cifrados(aluno_id),
  alvo            TEXT NOT NULL CHECK (alvo IN ('curso', 'instituicao')),
  comentarios     TEXT,
  avaliacao_curso INTEGER CHECK (avaliacao_curso BETWEEN 1 AND 5),
  criado_em       TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS')
);

-- Cada treinamento do modelo estatístico (treinar-modelo). Vale o último aprovado, os reprovados ficam como registro.
-- pesos e metricas são JSON. As métricas vêm só dos alunos separados para o teste.
CREATE TABLE IF NOT EXISTS modelo_risco (
  modelo_id  INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
  criado_em  TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'),  -- UTC
  pesos      TEXT NOT NULL,
  metricas   TEXT NOT NULL,
  aprovado   BOOLEAN NOT NULL
);

-- Histórico de predições do sistema: uma linha por cálculo, nunca sobrescreve.
-- Risco em níveis, alteração manual exige quem alterou e justificativa.
-- origem: 'llm' (regras + Ollama) ou 'regras' (LLM fora do ar). entrada_hash: resumo do que a LLM recebeu.
-- se for igual ao da última predição, nada mudou e o recálculo em lote pula o aluno.
CREATE TABLE IF NOT EXISTS predicao_ia (
  predicao_id         INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
  matricula_curso_id  INTEGER NOT NULL REFERENCES matriculas_curso(matricula_curso_id),
  criado_em           TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'),  -- UTC
  nivel_risco         TEXT NOT NULL CHECK (nivel_risco IN ('baixo', 'medio', 'alto')),
  score               INTEGER,
  comentario_predicao TEXT,
  alterada_por        TEXT REFERENCES usuario(login),
  justificativa       TEXT,
  origem              TEXT NOT NULL DEFAULT 'regras' CHECK (origem IN ('regras', 'llm', 'manual')),
  modelo              TEXT,
  entrada_hash        TEXT,
  detalhes            TEXT,  -- JSON: fatores, ajustes das regras duras, nível das regras e nível da LLM
  CHECK (alterada_por IS NULL OR justificativa IS NOT NULL)
);

-- 'manual': nível alterado pela secretaria ou pelo professor da turma, com justificativa (bancos antigos só aceitavam
-- 'regras' e 'llm', refazer a restrição é barato e mantém o schema idempotente)
ALTER TABLE predicao_ia DROP CONSTRAINT IF EXISTS predicao_ia_origem_check;
ALTER TABLE predicao_ia ADD CONSTRAINT predicao_ia_origem_check CHECK (origem IN ('regras', 'llm', 'manual'));
ALTER TABLE predicao_ia DROP CONSTRAINT IF EXISTS predicao_ia_manual_check;
ALTER TABLE predicao_ia ADD CONSTRAINT predicao_ia_manual_check CHECK (origem <> 'manual' OR alterada_por IS NOT NULL);

-- chance de evasão (0 a 1) e versão do modelo estatístico, nulas nas predições feitas sem modelo treinado
ALTER TABLE predicao_ia ADD COLUMN IF NOT EXISTS probabilidade DOUBLE PRECISION CHECK (probabilidade BETWEEN 0 AND 1);
ALTER TABLE predicao_ia ADD COLUMN IF NOT EXISTS modelo_risco_id INTEGER REFERENCES modelo_risco(modelo_id);

-- o histórico cresce a cada recálculo em lote, a última predição de cada aluno é buscada por matrícula
CREATE INDEX IF NOT EXISTS predicao_ia_matricula ON predicao_ia (matricula_curso_id, predicao_id);

-- Pesos das regras de risco, editados pela secretaria na aba Config. Os padrões são os do readme, o nome da regra
-- é o campo de REGRAS em app/models/predicao.py.
CREATE TABLE IF NOT EXISTS pesos_regras (
  regra        TEXT PRIMARY KEY,
  peso         INTEGER NOT NULL CHECK (peso BETWEEN 0 AND 5),
  alterado_por TEXT REFERENCES usuario(login),
  alterado_em  TEXT  -- UTC, AAAA-MM-DD HH:MM:SS
);
INSERT INTO pesos_regras (regra, peso)
VALUES ('freq', 2), ('nota', 2), ('reprovacoes', 2), ('reclamacoes', 1), ('distancia', 0)
ON CONFLICT (regra) DO NOTHING;
-- padrões revistos em 08/12/2026 (ver REGRAS em app/models/predicao.py): muda só o peso que ninguém alterou na tela
UPDATE pesos_regras SET peso = 2 WHERE regra = 'reprovacoes' AND peso = 1 AND alterado_por IS NULL;
UPDATE pesos_regras SET peso = 0 WHERE regra = 'distancia' AND peso = 1 AND alterado_por IS NULL;

-- Avisos de alto risco enviados à coordenação (Telegram). Serve para não repetir o mesmo aluno em 24 h.
CREATE TABLE IF NOT EXISTS notificacoes (
  notificacao_id     INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
  matricula_curso_id INTEGER NOT NULL REFERENCES matriculas_curso(matricula_curso_id),
  canal              TEXT NOT NULL DEFAULT 'telegram',
  enviado_em         TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS')  -- UTC
);
CREATE INDEX IF NOT EXISTS notificacoes_aluno ON notificacoes (matricula_curso_id, enviado_em);

-- Auditoria: cada chamada à API vira uma linha (quem, o quê, quando e com que resultado), inclusive login errado e
-- acesso negado. As linhas de alteração que deram certo também contam o limite de chamadas (app/models/auditoria.py).
-- login sem chave estrangeira: a tentativa com e-mail que não existe também fica registrada.
-- funcao: o endpoint do Flask (ex.: alunos.gerar_predicao). corpo: o JSON enviado numa alteração, sem a senha, com o
-- valor novo que o servidor calculou (ex.: o nível de uma predição gerada).
CREATE TABLE IF NOT EXISTS auditoria (
  auditoria_id INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
  criado_em    TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'),  -- UTC
  login        TEXT,
  perfil       TEXT,
  metodo       TEXT NOT NULL,
  caminho      TEXT NOT NULL,
  funcao       TEXT,
  status       INTEGER NOT NULL,
  ip           TEXT,
  corpo        TEXT
);
-- anterior: o valor que a alteração substituiu (pesos antigos, nível de risco antes da predição ou alteração manual)
ALTER TABLE auditoria ADD COLUMN IF NOT EXISTS anterior TEXT;
CREATE INDEX IF NOT EXISTS auditoria_limite ON auditoria (login, funcao, criado_em);

-- Acesso desativado pela secretaria (área Config.): o usuário não entra mais, e quem estava logado cai na próxima
-- chamada. Nada é apagado.
ALTER TABLE usuario ADD COLUMN IF NOT EXISTS ativo BOOLEAN NOT NULL DEFAULT TRUE;

-- Verificação em duas etapas (models/mfa.py): com e-mail de verificação cadastrado, o login pede também um código
-- mandado para ele. Sem e-mail (NULL), entra só com a senha. Do código fica só o hash.
ALTER TABLE usuario ADD COLUMN IF NOT EXISTS email_mfa TEXT;
CREATE TABLE IF NOT EXISTS codigo_mfa (
  login       TEXT PRIMARY KEY REFERENCES usuario(login) ON DELETE CASCADE,
  codigo_hash TEXT NOT NULL,
  expira_em   TEXT NOT NULL,                    -- UTC, AAAA-MM-DD HH:MM:SS
  tentativas  INTEGER NOT NULL DEFAULT 0
);
-- "Esqueci minha senha": código mandado para o e-mail de verificação (ou o próprio login), mesmo formato do de cima.
CREATE TABLE IF NOT EXISTS codigo_senha (
  login       TEXT PRIMARY KEY REFERENCES usuario(login) ON DELETE CASCADE,
  codigo_hash TEXT NOT NULL,
  expira_em   TEXT NOT NULL,                    -- UTC, AAAA-MM-DD HH:MM:SS
  tentativas  INTEGER NOT NULL DEFAULT 0
);

-- Dados institucionais (área Config.), mostrados na página Sobre. campo é a chave de CAMPOS em
-- app/models/instituicao.py, vazio = ainda não preenchido.
CREATE TABLE IF NOT EXISTS instituicao (
  campo        TEXT PRIMARY KEY,
  valor        TEXT NOT NULL DEFAULT '',
  alterado_por TEXT REFERENCES usuario(login),
  alterado_em  TEXT  -- UTC, AAAA-MM-DD HH:MM:SS
);
INSERT INTO instituicao (campo, valor)
VALUES ('nome', 'UniEVANGÉLICA'), ('cidade', 'Anápolis (GO)'), ('cnpj', ''), ('encarregado', ''),
       ('email_encarregado', ''), ('prazo_guarda', '')
ON CONFLICT (campo) DO NOTHING;
