"""Testes de segurança: tenta de propósito o que um atacante tentaria e confere que o sistema recusa.

Cobre rota sem login, injeção de SQL, sessão forjada, um perfil tentando fazer o que é de outro, campos a mais no
corpo da requisição, script no texto do aluno, envio a partir de outro site, vazamento de senha, caminho para fora da
pasta pública, erro interno que mostraria detalhes, fórmula em CSV, senha errada repetida e muitas senhas ao mesmo
tempo, de IPs diferentes, contra a mesma conta.
Usa um esquema próprio do banco, recriado a cada execução.

Rodar:  python testes/teste_seguranca.py
"""
import sys
import threading
import time
from pathlib import Path
from urllib.parse import quote

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "scripts")]  # o sistema fica em app/ e o importador em scripts/

from flask import Flask
from flask.sessions import SecureCookieSessionInterface

import Espiada
from controllers import auth
from importar import LOGINS_PADRAO, importar
from models import banco, estatistica

banco.usar_esquema_de_teste("teste_seguranca")  # esquema próprio, recriado vazio: não mexe nos dados de verdade
importar()
Espiada.app.config["SESSION_COOKIE_SECURE"] = False  # o cliente de teste fala HTTP
api = Espiada.app.test_client()
SENHAS = {login: senha for login, _, senha, _ in LOGINS_PADRAO}


def chama(metodo, url, json=None, status=200, cliente=None):
    r = (cliente or api).open(url, method=metodo, json=json)
    assert r.status_code == status, f"{metodo} {url}: esperava {status}, veio {r.status_code} {r.get_data(as_text=True)[:200]}"
    return r


def entra(login):
    chama("POST", "/api/login", {"login": login, "senha": SENHAS[login]})


def contagens():
    return banco.consultar("""SELECT (SELECT count(*) FROM alunos) AS alunos, (SELECT count(*) FROM usuario) AS usuarios,
                                     (SELECT count(*) FROM registros_academicos) AS registros""")[0]


# ---------- sem login, nenhuma rota da API abre (todas as rotas, lidas do próprio app) ----------
for regra in Espiada.app.url_map.iter_rules():
    if not regra.rule.startswith("/api/") or regra.rule in auth.ABERTAS:
        continue
    url = regra.rule.replace("<matricula>", "AES0001").replace("<login>", "aluno@simpa.test")
    url = url.replace("<tipo>", "curso").replace("<tabela>", "descritiva").replace("<recurso>", "cursos")
    for metodo in regra.methods - {"HEAD", "OPTIONS"}:
        chama(metodo, url, {}, 401)
chama("GET", "/api/instituicao")  # a única aberta, além do login: dados públicos da página Sobre

# ---------- cabeçalhos de segurança em qualquer resposta ----------
for url in ("/", "/sobre.html", "/api/instituicao", "/api/alunos"):
    h = api.get(url).headers
    assert h["X-Content-Type-Options"] == "nosniff" and h["X-Frame-Options"] == "DENY", url
    assert "frame-ancestors 'none'" in h["Content-Security-Policy"] and h["Referrer-Policy"] == "same-origin", url

# ---------- injeção de SQL: o texto vai como dado, nunca como comando ----------
antes = contagens()
ataques = ["' OR '1'='1", "AES0001' --", "AES0001'; DROP TABLE alunos_cifrados; --", "x' UNION SELECT senha_hash FROM usuario --",
           "'; SELECT pg_sleep(3); --"]
for ataque in ataques:
    r = chama("POST", "/api/login", {"login": ataque, "senha": ataque}, 401)
    assert "senha" not in r.get_data(as_text=True).lower() or "inválidos" in r.get_json()["erro"]
entra("secretaria@simpa.test")
inicio = time.perf_counter()
for ataque in ataques:
    q = quote(ataque, safe="")
    chama("GET", f"/api/alunos/{q}", status=404)
    chama("GET", f"/api/relatorios/aluno?matricula={q}", status=404)
    assert chama("GET", f"/api/usuarios?busca={q}").get_json()["total"] == 0
    # só as linhas do login errado feito acima com esse mesmo texto: o filtro compara, não executa
    assert {l["login"] for l in chama("GET", f"/api/auditoria?login={q}").get_json()} == {ataque.strip().lower()}
    chama("GET", f"/api/estatisticas?periodo={q}", status=400)
    chama("GET", f"/api/relatorios/turma?turma={q}", status=400)  # turma precisa ser número: nem chega ao banco
assert time.perf_counter() - inicio < 3, "pg_sleep não pode ter rodado"
assert contagens() == antes, "nada foi apagado nem criado"

