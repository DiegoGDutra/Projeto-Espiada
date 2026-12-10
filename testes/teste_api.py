"""Importa o dataset num banco temporário e confere as rotas, o formato JSON e as permissões de cada perfil.
A LLM é simulada (nunca chama um Ollama de verdade): o teste vale com ou sem Ollama instalado.
Rodar:  python testes/teste_api.py"""
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "scripts")]  # o sistema fica em app/ e o importador em scripts/

import Espiada
from importar import LOGINS_PADRAO, importar
from models import avaliacao, banco, llm, mfa, usuario
from models.banco import ErroModelo
from models.predicao import calcular_risco

banco.usar_esquema_de_teste("teste_api")  # esquema próprio, recriado vazio: não mexe nos dados de verdade
qtd = importar()
assert (qtd["alunos"], qtd["registros_academicos"], qtd["turmas"], qtd["usuario"]) == (5000, 120158, 2851, 4471), qtd  # 980 formados sem login
Espiada.app.config["SESSION_COOKIE_SECURE"] = False  # o cliente de teste fala HTTP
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
assert entra("SECRETARIA@simpa.test")["perfil"] == "secretaria"  # login padrão, e-mail sem diferença de maiúscula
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

# ---------- verificação em duas etapas (MFA): cada usuário liga e desliga a própria, em Config. > Minha conta ----------
enviados = []
mfa.enviar = lambda destino, codigo, finalidade="login": enviados.append((destino, codigo, finalidade))  # simula o SMTP
# a secretaria não define o MFA de ninguém: o campo no cadastro é ignorado e a rota antiga não existe mais
chama("POST", "/api/usuarios", {"login": "bia@simpa.test", "perfil": "secretaria", "nome": "Bia", "senha": SENHA,
                                "email_mfa": "Bia.Real@Exemplo.com"}, 201)
chama("POST", "/api/usuarios", {"login": "caio@simpa.test", "perfil": "secretaria", "nome": "Caio", "senha": SENHA}, 201)
assert usuario.email_mfa("bia@simpa.test") is None
chama("PUT", "/api/usuarios/caio@simpa.test/email_mfa", {"email_mfa": "caio@exemplo.com"}, 404)


def liga_mfa(login, email, senha=SENHA, erros=True):
    """O próprio usuário liga: pede o código para o e-mail novo e confirma. Devolve o cliente com a sessão aberta.
    erros=False pula os pedidos inválidos: cada conta pede no máximo 3 códigos a cada 15 min, e eles também contam."""
    c = Espiada.app.test_client()
    assert c.post("/api/login", json={"login": login, "senha": senha}).status_code == 200
    assert c.get("/api/conta/mfa").get_json() == {"email_mfa": None}
    if erros:
        assert c.post("/api/conta/mfa/confirmar", json={"codigo": "123456"}).status_code == 400  # sem pedir o código antes
        assert c.post("/api/conta/mfa/codigo", json={"email_mfa": "sem-arroba"}).status_code == 400
    assert c.post("/api/conta/mfa/codigo", json={"email_mfa": email}).status_code == 200 and enviados[-1][2] == "vincular"
    assert enviados[-1][0] == email.lower() and usuario.email_mfa(login) is None  # só vale depois do código
    errado = "000000" if enviados[-1][1] != "000000" else "111111"
    assert c.post("/api/conta/mfa/confirmar", json={"codigo": errado}).status_code == 401 and usuario.email_mfa(login) is None
    assert c.post("/api/conta/mfa/confirmar", json={"codigo": enviados[-1][1]}).get_json()["email_mfa"] == email.lower()
    assert c.get("/api/conta/mfa").get_json() == {"email_mfa": email.lower()}
    return c


