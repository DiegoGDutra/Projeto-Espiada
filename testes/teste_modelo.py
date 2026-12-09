"""Confere o treinamento do modelo de risco: variáveis, regressão, divisão treino/teste, aprovação e o que cada perfil vê.
A LLM é simulada.   Rodar:  python testes/teste_modelo.py"""
import inspect
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "scripts")]  # o sistema fica em app/ e o importador em scripts/

import Espiada
from importar import LOGINS_PADRAO, importar
from models import alunos, avaliacao, banco, llm, modelo_risco, predicao, tendencia, treino

# ---------- contas puras, com números conhecidos ----------
assert modelo_risco._inclinacao([1, 2, 3], [10, 8, 6]) == -2 and modelo_risco._inclinacao([1], [10]) == 0
semestres = [{"semestre": 1, "soma_nota": 400.0, "qtd_nota": 5, "soma_freq": 450.0, "qtd_freq": 5, "nota_atual": None,
              "cursadas": 5, "reprovadas": 1},
             {"semestre": 2, "soma_nota": 300.0, "qtd_nota": 5, "soma_freq": 400.0, "qtd_freq": 5, "nota_atual": 60.0,
              "cursadas": 0, "reprovadas": 0}]
x = dict(zip(modelo_risco.VARIAVEIS, modelo_risco.calcular_variaveis(2, semestres)))
assert (x["nota"], x["frequencia"], x["nota_atual"], x["taxa_reprovacao"]) == (70, 85, 60, 0.2), x
assert (x["tendencia_nota"], x["queda_nota"], x["mudanca_ultimo_semestre"], x["tem_historico"]) == (-20, -20, -20, 1), x
assert modelo_risco.calcular_variaveis(1, [semestres[0] | {"qtd_nota": 0}]) is None  # aluno sem nota não é previsto
assert [modelo_risco.nivel(p) for p in (0.149, 0.15, 0.299, 0.30)] == ["baixo", "medio", "medio", "alto"]

pesos = {"intercepto": 0.0, "coeficientes": [1.0, 0.0], "medias": [10.0, 5.0], "desvios": [2.0, 1.0]}
assert modelo_risco.probabilidade(pesos, [10.0, None]) == 0.5  # valor ausente vale a média do treino
assert 0 < modelo_risco.probabilidade(pesos, [-1e9, 5.0]) < 1e-9  # valor extremo não estoura a conta

X = [[float(i)] for i in range(100)]
y = [i >= 50 for i in range(100)]
ajuste = treino.ajustar(X, y)
assert ajuste["coeficientes"][0] > 0, ajuste
assert modelo_risco.probabilidade(ajuste, [90.0]) > 0.9 > 0.1 > modelo_risco.probabilidade(ajuste, [10.0])
real = [i % 8 == 0 for i in range(1000)]
partes = treino.dobras(real)
assert sorted(i for p in partes for i in p) == list(range(1000)) and [len(p) for p in partes] == [200] * 5
assert [sum(real[i] for i in p) for p in partes] == [25] * 5 and partes == treino.dobras(real)  # mesma divisão a cada treino

# as variáveis não podem vir do gabarito nem da resposta pronta do dataset (vazamento)
codigo = inspect.getsource(modelo_risco).lower()
assert "from desfechos_alunos" not in codigo and "join desfechos_alunos" not in codigo and "join indicadores_risco" not in codigo

# ---------- treinamento com o dataset inteiro ----------
banco.usar_esquema_de_teste("teste_modelo")  # esquema próprio, recriado vazio: não mexe nos dados de verdade
importar()
llm.avaliar = lambda contexto: {"nivel": "baixo", "comentario": "Comentário simulado.", "modelo": "fake", "_ctx": contexto}
SENHAS = {login: senha for login, _, senha, _ in LOGINS_PADRAO}
Espiada.app.config["SESSION_COOKIE_SECURE"] = False  # o cliente de teste fala HTTP
api = Espiada.app.test_client()


def entra(login):
    r = api.post("/api/login", json={"login": login, "senha": SENHAS[login]})
    assert r.status_code == 200, r.get_json()


assert modelo_risco.ativo() is None and modelo_risco.prever() == {}
entra("secretaria@simpa.test")
assert all(a["probabilidade"] is None for a in api.get("/api/alunos").get_json()[:20])  # sem modelo, sem porcentagem
assert api.get("/api/avaliacao").get_json()["modelo_treinado"] is None