# ---------- sessão forjada ----------
falso = Espiada.app.test_client()
falso.set_cookie("session", "qualquer-coisa", domain="localhost")
chama("GET", "/api/sessao", status=401, cliente=falso)
outra_chave = Flask("atacante")
outra_chave.secret_key = "chave-que-o-atacante-inventou"
cookie = SecureCookieSessionInterface().get_signing_serializer(outra_chave).dumps(
    {"login": "secretaria@simpa.test", "perfil": "secretaria", "nome": "X", "aluno_id": None, "docente_id": None})
falso = Espiada.app.test_client()
falso.set_cookie("session", cookie, domain="localhost")
chama("GET", "/api/alunos", status=401, cliente=falso)  # assinatura errada: o servidor ignora o cookie

# ---------- um perfil tentando fazer o que é de outro ----------
entra("aluno@simpa.test")
for metodo, url, corpo in [("GET", "/api/alunos/AES0002", None), ("GET", "/api/alunos/AES0002/predicao", None),
                           ("POST", "/api/alunos/AES0002/feedback", {"alvo": "curso"}),
                           ("POST", "/api/alunos/AES0001/predicao", None),
                           ("POST", "/api/alunos/AES0001/predicao/alteracao", {"nivel": "baixo", "justificativa": "x"}),
                           ("POST", "/api/usuarios", {"login": "eu@x.test", "perfil": "secretaria", "nome": "Eu", "senha": "Senha#123"}),
                           ("GET", "/api/usuarios", None), ("PUT", "/api/usuarios/aluno@simpa.test/ativo", {"ativo": True}),
                           ("GET", "/api/auditoria", None), ("PUT", "/api/config/pesos", {"nota": 0}),
                           ("PUT", "/api/config/instituicao", {"nome": "X"}), ("POST", "/api/predicoes/recalcular", None),
                           ("GET", "/api/estatisticas", None), ("GET", "/api/relatorios/curso", None),
                           ("GET", "/api/relatorios/aluno?matricula=AES0002", None)]:
    chama(metodo, url, corpo, 403)
assert "probabilidade" not in chama("GET", "/api/alunos/AES0001").get_json()  # o aluno não vê a porcentagem
r = chama("POST", "/api/login", {"login": "aluno@simpa.test", "senha": SENHAS["aluno@simpa.test"], "perfil": "secretaria"})
assert r.get_json()["perfil"] == "aluno", "perfil no corpo do login é ignorado"

entra("professor@simpa.test")
de_outro = banco.consultar("""SELECT a.codigo_academico AS m FROM alunos a WHERE a.aluno_id NOT IN (
    SELECT mc.aluno_id FROM registros_academicos r JOIN turmas t USING (turma_id)
      JOIN matriculas_curso mc USING (matricula_curso_id) WHERE t.docente_id = 1) LIMIT 1""")[0]["m"]
turma_de_outro = banco.consultar("SELECT turma_id FROM turmas WHERE docente_id <> 1 LIMIT 1")[0]["turma_id"]
chama("GET", f"/api/alunos/{de_outro}", status=403)
chama("POST", f"/api/alunos/{de_outro}/predicao/alteracao", {"nivel": "medio", "justificativa": "x"}, 403)
chama("GET", f"/api/relatorios/turma?turma={turma_de_outro}", status=403)
chama("GET", f"/api/estatisticas?turma={turma_de_outro}")  # não dá erro, mas não traz nada da turma
assert chama("GET", f"/api/estatisticas?turma={turma_de_outro}").get_json()["descritiva"]["nota"] is None

# ---------- campos a mais no corpo não mudam quem fez nem de quem é ----------
meu = banco.consultar("""SELECT a.codigo_academico AS m FROM registros_academicos r JOIN turmas t USING (turma_id)
    JOIN matriculas_curso mc USING (matricula_curso_id) JOIN alunos a USING (aluno_id) WHERE t.docente_id = 1 LIMIT 1""")[0]["m"]
nivel = chama("GET", f"/api/alunos/{meu}").get_json()["risco"]
alt = chama("POST", f"/api/alunos/{meu}/predicao/alteracao",
            {"nivel": nivel, "justificativa": "teste", "alterada_por": "secretaria@simpa.test", "origem": "llm"}, 201).get_json()
assert alt["alterada_por"] == "professor@simpa.test" and alt["origem"] == "manual"
entra("aluno@simpa.test")
fb = chama("POST", "/api/alunos/AES0001/feedback", {"alvo": "curso", "avaliacao_curso": 5, "aluno_id": 2,
                                                     "comentarios": "<script>alert('oi')</script>"}, 201)