assert Espiada.app.test_client().get("/api/conta/mfa").status_code == 401  # sem login, nada
liga_mfa("bia@simpa.test", "Bia.Real@Exemplo.com")
enviados.clear()
mfa_cli = Espiada.app.test_client()
assert mfa_cli.post("/api/login", json={"login": "caio@simpa.test", "senha": SENHA}).status_code == 200 and not enviados
r = mfa_cli.post("/api/login", json={"login": "bia@simpa.test", "senha": SENHA})  # senha certa: falta o código
assert r.status_code == 202 and r.get_json() == {"mfa": True, "destino": "b*******@exemplo.com"}, r.get_json()
assert len(enviados) == 1 and enviados[0][0] == "bia.real@exemplo.com" and len(enviados[0][1]) == 6
assert mfa_cli.get("/api/alunos").status_code == 401  # a sessão não abre só com a senha
codigo = enviados[0][1]
assert codigo not in str(banco.consultar("SELECT * FROM codigo_mfa"))  # no banco, só o hash
errado = "000000" if codigo != "000000" else "111111"
r = mfa_cli.post("/api/login/codigo", json={"codigo": errado})
assert r.status_code == 401 and "restam 4" in r.get_json()["erro"], r.get_json()
r = mfa_cli.post("/api/login/codigo", json={"codigo": codigo})
assert r.status_code == 200 and r.get_json()["login"] == "bia@simpa.test" and mfa_cli.get("/api/alunos").status_code == 200
assert mfa_cli.post("/api/login/codigo", json={"codigo": codigo}).status_code == 401  # já usado (e a sessão nova não pede)
assert not banco.consultar("SELECT 1 FROM codigo_mfa")
corpos = str(banco.consultar("SELECT login, corpo FROM auditoria WHERE funcao = 'auth.conferir_codigo'"))
assert "bia@simpa.test" in corpos and codigo not in corpos and errado not in corpos  # o código nunca é gravado
# código vencido não vale
mfa_cli.post("/api/login", json={"login": "bia@simpa.test", "senha": SENHA})
with banco.transacao() as con:
    con.execute("UPDATE codigo_mfa SET expira_em = '2000-01-01 00:00:00'")
assert "vencido" in mfa_cli.post("/api/login/codigo", json={"codigo": enviados[-1][1]}).get_json()["erro"]
# código sem login antes: recusa
assert Espiada.app.test_client().post("/api/login/codigo", json={"codigo": "123456"}).status_code == 401
# o próprio usuário desliga, e desligar pede a senha de novo
caio = liga_mfa("caio@simpa.test", "caio@exemplo.com")
assert mfa_cli.post("/api/login", json={"login": "caio@simpa.test", "senha": SENHA}).status_code == 202
assert caio.post("/api/conta/mfa/desligar", json={"senha": "Errada#123"}).status_code == 401
assert usuario.email_mfa("caio@simpa.test") == "caio@exemplo.com"
assert caio.post("/api/conta/mfa/desligar", json={"senha": SENHA}).get_json()["email_mfa"] is None
assert mfa_cli.post("/api/login", json={"login": "caio@simpa.test", "senha": SENHA}).status_code == 200
assert "codigo" not in str(banco.consultar("SELECT corpo FROM auditoria WHERE funcao = 'auth.confirmar_mfa_conta'"))
# códigos errados contam para o bloqueio do login, como senhas erradas
mfa_cli.post("/api/login", json={"login": "bia@simpa.test", "senha": SENHA})
for _ in range(4):
    mfa_cli.post("/api/login/codigo", json={"codigo": errado})
assert mfa_cli.post("/api/login", json={"login": "bia@simpa.test", "senha": SENHA}).status_code == 429