r1 = treino.treinar()
m = r1["metricas"]
# com estes dados o modelo ordena melhor que as regras e o IC 95% do ganho fica todo acima de zero: entra em uso
assert r1["aprovado"] and r1["referencia"] == "regras" and modelo_risco.ativo()["id"] == r1["id"], m["ganho_auc"]
# validação cruzada: os 4020 alunos são provados (cada um por um modelo que não o viu) e a versão aprende com todos
assert m["teste"] == {"alunos": 4020, "evasoes": 505, "dobras": 5} and m["treino"] == {"alunos": 4020, "evasoes": 505}, m["teste"]
assert 0 < m["ganho_auc"]["ic"][0] < m["ganho_auc"]["valor"] and m["modelo"]["auc"] > m["regras"]["auc"], m["ganho_auc"]
assert m["ganho_auc"]["ic"][1] - m["ganho_auc"]["ic"][0] < 0.03, m["ganho_auc"]  # com todos na prova, a margem é estreita
assert 0.75 < m["modelo"]["auc"] < 0.85 and m["modelo"]["auc_ic"][1] - m["modelo"]["auc_ic"][0] < 0.05, m["modelo"]
assert m["brier"]["modelo"] < m["brier"]["taxa_geral"], m["brier"]  # melhor que prever a taxa geral para todos
assert len(m["calibracao"]) == 5
assert [g["previsto"] for g in m["calibracao"]] == sorted(g["previsto"] for g in m["calibracao"])

r2 = treino.treinar()  # mesmos dados: não há ganho, então a versão em uso continua a mesma
assert not r2["aprovado"] and r2["referencia"] == f"modelo v{r1['id']}" and modelo_risco.ativo()["id"] == r1["id"], r2["metricas"]["ganho_auc"]

# ---------- nível, porcentagem e regras duras ----------
previsoes = modelo_risco.prever()
lista = api.get("/api/alunos").get_json()
assert len(lista) == 4020 and {a["matricula"] for a in lista} <= set(previsoes)  # formados fora da lista
for a in lista:
    p = previsoes[a["matricula"]]
    assert a["probabilidade"] == p["probabilidade"] and a["risco_origem"] == "modelo", a
    assert a["risco"] == predicao.aplicar_regras_duras(a, p["nivel"])[0], a
    if a["freq"] < predicao.FREQ_CORTE and a["registros"] >= predicao.HISTORICO_MINIMO:
        assert a["risco"] == "alto", a  # frequência baixa força alto, seja qual for a porcentagem
    if a["registros"] < predicao.HISTORICO_MINIMO:
        assert a["risco"] != "alto", a  # histórico curto nunca chega a alto

# a LLM só comenta: com modelo, o nível dela não muda o resultado
matricula = next(a["matricula"] for a in lista if a["risco"] == "alto" and a["freq"] >= predicao.FREQ_CORTE)
r = api.post(f"/api/alunos/{matricula}/predicao")
d = r.get_json()
assert r.status_code == 201 and d["risco"] == "alto" and d["nivel_llm"] == "baixo" and d["comentario"] == "Comentário simulado.", d
assert d["probabilidade"] == previsoes[matricula]["probabilidade"] and d["modelo_risco_id"] == r1["id"], d
h = api.get(f"/api/alunos/{matricula}/predicao").get_json()[0]
assert h["probabilidade"] == d["probabilidade"] and h["modelo_risco_id"] == r1["id"], h
av = api.get("/api/avaliacao").get_json()
assert av["modelo_treinado"]["id"] == r1["id"] and av["llm"]["alunos"] == 0  # comentário não conta como predição da LLM

# ---------- contexto da LLM: anonimizado e com o resultado do modelo ----------
aluno = alunos.buscar(matricula, {"perfil": "secretaria"})
contexto = predicao.entrada_llm(aluno, predicao.calcular_risco(aluno), "alto")
assert contexto["modelo_estatistico"] == {"nivel": "alto"} and matricula not in str(contexto) and aluno["nome"] not in str(contexto)

# ---------- quem vê a porcentagem ----------
api.post("/api/logout")
entra("aluno@simpa.test")
meu = api.get("/api/alunos").get_json()
assert len(meu) == 1 and "probabilidade" not in meu[0] and meu[0]["risco"] in predicao.NIVEIS, meu
assert "probabilidade" not in api.get(f"/api/alunos/{meu[0]['matricula']}").get_json()
api.post(f"/api/logout")
entra("secretaria@simpa.test")
api.post(f"/api/alunos/{meu[0]['matricula']}/predicao")
api.post("/api/logout")
entra("aluno@simpa.test")
url = f"/api/alunos/{meu[0]['matricula']}/predicao"
assert all("probabilidade" not in h for h in api.get(url).get_json())

# a porcentagem também não pode sair pelo comentário da LLM
enviados, avaliar_simulado = [], llm.avaliar
def avaliar_espiao(contexto):
    enviados.append(contexto)
    return avaliar_simulado(contexto)
llm.avaliar = avaliar_espiao
api.post("/api/logout")
entra("secretaria@simpa.test")
api.post(url)
llm.avaliar = avaliar_simulado
assert enviados[0]["modelo_estatistico"] == {"nivel": meu[0]["risco"]}, enviados  # a LLM só recebe o nível
assert "chance" not in str(enviados) and "probabilidade" not in str(enviados)
antiga = {"risco": "baixo", "score": 0, "comentario": "Modelo indica 5% de risco.", "origem": "llm",
          "probabilidade": .05, "modelo_risco_id": r1["id"]}  # como era gravada até o prompt 2
