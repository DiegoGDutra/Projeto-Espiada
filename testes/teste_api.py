"""Importa o dataset num banco temporário e confere as rotas, o formato JSON e as permissões de cada perfil.
A LLM é simulada (nunca chama um Ollama de verdade): o teste vale com ou sem Ollama instalado.
Rodar:  python testes/teste_api.py"""
import os
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "scripts")]  # o sistema fica em app/ e o importador em scripts/

import Espiada
from importar import LOGINS_PADRAO, importar
from models import avaliacao, banco, llm, notificacao, usuario
from models.banco import ErroModelo
from models.predicao import calcular_risco

banco.usar_esquema_de_teste("teste_api")  # esquema próprio, recriado vazio: não mexe nos dados de verdade
qtd = importar()
assert (qtd["alunos"], qtd["registros_academicos"], qtd["turmas"], qtd["usuario"]) == (5000, 121310, 2902, 5451), qtd
api = Espiada.app.test_client()


def llm_fora(contexto=None):
    raise ErroModelo(503, "Ollama indisponível (simulado no teste)")


llm.avaliar = llm_fora  # por padrão a LLM está fora do ar: a predição sai só com as regras
llm.verificar = llm_fora
SENHA = "Teste#123"
SENHAS = {login: senha for login, _, senha, _ in LOGINS_PADRAO}


def chama(metodo, url, json=None, status=200):
    r = api.open(url, method=metodo, json=json)
    assert r.status_code == status, f"{metodo} {url}: esperava {status}, veio {r.status_code} {r.get_json()}"
    return r.get_json()


def entra(login, senha=None, status=200):
    senha = senha or SENHAS.get(login.lower(), SENHA)
    return chama("POST", "/api/login", {"login": login, "senha": senha}, status)


# ---------- login e cadastro ----------
chama("GET", "/api/alunos", status=401)  # sem login, nada da API abre
assert api.get("/interface.html").status_code == 302
entra("secretaria@simpa.test", "errada", 401)
assert entra("SECRETARIA@simpa.test")["perfil"] == "secretaria"  # login padrão; e-mail sem diferença de maiúscula
assert api.get("/interface.html").status_code == 200
for senha in ["Cur#1a", "SemEspecial1", "SEMMINUSC#1", "semmaiusc#1", "SemNumero#"]:
    chama("POST", "/api/usuarios", {"login": "x@simpa.test", "perfil": "aluno", "nome": "X", "senha": senha,
                                    "vinculo": "AES0001"}, 400)
chama("POST", "/api/usuarios", {"login": "nao-email", "perfil": "secretaria", "nome": "X", "senha": SENHA}, 400)
chama("POST", "/api/usuarios", {"login": "x@simpa.test", "perfil": "aluno", "nome": "X", "senha": SENHA,
                                "vinculo": "XYZ"}, 400)
chama("POST", "/api/usuarios", {"login": "x@simpa.test", "perfil": "admin", "nome": "X", "senha": SENHA}, 400)
chama("POST", "/api/usuarios", {"login": "ana@simpa.test", "perfil": "secretaria", "nome": "Ana", "senha": SENHA}, 201)
chama("POST", "/api/usuarios", {"login": "ada@simpa.test", "perfil": "professor", "nome": "Ada", "senha": SENHA,
                                "vinculo": 2}, 409)  # todo docente já tem login (docente2@simpa.test)
# o importador dá login a todo aluno e docente, com a senha padrão do perfil
assert usuario.autenticar("aes0002@simpa.test", SENHAS["aluno@simpa.test"])["aluno_id"] == 2
assert usuario.autenticar("docente450@simpa.test", SENHAS["professor@simpa.test"])["docente_id"] == 450
assert "já existe" in chama("POST", "/api/usuarios", {"login": "ana@simpa.test", "perfil": "secretaria", "nome": "X", "senha": SENHA}, 409)["erro"]
chama("POST", "/api/usuarios", {"login": "y@simpa.test", "perfil": "aluno", "nome": "Y", "senha": SENHA,
                                "vinculo": "AES0001"}, 409)  # AES0001 já tem login (o padrão)