# ---------- esqueci minha senha: código no e-mail vinculado à conta e senha nova ----------
enviados.clear()
NOVA = "Nova#2026x"
rec = Espiada.app.test_client()
assert rec.post("/api/senha/redefinir", json={"codigo": "123456", "senha": NOVA}).status_code == 401  # sem pedir antes
# login que não existe: a mesma resposta, nada enviado, e o erro do código não conta que ele não existe
assert rec.post("/api/senha/esqueci", json={"login": "ninguem@simpa.test"}).get_json() == {"ok": True} and not enviados
r = rec.post("/api/senha/redefinir", json={"codigo": "123456", "senha": NOVA})
assert r.status_code == 401 and "incorreto ou vencido" in r.get_json()["erro"], r.get_json()
# sem e-mail vinculado: avisa que precisa vincular um, nada enviado
r = rec.post("/api/senha/esqueci", json={"login": " Caio@Simpa.test "})
assert r.status_code == 400 and "vincular um e-mail" in r.get_json()["erro"] and not enviados, r.get_json()
# com e-mail vinculado, o código vai para ele
caio = liga_mfa("caio@simpa.test", "caio@exemplo.com", erros=False)
enviados.clear()
assert rec.post("/api/senha/esqueci", json={"login": " Caio@Simpa.test "}).get_json() == {"ok": True}
assert len(enviados) == 1 and enviados[0][0] == "caio@exemplo.com" and enviados[0][2] == "senha", enviados
cod = enviados[0][1]
assert cod not in str(banco.consultar("SELECT * FROM codigo_senha"))  # no banco, só o hash
assert rec.post("/api/senha/redefinir", json={"codigo": cod, "senha": "fraca"}).status_code == 400  # não gasta o código
errado = "000000" if cod != "000000" else "111111"
r = rec.post("/api/senha/redefinir", json={"codigo": errado, "senha": NOVA})
assert r.status_code == 401 and "incorreto ou vencido" in r.get_json()["erro"]
assert rec.post("/api/senha/redefinir", json={"codigo": cod, "senha": NOVA}).get_json() == {"ok": True}
assert rec.get("/api/alunos").status_code == 401  # trocar a senha não abre a sessão
assert usuario.autenticar("caio@simpa.test", NOVA) and not usuario.autenticar("caio@simpa.test", SENHA)
assert rec.post("/api/senha/redefinir", json={"codigo": cod, "senha": NOVA}).status_code == 401  # já usado
corpos = str(banco.consultar("SELECT login, corpo FROM auditoria WHERE funcao IN ('auth.esqueci_senha', 'auth.redefinir_senha')"))
assert "caio@simpa.test" in corpos and cod not in corpos and NOVA not in corpos  # código e senha nunca são gravados
# mais de 3 pedidos em 15 min para o mesmo e-mail: 429
assert rec.post("/api/senha/esqueci", json={"login": "caio@simpa.test"}).status_code == 200
assert rec.post("/api/senha/esqueci", json={"login": "caio@simpa.test"}).status_code == 429
assert caio.post("/api/conta/mfa/desligar", json={"senha": NOVA}).get_json()["email_mfa"] is None

# ---------- Minha conta: cada usuário troca a própria senha ----------
chama("POST", "/api/usuarios", {"login": "dani@simpa.test", "perfil": "secretaria", "nome": "Dani", "senha": SENHA}, 201)
dani = Espiada.app.test_client()
assert dani.post("/api/login", json={"login": "dani@simpa.test", "senha": SENHA}).status_code == 200
NOVA_DANI = "Dani#2026nova"
assert dani.post("/api/conta/senha", json={"senha_atual": "Errada#123", "senha_nova": NOVA_DANI}).status_code == 401
assert dani.post("/api/conta/senha", json={"senha_atual": SENHA, "senha_nova": "fraca"}).status_code == 400
assert dani.post("/api/conta/senha", json={"senha_atual": SENHA, "senha_nova": SENHA}).status_code == 400  # igual à atual
assert dani.post("/api/conta/senha", json={"senha_atual": SENHA, "senha_nova": NOVA_DANI}).get_json() == {"ok": True}
assert dani.get("/api/conta/mfa").status_code == 200  # a sessão continua aberta
assert usuario.autenticar("dani@simpa.test", NOVA_DANI) and not usuario.autenticar("dani@simpa.test", SENHA)
corpos = str(banco.consultar("SELECT corpo FROM auditoria WHERE funcao = 'auth.trocar_senha_conta'"))
assert NOVA_DANI not in corpos and SENHA not in corpos and "Errada#123" not in corpos  # senhas nunca são gravadas
assert Espiada.app.test_client().post("/api/conta/senha", json={"senha_atual": "x", "senha_nova": "y"}).status_code == 401