assert banco.consultar("SELECT aluno_id FROM feedback WHERE feedback_id = %s", fb.get_json()["feedback_id"])[0]["aluno_id"] == 1

# ---------- script no texto do aluno: volta como texto, e a tela escapa antes de mostrar ----------
lista = chama("GET", "/api/alunos/AES0001/feedback")
assert lista.mimetype == "application/json" and lista.get_json()[0]["comentarios"] == "<script>alert('oi')</script>"
tela = (RAIZ / "app/views/interface.html").read_text(encoding="utf-8")
assert "esc(f.comentarios)" in tela and "const esc = " in tela, "a tela mostra o comentário só depois de escapar"

# ---------- envio a partir de outro site: cookie SameSite e corpo só em JSON ----------
cookie = api.post("/api/login", json={"login": "aluno@simpa.test", "senha": SENHAS["aluno@simpa.test"]}).headers["Set-Cookie"]
assert "SameSite=Strict" in cookie and "HttpOnly" in cookie
formulario = api.post("/api/alunos/AES0001/feedback", data={"alvo": "curso"})  # o que um <form> de outro site mandaria
assert formulario.status_code == 400

# ---------- nenhuma resposta traz a senha nem o hash dela ----------
entra("secretaria@simpa.test")
for url in ("/api/sessao", "/api/usuarios", "/api/usuarios?busca=secretaria", "/api/auditoria", "/api/alunos/AES0001"):
    texto = chama("GET", url).get_data(as_text=True)
    # o hash começa com o método (o nome "senha_hash" aparece na auditoria, digitado nos ataques de login acima)
    assert "scrypt:" not in texto and "pbkdf2:" not in texto, url
    assert all(s not in texto for s in SENHAS.values()), url

# ---------- caminho para fora da pasta pública ----------
for url in ("/static/../app/schema.sql", "/static/%2e%2e/schema.sql", "/static/..%2f..%2fapp%2fschema.sql",
            "/static/../../.env", "/../app/schema.sql"):
    r = api.get(url)
    assert r.status_code == 404 and "CREATE TABLE" not in r.get_data(as_text=True), url

# ---------- erro interno não mostra detalhes ----------
original = estatistica.opcoes
estatistica.opcoes = lambda usuario: (_ for _ in ()).throw(RuntimeError("segredo: senha do banco espiada"))
r = api.get("/api/estatisticas/opcoes")
estatistica.opcoes = original
assert r.status_code == 500 and "segredo" not in r.get_data(as_text=True) and "Traceback" not in r.get_data(as_text=True)

# ---------- fórmula em CSV não roda quando a planilha abre ----------
for perigoso in ("=1+1", "+SOMA(A1)", "-2+3", "@CMD", "=HYPERLINK(\"http://x\")"):
    assert estatistica._celula(perigoso).startswith("'"), perigoso
assert estatistica._celula(-2) == "-2" and estatistica._celula("Ana") == "Ana"

# ---------- senha errada repetida bloqueia, inclusive para quem tenta de outro navegador ----------
for _ in range(5):
    chama("POST", "/api/login", {"login": "docente9@simpa.test", "senha": "Errada#123"}, 401)
outro = Espiada.app.test_client()
chama("POST", "/api/login", {"login": "docente9@simpa.test", "senha": SENHAS["professor@simpa.test"]}, 429, outro)

# ---------- muitas senhas ao mesmo tempo, de IPs diferentes, contra a mesma conta ----------
# as tentativas da mesma conta passam uma de cada vez (auth._travar): só 5 chegam a conferir a senha, o resto é barrado
alvo, tentativas, largada = "docente8@simpa.test", 30, threading.Barrier(30)
respostas = []
def tentar(i):
    cliente = Espiada.app.test_client()
    largada.wait()  # todas saem juntas
    r = cliente.post("/api/login", json={"login": alvo, "senha": f"Errada#{i}"}, environ_base={"REMOTE_ADDR": f"10.0.0.{i + 1}"})
    respostas.append(r.status_code)
grupo = [threading.Thread(target=tentar, args=(i,)) for i in range(tentativas)]
for t in grupo:
    t.start()
for t in grupo:
    t.join()
assert sorted(respostas) == [401] * 5 + [429] * (tentativas - 5), sorted(respostas)
chama("POST", "/api/login", {"login": alvo, "senha": SENHAS["professor@simpa.test"]}, 429, Espiada.app.test_client())
ips = {l["ip"] for l in banco.consultar("SELECT ip FROM auditoria WHERE login = %s AND status = 401", alvo)}
assert len(ips) == 5, ips  # as 5 que conferiram a senha vieram de IPs diferentes e mesmo assim contaram juntas

print("ok: as tentativas de ataque foram recusadas")