assert "Teste" not in str(banco.consultar("SELECT senha_hash FROM usuario"))  # só hash

# ---------- secretaria vê tudo ----------
assert chama("GET", "/api/cursos")[0]["nome"] == "Engenharia de Software"
assert len(chama("GET", "/api/disciplinas")) == 40 and len(chama("GET", "/api/docentes")) == 450
alunos = chama("GET", "/api/alunos")
assert len(alunos) == 5000 and {a["risco"] for a in alunos} <= {"baixo", "medio", "alto"}
a = chama("GET", "/api/alunos/AES0001")
assert a["matricula"] == "AES0001" and a["curso"] == "Engenharia de Software" and a["reclamacoes"] == 0, a
assert a["disciplinas"] and all(0 <= d["nota_n1"] <= 100 for d in a["disciplinas"])
p = chama("POST", "/api/alunos/AES0001/predicao", status=201)  # LLM fora: sai só com as regras, com aviso
ficha = chama("GET", "/api/alunos/AES0001")
regras = calcular_risco(ficha)
assert p["matricula"] == "AES0001" and p["origem"] == "regras" and "Ollama" in p["aviso"] and p["comentario"] is None, p
assert (p["risco"], p["score"], p["fatores"]) == (regras["risco"], regras["score"], regras["fatores"]), p
hist = chama("GET", "/api/alunos/AES0001/predicao")
assert hist[0]["risco"] == p["risco"] and hist[0]["origem"] == "regras" and "entrada_hash" not in hist[0], hist
assert ficha["risco_origem"] == "regras" and ficha["registros"] > 0
llm.avaliar = lambda contexto: {"nivel": "alto", "comentario": "Teste da LLM.", "modelo": "fake"}  # LLM no ar
p2 = chama("POST", "/api/alunos/AES0001/predicao", status=201)
assert p2["origem"] == "llm" and p2["comentario"] == "Teste da LLM." and "aviso" not in p2, p2
assert p2["nivel_llm"] == "alto" and p2["risco"] == "medio", p2  # AES0001 é "baixo" pelas regras: a LLM sobe só um nível
assert chama("GET", "/api/alunos/AES0001/predicao")[0]["comentario_predicao"] == "Teste da LLM."
assert chama("GET", "/api/alunos/AES0001")["risco_origem"] == "llm"
llm.avaliar = llm_fora
chama("POST", "/api/alunos/AES0001/feedback", {"alvo": "curso"}, 403)  # feedback é do aluno
assert "erro" in chama("GET", "/api/alunos/XYZ", status=404)
chama("GET", "/api/inexistente", status=404)
chama("PUT", "/api/alunos/AES0001/desempenho", {"nota_n1": 100}, 404)  # nota não tem rota de escrita

# ---------- avisos de alto risco: Telegram simulado; sem token, nada sai; falha no envio não marca o aluno ----------
assert notificacao.avisar_altos(["AES0001"]) == 0 and not chama("GET", "/api/config/notificacoes")["configurada"]
chama("POST", "/api/config/notificacoes/teste", status=400)
os.environ.update(TELEGRAM_TOKEN="falso", TELEGRAM_CHAT_ID="1")


def telegram_fora(texto):
    raise OSError("rede fora (simulado)")


notificacao.enviar = telegram_fora
assert notificacao.avisar_altos(["AES0001"]) == 0  # falhou: não grava, para avisar na próxima
chama("POST", "/api/config/notificacoes/teste", status=502)
enviadas = []
notificacao.enviar = enviadas.append
chama("POST", "/api/config/notificacoes/teste")
assert len(enviadas) == 1 and chama("GET", "/api/config/notificacoes") == {"configurada": True, "avisados_24h": 0}
enviadas.clear()