# ---------- secretaria vê tudo ----------
assert chama("GET", "/api/cursos")[0]["nome"] == "Engenharia de Software"
assert len(chama("GET", "/api/disciplinas")) == 40 and len(chama("GET", "/api/docentes")) == 450
alunos = chama("GET", "/api/alunos")
assert len(alunos) == 4020 and {a["risco"] for a in alunos} <= {"baixo", "medio", "alto"}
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
pagina = api.get("/pagina-que-nao-existe")  # fora da API, o 404 é a página do sistema, não JSON
assert pagina.status_code == 404 and pagina.mimetype == "text/html" and "Página não encontrada" in pagina.get_data(as_text=True)
chama("PUT", "/api/alunos/AES0001/desempenho", {"nota_n1": 100}, 404)  # nota não tem rota de escrita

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
chama("POST", url, {"nivel": "alto", "justificativa": "De novo"}, 201)
h = chama("GET", f"/api/alunos/{livre}/predicao")[0]
assert h["origem"] == "manual" and h["justificativa"] == "De novo" and h["alterada_por"], h
faltoso = next(x["matricula"] for x in alunos if x["freq"] is not None and x["freq"] < 75 and x["registros"] >= 8)
assert "Frequência" in chama("POST", f"/api/alunos/{faltoso}/predicao/alteracao",
                             {"nivel": "baixo", "justificativa": "teste"}, 400)["erro"]
chama("POST", "/api/alunos/XYZ/predicao/alteracao", {"nivel": "baixo", "justificativa": "teste"}, 404)

# ---------- pesos das regras: só a secretaria muda, valem na hora para o cálculo por regras ----------
pesos = chama("GET", "/api/config/pesos")
assert {p["regra"]: p["peso"] for p in pesos} == {"freq": 2, "nota": 2, "reprovacoes": 2, "reclamacoes": 1,
                                                  "distancia": 0} and all(p["peso"] == p["padrao"] for p in pesos)
for corpo in ({"chute": 1}, {"nota": 6}, {"nota": -1}, {"nota": "2"}, {"nota": True}, {"nota": 1.5}, {}):
    chama("PUT", "/api/config/pesos", corpo, 400)
ruim = {"freq": 50, "nota": 40, "reprovacoes": 2, "reclamacoes": 1, "distancia": 80, "registros": 25}
assert calcular_risco(ruim)["score"] == 7
assert "Mora a mais de 30 km do campus" not in str(calcular_risco(ruim)["fatores"])  # peso 0: sai da explicação
novos = chama("PUT", "/api/config/pesos", {"distancia": 1, "nota": 4})
assert {p["regra"]: p["peso"] for p in novos}["distancia"] == 1 and novos[-1]["alterado_por"]
assert calcular_risco(ruim)["score"] == 2 + 4 + 2 + 1 + 1  # o cache dos pesos zera ao salvar
chama("PUT", "/api/config/pesos", {"distancia": 0, "nota": 2})  # volta ao padrão: o resto do teste conta com ele
assert calcular_risco(ruim)["score"] == 7

# ---------- relatórios: curso, turma e aluno, em JSON e CSV ----------
rel = chama("GET", "/api/relatorios/curso")
assert len(rel["linhas"]) == 4020 and dict(rel["resumo"])["Alunos"] == 4020, rel["resumo"]
assert sum(v for k, v in rel["resumo"] if k.startswith("Risco")) == 4020
assert {l["risco"] for l in rel["linhas"]} <= {"baixo", "médio", "alto"}
csv = api.get("/api/relatorios/curso?formato=csv")
texto = csv.get_data(as_text=True)
assert csv.status_code == 200 and "attachment" in csv.headers["Content-Disposition"] and texto.startswith("\ufeffAlunos;4020")
assert texto.count("\r\n") == 4020 + 1 + len(rel["resumo"]) + 1  # resumo, linha em branco, cabeçalho e alunos
turma_1 = banco.consultar("""SELECT min(turma_id) AS id FROM turmas t WHERE docente_id = 1  -- uma turma com alunos
                               AND EXISTS (SELECT 1 FROM registros_academicos r WHERE r.turma_id = t.turma_id)""")[0]["id"]