predicao.salvar(meu[0]["matricula"], antiga)
predicao.salvar(meu[0]["matricula"], antiga | {"comentario": "Só regras e LLM.", "probabilidade": None, "modelo_risco_id": None})
assert [h["comentario_predicao"] for h in api.get(url).get_json()][1] == "Modelo indica 5% de risco."  # a equipe vê
api.post("/api/logout")
entra("aluno@simpa.test")
assert [h["comentario_predicao"] for h in api.get(url).get_json()][:3] == ["Só regras e LLM.", None, "Comentário simulado."]
api.post("/api/logout")
entra("professor@simpa.test")
assert all(a["probabilidade"] is not None for a in api.get("/api/alunos").get_json())
assert api.get("/api/avaliacao").status_code == 403

# ---------- tendência de nota e frequência: semestre escondido, previsto e só depois comparado ----------
assert tendencia.semestre_rotulo(2026 * 2 + 1) == "2026.1" and tendencia.semestre_rotulo(2026 * 2 + 2) == "2026.2"
assert [tendencia.direcao(70, v) for v in (72, 72.1, 67.9)] == ["estável", "sobe", "desce"]
feitos = [{"ordem": 1, "nota": 60.0, "frequencia": 80.0, "reprovacoes": 1}, {"ordem": 2, "nota": 70.0, "frequencia": 90.0, "reprovacoes": 0}]
assert tendencia.calcular_variaveis(feitos) == [70, 65, 10, 90, 85, 10, 0, 2]
reta = tendencia.ajustar([[float(i)] for i in range(50)], [2.0 * i + 10 for i in range(50)])
assert abs(tendencia.prever_valor(reta, [20.0]) - 50) < 0.5  # aprende uma reta conhecida (a penalidade puxa pouco)
tr, te = tendencia.dividir([f"A{i}" for i in range(1000)])
assert not tr & te and len(te) == 200 and (tr, te) == tendencia.dividir([f"A{i}" for i in range(1000)])
codigo = inspect.getsource(tendencia).lower()
assert "join desfechos_alunos" not in codigo and "from desfechos_alunos" not in codigo and "join indicadores_risco" not in codigo
assert "avaliacao" not in codigo  # nem o gabarito de evasão (avaliacao.gabarito): a tendência não depende dele

t = tendencia.avaliar()
historicos = tendencia._historicos()
i_tr, i_te = tendencia.dividir(historicos)
assert t["alunos_teste"] == sum(len(historicos[m][1]) > 1 for m in i_te) > 500 and t["alunos_treino"] > 2000
for a in tendencia.ALVOS:
    d = t["alvos"][a]
    assert d["aprovado"] and d["modelo"]["erro_medio"] < d["repetir_anterior"]["erro_medio"], d  # erra menos que repetir
    assert 0 < d["ganho"]["ic"][0] <= d["ganho"]["valor"] <= d["ganho"]["ic"][1], d["ganho"]
assert all(p["semestre"] == "2026.1" for p in t["por_periodo"]) and sum(p["alunos"] for p in t["por_periodo"]) == t["alunos_teste"]
# dois passos (semestre depois do que está em curso): dois semestres escondidos, previsto contra o real
dp = tendencia.avaliar_dois_passos()
assert dp["alunos"] == sum(len(historicos[m][1]) > 2 for m in i_te) > 300, dp
for a in tendencia.ALVOS:
    assert dp[a]["erro_medio"] < dp[a]["erro_repetir"] and abs(dp[a]["previsto"] - dp[a]["real"]) < 2, dp[a]
px = tendencia.previsao_proximo()
assert px["semestre"] == "2027.1" and sorted(px["por_periodo"]) == list(range(3, 9)), px  # sem quem conclui agora
assert px["geral"]["alunos"] == sum(g["alunos"] for g in px["por_periodo"].values())

r = api.get(f"/api/alunos/{api.get('/api/alunos').get_json()[0]['matricula']}")  # professor: a ficha traz a previsão
assert r.status_code == 200 and "tendencia" in r.get_json()
api.post("/api/logout")
entra("secretaria@simpa.test")
com_historico = next(m for m, h in historicos.items() if len(h[1]) > 2)
p = api.get(f"/api/alunos/{com_historico}").get_json()["tendencia"]
assert p["semestre"] == "2026.2" and p["em_curso"] and p["nota"]["metodo"] == "modelo" and 0 <= p["nota"]["previsto"] <= 100, p
assert p["nota"]["anterior"] == round(historicos[com_historico][1][-1]["nota"], 1), p
print("ok: treinamento do modelo funciona")