# ---------- alteração manual: justificativa obrigatória, regras duras valem acima dela ----------
livre = next(x["matricula"] for x in alunos  # aluno que as regras duras deixam em qualquer nível
             if x["matricula"] != "AES0001" and x["registros"] >= 8 and (x["freq"] or 100) >= 75)
url = f"/api/alunos/{livre}/predicao/alteracao"
chama("POST", url, {"nivel": "alto"}, 400)
chama("POST", url, {"nivel": "altissimo", "justificativa": "x"}, 400)
chama("POST", url, {"nivel": "alto", "justificativa": "   "}, 400)
chama("POST", url, {"nivel": "alto", "justificativa": "x" * 1001}, 400)
m = chama("POST", url, {"nivel": "alto", "justificativa": "Conversa com a coordenação"}, 201)
assert m["origem"] == "manual" and m["risco"] == "alto" and m["alterada_por"].lower() == "secretaria@simpa.test", m
f = chama("GET", f"/api/alunos/{livre}")
assert (f["risco"], f["risco_origem"], f["probabilidade"]) == ("alto", "manual", None), f
assert len(enviadas) == 1 and livre in enviadas[0] and "Estudante" not in enviadas[0]  # avisou, sem o nome
chama("POST", url, {"nivel": "alto", "justificativa": "De novo"}, 201)
assert len(enviadas) == 1  # o mesmo aluno não é avisado de novo em 24 h
h = chama("GET", f"/api/alunos/{livre}/predicao")[0]
assert h["origem"] == "manual" and h["justificativa"] == "De novo" and h["alterada_por"], h
faltoso = next(x["matricula"] for x in alunos if x["freq"] is not None and x["freq"] < 75 and x["registros"] >= 8)
assert "Frequência" in chama("POST", f"/api/alunos/{faltoso}/predicao/alteracao",
                             {"nivel": "baixo", "justificativa": "teste"}, 400)["erro"]
chama("POST", "/api/alunos/XYZ/predicao/alteracao", {"nivel": "baixo", "justificativa": "teste"}, 404)

# ---------- pesos das regras: só a secretaria muda; valem na hora para o cálculo por regras ----------
pesos = chama("GET", "/api/config/pesos")
assert {p["regra"]: p["peso"] for p in pesos} == {"freq": 2, "nota": 2, "reprovacoes": 1, "reclamacoes": 1,
                                                  "distancia": 1} and all(p["peso"] == p["padrao"] for p in pesos)
for corpo in ({"chute": 1}, {"nota": 6}, {"nota": -1}, {"nota": "2"}, {"nota": True}, {"nota": 1.5}, {}):
    chama("PUT", "/api/config/pesos", corpo, 400)
ruim = {"freq": 50, "nota": 40, "reprovacoes": 2, "reclamacoes": 1, "distancia": 80, "registros": 25}
assert calcular_risco(ruim)["score"] == 7
novos = chama("PUT", "/api/config/pesos", {"distancia": 0, "nota": 4})
assert {p["regra"]: p["peso"] for p in novos}["distancia"] == 0 and novos[-1]["alterado_por"]
assert calcular_risco(ruim)["score"] == 2 + 4 + 1 + 1 + 0  # o cache dos pesos zera ao salvar
chama("PUT", "/api/config/pesos", {"distancia": 1, "nota": 2})  # volta ao padrão: o resto do teste conta com ele
assert calcular_risco(ruim)["score"] == 7