turma_outro = banco.consultar("SELECT min(turma_id) AS id FROM turmas WHERE docente_id <> 1")[0]["id"]
rel = chama("GET", f"/api/relatorios/turma?turma={turma_1}")
n = banco.consultar("SELECT count(*) AS n FROM registros_academicos WHERE turma_id = %s", turma_1)[0]["n"]
assert len(rel["linhas"]) == n > 0 and "Docente" in dict(rel["resumo"]), rel
rel = chama("GET", "/api/relatorios/aluno?matricula=AES0001")
assert len(rel["linhas"]) == len(chama("GET", "/api/alunos/AES0001")["disciplinas"]) and rel["titulo"].startswith("Relatório")
# prova ou projeto sem nota no banco vira "Não realizado" (a nota que existe continua número)
sem_nota = {(d["disciplina"], c) for d in chama("GET", "/api/alunos/AES0001")["disciplinas"]
            for c in ("nota_n1", "nota_n2", "nota_projeto") if d[c] is None}
assert all((l[c] == "Não realizado") == ((l["disciplina"], c) in sem_nota) for l in rel["linhas"]
           for c in ("nota_n1", "nota_n2", "nota_projeto")), rel["linhas"][:3]
# situação em palavras, nunca o código do banco (EM_CURSO)
assert {l["situacao"] for l in rel["linhas"]} <= {"Aprovado", "Em curso", "Reprovado por nota", "Reprovado por frequência"}
assert dict(rel["resumo"])["Situação"] == "Ativo" and all("_" not in str(l["situacao"]) for l in chama("GET", "/api/relatorios/curso")["linhas"])
assert api.get("/api/relatorios/aluno?matricula=AES0001&formato=csv").status_code == 200
chama("GET", "/api/relatorios/turma?turma=abc", status=400)
chama("GET", "/api/relatorios/turma", status=400)
chama("GET", "/api/relatorios/turma?turma=999999", status=404)
chama("GET", "/api/relatorios/aluno?matricula=XYZ", status=404)
chama("GET", "/api/relatorios/xyz", status=404)

# ---------- recálculo em lote: só a secretaria, sem Ollama dá 503, com Ollama roda em segundo plano ----------
chama("POST", "/api/predicoes/recalcular", status=503)  # LLM fora do ar: avisa na hora e nem começa


def recalcula():
    chama("POST", "/api/predicoes/recalcular", status=202)
    for _ in range(1500):  # 4020 alunos: um lote leva perto de 1 minuto
        estado = chama("GET", "/api/predicoes/recalculo")
        if estado["estado"] != "rodando":
            return estado
        time.sleep(0.2)
    raise AssertionError("o recálculo não terminou")