# ---------- relatórios: curso, turma e aluno, em JSON e CSV ----------
rel = chama("GET", "/api/relatorios/curso")
assert len(rel["linhas"]) == 5000 and dict(rel["resumo"])["Alunos"] == 5000, rel["resumo"]
assert sum(v for k, v in rel["resumo"] if k.startswith("Risco")) == 5000
assert {l["risco"] for l in rel["linhas"]} <= {"baixo", "médio", "alto"}
csv = api.get("/api/relatorios/curso?formato=csv")
texto = csv.get_data(as_text=True)
assert csv.status_code == 200 and "attachment" in csv.headers["Content-Disposition"] and texto.startswith("\ufeffAlunos;5000")
assert texto.count("\r\n") == 5000 + 1 + len(rel["resumo"]) + 1  # resumo, linha em branco, cabeçalho e alunos
turma_1 = banco.consultar("""SELECT min(turma_id) AS id FROM turmas t WHERE docente_id = 1  -- uma turma com alunos
                               AND EXISTS (SELECT 1 FROM registros_academicos r WHERE r.turma_id = t.turma_id)""")[0]["id"]
turma_outro = banco.consultar("SELECT min(turma_id) AS id FROM turmas WHERE docente_id <> 1")[0]["id"]
rel = chama("GET", f"/api/relatorios/turma?turma={turma_1}")
n = banco.consultar("SELECT count(*) AS n FROM registros_academicos WHERE turma_id = %s", turma_1)[0]["n"]
assert len(rel["linhas"]) == n > 0 and "Docente" in dict(rel["resumo"]), rel
rel = chama("GET", "/api/relatorios/aluno?matricula=AES0001")
assert len(rel["linhas"]) == len(chama("GET", "/api/alunos/AES0001")["disciplinas"]) and rel["titulo"].startswith("Relatório")
assert api.get("/api/relatorios/aluno?matricula=AES0001&formato=csv").status_code == 200
chama("GET", "/api/relatorios/turma?turma=abc", status=400)
chama("GET", "/api/relatorios/turma", status=400)
chama("GET", "/api/relatorios/turma?turma=999999", status=404)
chama("GET", "/api/relatorios/aluno?matricula=XYZ", status=404)
chama("GET", "/api/relatorios/xyz", status=404)

# ---------- recálculo em lote: só a secretaria; sem Ollama dá 503; com Ollama roda em segundo plano ----------
chama("POST", "/api/predicoes/recalcular", status=503)  # LLM fora do ar: avisa na hora e nem começa


def recalcula():
    chama("POST", "/api/predicoes/recalcular", status=202)
    for _ in range(1500):  # 5000 alunos: um lote leva perto de 1 minuto
        estado = chama("GET", "/api/predicoes/recalculo")
        if estado["estado"] != "rodando":
            return estado
        time.sleep(0.2)
    raise AssertionError("o recálculo não terminou")