llm.verificar = lambda: None
llm.avaliar = lambda contexto: {"nivel": "medio", "comentario": "Teste em lote.", "modelo": "fake"}
estado = recalcula()
# o AES0001 já tinha uma análise da LLM com a mesma entrada, e o lote não substitui a alteração manual: 2 pulados
assert estado["estado"] == "concluido" and (estado["total"], estado["feitos"], estado["puladas"]) == (4020, 4018, 2), estado
estado = recalcula()  # nada mudou desde a rodada anterior: todos pulados, nenhuma chamada nova à LLM
assert (estado["feitos"], estado["puladas"], estado["falhas"]) == (0, 4020, 0), estado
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
assert (av["alunos"], av["evasoes"]) == (4020, 505) and av["acuracia_chute"] == 0.874, av
regras = av["regras"]
niveis = [calcular_risco(a)["risco"] for a in chama("GET", "/api/alunos")]  # as regras, calculadas por fora
assert {n: d["alunos"] for n, d in regras["por_nivel"].items()} == {n: niveis.count(n) for n in ("baixo", "medio", "alto")}
assert sum(d["evasoes"] for d in regras["por_nivel"].values()) == 505
for m in regras["cortes"].values():
    assert m["vp"] + m["fp"] + m["fn"] + m["vn"] == 4020 and m["vp"] + m["fn"] == 505, m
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
assert av["llm"]["alunos"] > 3900 and not av["llm"]["amostra_pequena"]  # o recálculo acima deu predição de LLM a quase todos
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
      JOIN matriculas_curso USING (matricula_curso_id) JOIN alunos a USING (aluno_id) WHERE t.docente_id = 1 AND status = 'ATIVO'""")}  # formado não aparece
assert 0 < len(meus) < 4020 and {x["matricula"] for x in chama("GET", "/api/alunos")} == meus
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
assert len(pesos_ok) == 2 and '"distancia": 1' in pesos_ok[0]["corpo"], pesos_ok  # a alteração guarda o que foi enviado
import json
NIVEIS = {"baixo", "medio", "alto"}
assert [json.loads(r["anterior"]) for r in pesos_ok] == [{"distancia": 0, "nota": 2}, {"distancia": 1, "nota": 4}]  # e o que havia antes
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
    chama("PUT", "/api/config/pesos", {"distancia": 0, "nota": 2})
for _ in range(2):  # a recusada não gasta a cota: segue recusando, sem estender o prazo
    assert "limite de 10" in chama("PUT", "/api/config/pesos", {"distancia": 0, "nota": 2}, 429)["erro"]
chama("PUT", "/api/config/pesos", {"nota": 9}, 429)  # o limite vem antes da validação
chama("GET", "/api/config/pesos")  # consulta não tem limite
chama("POST", "/api/alunos/AES0001/predicao", status=201)  # outra função, outra cota
entra("professor@simpa.test")
chama("POST", f"/api/alunos/{meu}/predicao", status=201)  # outro usuário, outra cota
# a janela é de 3 h: alterações mais antigas não contam
from models import auditoria
assert auditoria.falhas_de_login("ana@simpa.test", 15) == 5  # o bloqueio do login sai do banco, não da memória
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

# ---------- dados institucionais: a página Sobre lê sem login, só a secretaria altera ----------
chama("PUT", "/api/config/instituicao", {"cnpj": "11222333000181"}, 403)  # professor (logado acima)
chama("GET", "/api/usuarios", status=403)
chama("PUT", "/api/usuarios/aluno@simpa.test/ativo", {"ativo": False}, 403)
chama("POST", "/api/logout")
inst = chama("GET", "/api/instituicao")
assert inst["nome"] == "UniEVANGÉLICA" and inst["cnpj"] == "" and len(inst) == 6, inst
entra("secretaria@simpa.test")
for corpo in ({"cnpj": "11222333000182"}, {"cnpj": "123"}, {"email_encarregado": "nao-email"}, {"chute": "x"},
              {"nome": 5}, {"prazo_guarda": "x" * 201}, {}):
    chama("PUT", "/api/config/instituicao", corpo, 400)
salvo = {c["campo"]: c for c in chama("PUT", "/api/config/instituicao", {"cnpj": "11222333000181", "prazo_guarda": " 5 anos "})}
assert salvo["cnpj"]["valor"] == "11.222.333/0001-81" and salvo["prazo_guarda"]["valor"] == "5 anos"
assert salvo["cnpj"]["alterado_por"] == "secretaria@simpa.test"
assert chama("GET", "/api/instituicao")["cnpj"] == "11.222.333/0001-81"
ultima = banco.consultar("""SELECT anterior FROM auditoria WHERE funcao = 'configuracoes.salvar_dados_institucionais'
                             AND status = 200 ORDER BY auditoria_id DESC LIMIT 1""")[0]
assert json.loads(ultima["anterior"]) == {"cnpj": "", "prazo_guarda": ""}

# ---------- perfis de acesso: lista e desativação ----------
todos = chama("GET", "/api/usuarios")
assert todos["total"] > 4471 and len(todos["linhas"]) == 200
assert [u["matricula"] for u in chama("GET", "/api/usuarios?busca=AES0002")["linhas"]] == ["AES0002"]
secs = chama("GET", "/api/usuarios?perfil=secretaria")["linhas"]
assert {"secretaria@simpa.test", "ana@simpa.test"} <= {u["login"] for u in secs} and all(u["perfil"] == "secretaria" for u in secs)
assert chama("GET", "/api/usuarios?perfil=professor&busca=docente450@")["linhas"][0]["docente_id"] == 450
chama("PUT", "/api/usuarios/secretaria@simpa.test/ativo", {"ativo": False}, 400)  # ninguém desativa a si mesmo
chama("PUT", "/api/usuarios/ninguem@simpa.test/ativo", {"ativo": False}, 404)
chama("PUT", "/api/usuarios/aluno@simpa.test/ativo", {"ativo": "não"}, 400)
outro = Espiada.app.test_client()  # o aluno logado em outro navegador
assert outro.post("/api/login", json={"login": "aluno@simpa.test", "senha": SENHAS["aluno@simpa.test"]}).status_code == 200
assert outro.get("/api/alunos").status_code == 200
assert chama("PUT", "/api/usuarios/ALUNO@simpa.test/ativo", {"ativo": False})["ativo"] is False
assert outro.get("/api/alunos").status_code == 401  # quem estava logado cai na próxima chamada
r = outro.post("/api/login", json={"login": "aluno@simpa.test", "senha": SENHAS["aluno@simpa.test"]})
assert r.status_code == 403 and "desativado" in r.get_json()["erro"]
assert outro.post("/api/login", json={"login": "aluno@simpa.test", "senha": "Errada#1"}).status_code == 401  # senha errada não revela
assert chama("PUT", "/api/usuarios/aluno@simpa.test/ativo", {"ativo": True})["ativo"] is True
assert outro.post("/api/login", json={"login": "aluno@simpa.test", "senha": SENHAS["aluno@simpa.test"]}).status_code == 200
mudancas = banco.consultar("""SELECT anterior, corpo FROM auditoria WHERE funcao = 'configuracoes.definir_ativo'
                               AND status = 200 ORDER BY auditoria_id""")
assert [json.loads(m["anterior"]) for m in mudancas] == [{"ativo": True}, {"ativo": False}]

# regras de risco: tudo ruim = alto com score 7, sem dado não conta
ruim = {"freq": 50, "nota": 40, "reprovacoes": 2, "reclamacoes": 1, "distancia": 80}
assert calcular_risco(ruim)["score"] == 7 and calcular_risco(ruim)["risco"] == "alto"
assert calcular_risco(dict.fromkeys(ruim))["risco"] == "baixo"

# regras duras valem acima da pontuação: frequência < 75% força "alto", histórico curto limita a "médio"
bom = {"freq": 70, "nota": 90, "reprovacoes": 0, "reclamacoes": 0, "distancia": 10, "registros": 25}
assert calcular_risco(bom)["score"] == 2 and calcular_risco(bom)["risco"] == "alto"  # 2 pontos, mas a frequência força
assert calcular_risco(bom | {"registros": 5})["risco"] == "medio"  # calouro com frequência baixa: o histórico vence
assert calcular_risco(bom | {"freq": 80, "nota": 40, "reprovacoes": 1, "reclamacoes": 1, "distancia": 80,
                             "registros": 5})["risco"] == "medio"  # 5 pontos, mas histórico curto: teto "médio"
assert calcular_risco(bom | {"freq": None})["risco"] == "baixo"  # sem dado, a regra não se aplica
assert calcular_risco(bom | {"registros": None})["risco"] == "alto"
print("ok: rotas e permissões da API funcionam")