llm.verificar = lambda: None
llm.avaliar = lambda contexto: {"nivel": "medio", "comentario": "Teste em lote.", "modelo": "fake"}
estado = recalcula()
# o AES0001 já tinha uma análise da LLM com a mesma entrada, e o lote não substitui a alteração manual: 2 pulados
# os altos do lote saem num aviso só no fim (em mensagens de até 100 alunos), sem o aluno já avisado
assert estado["avisados"] > 0 and len(enviadas) == 1 + -(-estado["avisados"] // notificacao.POR_MENSAGEM), estado
assert sum(m.count("\n• ") + m.startswith("• ") for m in enviadas[1:]) == estado["avisados"]
assert chama("GET", "/api/config/notificacoes")["avisados_24h"] == estado["avisados"] + 1
assert estado["estado"] == "concluido" and (estado["total"], estado["feitos"], estado["puladas"]) == (5000, 4998, 2), estado
estado = recalcula()  # nada mudou desde a rodada anterior: todos pulados, nenhuma chamada nova à LLM
assert (estado["feitos"], estado["puladas"], estado["falhas"]) == (0, 5000, 0), estado
assert estado["avisados"] == 0  # ninguém é avisado de novo em 24 h
assert {x["risco_origem"] for x in chama("GET", "/api/alunos")} == {"llm", "manual"}  # as telas mostram a da LLM
llm.avaliar = llm_fora  # LLM cai no meio do lote: 3 falhas seguidas interrompem
estado = chama("POST", "/api/predicoes/recalcular?forcar=1", status=202)
for _ in range(150):
    estado = chama("GET", "/api/predicoes/recalculo")
    if estado["estado"] != "rodando":
        break
    time.sleep(0.2)
assert estado["estado"] == "erro" and estado["falhas"] == 3 and "interrompido" in estado["erro"], estado
llm.verificar = llm_fora
assert chama("GET", f"/api/alunos/{livre}")["risco_origem"] == "manual"  # nem o lote forçado a substitui
chama("POST", f"/api/alunos/{livre}/predicao", status=201)  # uma predição pedida na ficha, sim
assert chama("GET", f"/api/alunos/{livre}")["risco_origem"] != "manual"

# ---------- avaliação do modelo: métricas com números conhecidos e a rota com o dataset inteiro ----------
assert avaliacao.metricas([True, True, False, False], [True, False, True, False]) == {
    "vp": 1, "fp": 1, "fn": 1, "vn": 1, "acuracia": 0.5, "precisao": 0.5, "revocacao": 0.5, "especificidade": 0.5,
    "f1": 0.5}
assert avaliacao.metricas([False, False], [True, False])["precisao"] is None  # ninguém apontado: precisão indefinida
assert avaliacao.auc([2, 1, 0], [True, False, False]) == 1.0  # separa perfeitamente
assert avaliacao.auc([1, 1], [True, False]) == 0.5 and avaliacao.auc([0, 2], [True, False]) == 0.0  # empate e invertido
assert avaliacao.auc([1, 2], [True, True]) is None  # sem quem não evadiu, não há o que comparar
assert avaliacao.ic_proporcao(10, 100) == [0.055, 0.174] and avaliacao.ic_proporcao(0, 0) is None  # Wilson, valor conhecido
assert avaliacao.ic_proporcao(0, 20)[0] == 0 and avaliacao.ic_proporcao(20, 20)[1] == 1  # nunca sai de 0 a 1
assert avaliacao.ic_auc([3, 1, 2, 0], [True, True, False, False]) == [0.057, 1.0]  # DeLong feito à mão: 0,75 ± 0,693
assert avaliacao.ic_auc([2, 1, 0], [True, False, False]) is None  # só 1 aluno que evadiu: sem variância para estimar
av = chama("GET", "/api/avaliacao")
assert (av["alunos"], av["evasoes"]) == (5000, 640) and av["acuracia_chute"] == 0.872, av
regras = av["regras"]
niveis = [calcular_risco(a)["risco"] for a in chama("GET", "/api/alunos")]  # as regras, calculadas por fora
assert {n: d["alunos"] for n, d in regras["por_nivel"].items()} == {n: niveis.count(n) for n in ("baixo", "medio", "alto")}
assert sum(d["evasoes"] for d in regras["por_nivel"].values()) == 640
for m in regras["cortes"].values():
    assert m["vp"] + m["fp"] + m["fn"] + m["vn"] == 5000 and m["vp"] + m["fn"] == 640, m
assert regras["cortes"]["medio_ou_alto"]["revocacao"] >= regras["cortes"]["alto"]["revocacao"]  # corte frouxo pega mais
assert 0.5 < regras["auc"] <= 1 and regras["roc"][0] == {"fpr": 0.0, "tpr": 0.0, "corte": None}
assert (regras["roc"][-1]["fpr"], regras["roc"][-1]["tpr"]) == (1.0, 1.0)
assert regras["auc_ic"][0] < regras["auc"] < regras["auc_ic"][1]
assert regras["auc_nivel_ic"][0] < regras["auc_nivel"] < regras["auc_nivel_ic"][1]
for d in regras["por_nivel"].values():
    assert d["ic"][0] <= d["taxa"] <= d["ic"][1], d
for m in regras["cortes"].values():
    for nome, ic in m["ic"].items():
        assert ic[0] <= m[nome] <= ic[1], (nome, m)
assert av["llm"]["alunos"] > 4900 and not av["llm"]["amostra_pequena"]  # o recálculo acima deu predição de LLM a quase todos
assert av["llm"]["llm"]["alunos"] == av["llm"]["regras"]["alunos"] == av["llm"]["alunos"]  # mesmos alunos nos dois lados

# ---------- aluno: só o próprio ----------
chama("POST", "/api/logout")
chama("GET", "/api/alunos", status=401)
entra("aluno@simpa.test")
assert [x["matricula"] for x in chama("GET", "/api/alunos")] == ["AES0001"]
chama("GET", "/api/alunos/AES0001/predicao")
chama("GET", "/api/alunos/AES0002", status=403)
chama("GET", "/api/alunos/AES0002/predicao", status=403)
chama("POST", "/api/alunos/AES0002/feedback", {"alvo": "curso"}, 403)
chama("POST", "/api/alunos/AES0001/predicao", status=403)
chama("POST", "/api/alunos/AES0001/predicao/alteracao", {"nivel": "baixo", "justificativa": "eu quero"}, 403)
assert all("alterada_por" not in x for x in chama("GET", "/api/alunos/AES0001/predicao"))  # login da equipe fica oculto
chama("GET", "/api/docentes", status=403)
chama("POST", "/api/predicoes/recalcular", status=403)
chama("GET", "/api/predicoes/recalculo", status=403)
chama("GET", "/api/avaliacao", status=403)  # visão agregada da instituição: só secretaria
rel = chama("GET", "/api/relatorios/aluno?matricula=AES0001")  # o relatório final do aluno: nível, sem porcentagem
assert "%" not in str(dict(rel["resumo"])["Risco de evasão"]) and rel["linhas"]
chama("GET", "/api/relatorios/aluno?matricula=AES0002", status=403)
chama("GET", "/api/relatorios/curso", status=403)
chama("GET", f"/api/relatorios/turma?turma={turma_1}", status=403)
chama("GET", "/api/config/pesos", status=403)
chama("GET", "/api/config/notificacoes", status=403)
chama("POST", "/api/usuarios", {"login": "y@simpa.test", "perfil": "secretaria", "nome": "Y", "senha": SENHA}, 403)
chama("POST", "/api/alunos/AES0001/feedback", {"alvo": "curso", "avaliacao_curso": 1, "comentarios": "ruim"}, 201)
assert chama("GET", "/api/alunos/AES0001")["reclamacoes"] == 1
fb = chama("GET", "/api/alunos/AES0001/feedback")
assert len(fb) == 1 and fb[0]["comentarios"] == "ruim" and fb[0]["avaliacao_curso"] == 1, fb
chama("GET", "/api/alunos/AES0002/feedback", status=403)
chama("POST", "/api/alunos/AES0001/feedback", {"alvo": "professor"}, 400)
chama("POST", "/api/alunos/AES0001/feedback", ["não é objeto"], 400)

# ---------- professor: só alunos das próprias turmas, sem alterar dados ----------
entra("professor@simpa.test")
meus = {r["codigo_academico"] for r in banco.consultar("""
    SELECT DISTINCT a.codigo_academico FROM registros_academicos JOIN turmas t USING (turma_id)
      JOIN matriculas_curso USING (matricula_curso_id) JOIN alunos a USING (aluno_id) WHERE t.docente_id = 1""")}
assert 0 < len(meus) < 5000 and {x["matricula"] for x in chama("GET", "/api/alunos")} == meus
outro = next(f"AES{i:04}" for i in range(1, 5001) if f"AES{i:04}" not in meus)
meu = min(meus)
chama("GET", f"/api/alunos/{meu}")
chama("POST", f"/api/alunos/{meu}/predicao", status=201)
chama("GET", f"/api/alunos/{outro}", status=403)
chama("POST", f"/api/alunos/{outro}/predicao", status=403)
assert {t["docente_id"] for t in chama("GET", "/api/turmas")} == {1}  # só as próprias turmas
assert {l["matricula"] for l in chama("GET", "/api/relatorios/curso")["linhas"]} == meus
chama("GET", f"/api/relatorios/turma?turma={turma_1}")
chama("GET", f"/api/relatorios/turma?turma={turma_outro}", status=403)
chama("GET", f"/api/relatorios/aluno?matricula={meu}")
chama("GET", f"/api/relatorios/aluno?matricula={outro}", status=403)
chama("GET", "/api/config/pesos", status=403)
chama("PUT", "/api/config/pesos", {"nota": 0}, 403)
chama("POST", "/api/config/notificacoes/teste", status=403)
nivel_meu = chama("GET", f"/api/alunos/{meu}")["risco"]  # o nível atual sempre respeita as regras duras
chama("POST", f"/api/alunos/{meu}/predicao/alteracao", {"nivel": nivel_meu, "justificativa": "acompanho de perto"}, 201)
chama("POST", f"/api/alunos/{outro}/predicao/alteracao", {"nivel": "medio", "justificativa": "não é meu"}, 403)
chama("POST", "/api/predicoes/recalcular", status=403)
chama("GET", "/api/avaliacao", status=403)
chama("POST", f"/api/alunos/{meu}/feedback", {"alvo": "curso"}, 403)
chama("POST", "/api/usuarios", {"login": "y@simpa.test", "perfil": "secretaria", "nome": "Y", "senha": SENHA}, 403)

# ---------- força bruta: 5 senhas erradas bloqueiam o login ----------
for _ in range(5):
    entra("ana@simpa.test", "Errada#1", 401)
entra("ana@simpa.test", status=429)

# ---------- auditoria: toda chamada fica gravada, sem a senha ----------
chama("GET", "/api/auditoria", status=403)  # o professor não vê o registro
entra("secretaria@simpa.test")
registro = banco.consultar("SELECT * FROM auditoria ORDER BY auditoria_id")
assert any(r["login"] == "secretaria@simpa.test" and r["funcao"] == "auth.entrar" and r["status"] == 401
           for r in registro)  # login errado fica com o e-mail tentado
assert any(r["login"] == "aluno@simpa.test" and r["perfil"] == "aluno" and r["status"] == 403
           and r["caminho"] == "/api/alunos/AES0002/feedback" for r in registro)  # acesso negado
assert any(r["funcao"] == "auth.sair" and r["login"] == "secretaria@simpa.test" for r in registro)  # logout sabe quem saiu
assert any(r["caminho"] == "/api/predicoes/recalcular?forcar=1" for r in registro)  # o endereço guarda os parâmetros
assert not any(r["funcao"] == "predicoes.andamento_do_recalculo" for r in registro)  # a consulta a cada segundo não entra
assert all("senha" not in (r["corpo"] or "") and SENHA not in (r["corpo"] or "") for r in registro)
assert not any(s in str(registro) for s in SENHAS.values())
pesos_ok = [r for r in registro if r["funcao"] == "predicoes.salvar_pesos" and r["status"] == 200]
assert len(pesos_ok) == 2 and '"distancia": 0' in pesos_ok[0]["corpo"], pesos_ok  # a alteração guarda o que foi enviado
import json
NIVEIS = {"baixo", "medio", "alto"}
assert [json.loads(r["anterior"]) for r in pesos_ok] == [{"distancia": 1, "nota": 2}, {"distancia": 0, "nota": 4}]  # e o que havia antes
geradas = [r for r in registro if r["funcao"] == "alunos.gerar_predicao" and r["status"] == 201]
assert geradas and all(json.loads(r["anterior"])["nivel"] in NIVEIS and json.loads(r["corpo"])["nivel"] in NIVEIS
                       for r in geradas), geradas  # predição gerada: nível de antes e o novo
manual = [r for r in registro if r["funcao"] == "alunos.alterar_predicao" and r["status"] == 201]
assert json.loads(manual[0]["anterior"])["nivel"] in NIVEIS and json.loads(manual[1]["anterior"]) == {"nivel": "alto"}
assert all(r["anterior"] is None for r in registro if r["metodo"] == "GET")
lista = chama("GET", "/api/auditoria?login=ALUNO@simpa.test&alteracoes=1")
assert lista and {r["login"] for r in lista} == {"aluno@simpa.test"} and "GET" not in {r["metodo"] for r in lista}
total = banco.consultar("SELECT count(*) AS n FROM auditoria")[0]["n"]
assert lista == sorted(lista, key=lambda r: -r["id"]) and len(chama("GET", "/api/auditoria")) == min(200, total)

# ---------- limite: 10 alterações pela mesma função a cada 3 h, por usuário ----------
for _ in range(10 - len(pesos_ok)):  # duas já foram feitas no teste dos pesos
    chama("PUT", "/api/config/pesos", {"distancia": 1, "nota": 2})
for _ in range(2):  # a recusada não gasta a cota: segue recusando, sem estender o prazo
    assert "limite de 10" in chama("PUT", "/api/config/pesos", {"distancia": 1, "nota": 2}, 429)["erro"]
chama("PUT", "/api/config/pesos", {"nota": 9}, 429)  # o limite vem antes da validação
chama("GET", "/api/config/pesos")  # consulta não tem limite
chama("POST", "/api/alunos/AES0001/predicao", status=201)  # outra função, outra cota
entra("professor@simpa.test")
chama("POST", f"/api/alunos/{meu}/predicao", status=201)  # outro usuário, outra cota
# a janela é de 3 h: alterações mais antigas não contam
from models import auditoria
with banco.transacao() as con:
    for _ in range(10):
        con.execute("""INSERT INTO auditoria (login, metodo, caminho, funcao, status, criado_em)
                       VALUES ('z@simpa.test', 'POST', '/api/x', 'x.y', 201,
                               to_char(now() AT TIME ZONE 'UTC' - interval '4 hours', 'YYYY-MM-DD HH24:MI:SS'))""")
assert auditoria.espera_minutos("z@simpa.test", "x.y") == 0
with banco.transacao() as con:
    con.execute("""UPDATE auditoria SET criado_em = to_char(now() AT TIME ZONE 'UTC' - interval '2 hours 30 minutes',
                                                            'YYYY-MM-DD HH24:MI:SS') WHERE login = 'z@simpa.test'""")
assert 29 <= auditoria.espera_minutos("z@simpa.test", "x.y") <= 31
assert auditoria.espera_minutos("z@simpa.test", "x.outra") == 0

# regras de risco: tudo ruim = alto com score 7; sem dado não conta
ruim = {"freq": 50, "nota": 40, "reprovacoes": 2, "reclamacoes": 1, "distancia": 80}
assert calcular_risco(ruim)["score"] == 7 and calcular_risco(ruim)["risco"] == "alto"
assert calcular_risco(dict.fromkeys(ruim))["risco"] == "baixo"

# regras duras valem acima da pontuação: frequência < 75% força "alto"; histórico curto limita a "médio"
bom = {"freq": 70, "nota": 90, "reprovacoes": 0, "reclamacoes": 0, "distancia": 10, "registros": 25}
assert calcular_risco(bom)["score"] == 2 and calcular_risco(bom)["risco"] == "alto"  # 2 pontos, mas a frequência força
assert calcular_risco(bom | {"registros": 5})["risco"] == "medio"  # calouro com frequência baixa: o histórico vence
assert calcular_risco(bom | {"freq": 80, "nota": 40, "reprovacoes": 1, "reclamacoes": 1, "distancia": 80,
                             "registros": 5})["risco"] == "medio"  # 5 pontos, mas histórico curto: teto "médio"
assert calcular_risco(bom | {"freq": None})["risco"] == "baixo"  # sem dado, a regra não se aplica
assert calcular_risco(bom | {"registros": None})["risco"] == "alto"
print("ok: rotas e permissões da API funcionam")
