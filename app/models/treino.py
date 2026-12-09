"""Treinamento do modelo de risco: aprende os pesos com alunos de desfecho conhecido e prova o acerto por validação cruzada.

1. divide os alunos em 5 partes (mesma proporção de evasão em todas).
2. em 5 rodadas, aprende com 4 partes e prevê a que ficou de fora: cada aluno recebe uma chance de um modelo que não o viu.
3. compara essas chances com a referência (as regras ou o modelo ativo) em todos os alunos.
4. aprova apenas se o ganho de AUC for positivo em todo o intervalo de confiança de 95%.
5. a versão guardada aprende com todos os alunos (a prova mediu a receita, com 80% dos alunos em cada rodada).
O passo a passo está no readme.md, seção "Treinamento do modelo de risco".
"""
import functools
import math
import random

from models import alunos, avaliacao, modelo_risco, predicao
from models.banco import ErroModelo

SEMENTE = 2026             # mesma divisão a cada treino: o resultado pode ser reproduzido
PROPORCAO_TESTE = 0.2      # só a tendência de nota e frequência (tendencia.py) ainda separa alunos para o teste
DOBRAS = 5
REGULARIZACAO = 1.0        # penalidade L2: evita pesos exagerados
ITERACOES = 8              # passos do método de Newton, a regressão logística converge em poucos
REAMOSTRAGENS = 500        # bootstrap do intervalo de confiança do ganho
EVASOES_MINIMAS = 50       # com menos evasões que isso, não há exemplos suficientes para aprender


def _resolver(matriz, vetor):
    """Resolve o sistema linear por eliminação de Gauss com pivotamento."""
    n = len(vetor)
    m = [linha[:] + [v] for linha, v in zip(matriz, vetor)]
    for i in range(n):
        pivo = max(range(i, n), key=lambda l: abs(m[l][i]))
        m[i], m[pivo] = m[pivo], m[i]
        for l in range(i + 1, n):
            fator = m[l][i] / m[i][i]
            for c in range(i, n + 1):
                m[l][c] -= fator * m[i][c]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (m[i][n] - sum(m[i][c] * x[c] for c in range(i + 1, n))) / m[i][i]
    return x


def ajustar(valores, real):
    """Regressão logística com regularização, pelo método de Newton. Médias e desvios saem só dos dados recebidos."""
    colunas = list(zip(*valores))
    medias, desvios = [], []
    for coluna in colunas:
        presentes = [v for v in coluna if v is not None]
        media = sum(presentes) / len(presentes) if presentes else 0.0
        medias.append(media)
        desvios.append(math.sqrt(sum((v - media) ** 2 for v in presentes) / len(presentes)) or 1.0 if presentes else 1.0)
    linhas = [[1.0] + [0.0 if v is None else (v - m) / d for v, m, d in zip(x, medias, desvios)] for x in valores]
    p = len(linhas[0])
    b = [0.0] * p
    for _ in range(ITERACOES):
        hess, grad = [[0.0] * p for _ in range(p)], [0.0] * p
        for x, y in zip(linhas, real):
            chance = 1 / (1 + math.exp(-max(min(sum(c * v for c, v in zip(b, x)), 30), -30)))
            peso, erro = chance * (1 - chance), y - chance
            for i in range(p):
                grad[i] += erro * x[i]
                for j in range(i, p):
                    hess[i][j] += peso * x[i] * x[j]
        for i in range(p):
            for j in range(i):
                hess[i][j] = hess[j][i]
            if i:  # o intercepto não é penalizado
                hess[i][i] += REGULARIZACAO
                grad[i] -= REGULARIZACAO * b[i]
        b = [c + d for c, d in zip(b, _resolver(hess, grad))]
    return {"variaveis": list(modelo_risco.VARIAVEIS), "intercepto": b[0], "coeficientes": b[1:],
            "medias": medias, "desvios": desvios}


def dobras(real, k=DOBRAS, semente=SEMENTE):
    """k grupos de alunos (índices) com a mesma proporção de evasão em cada um."""
    rnd, saida = random.Random(semente), [[] for _ in range(k)]
    for classe in (True, False):
        grupo = [i for i, r in enumerate(real) if r == classe]
        rnd.shuffle(grupo)
        for j, i in enumerate(grupo):
            saida[j % k].append(i)
    return saida


def fora_da_dobra(valores, real):
    """Chance de cada aluno prevista por um modelo que não o viu: em 5 rodadas, aprende com 4 partes e prevê a quinta."""
    chances = [0.0] * len(real)
    for fora in dobras(real):
        separados = set(fora)
        dentro = [i for i in range(len(real)) if i not in separados]
        pesos = ajustar([valores[i] for i in dentro], [real[i] for i in dentro])
        for i in fora:
            chances[i] = modelo_risco.probabilidade(pesos, valores[i])
    return chances


def _ganho(novo, referencia, real):
    """Diferença de AUC (novo, referência) nos mesmos alunos, com IC de 95% por bootstrap pareado."""
    rnd, n, difs = random.Random(SEMENTE), len(real), []
    while len(difs) < REAMOSTRAGENS:
        amostra = [rnd.randrange(n) for _ in range(n)]
        r = [real[i] for i in amostra]
        if any(r) and not all(r):
            difs.append(avaliacao.auc([novo[i] for i in amostra], r) - avaliacao.auc([referencia[i] for i in amostra], r))
    difs.sort()
    return {"valor": round(avaliacao.auc(novo, real) - avaliacao.auc(referencia, real), 3),
            "ic": [round(difs[int(0.025 * REAMOSTRAGENS)], 3), round(difs[int(0.975 * REAMOSTRAGENS)], 3)]}


def _medidas(niveis, pontos, real):
    bloco = avaliacao.bloco(niveis, real, pontos)
    del bloco["roc"]
    ordem = [predicao.NIVEIS.index(n) for n in niveis]
    return bloco | {"auc_nivel": avaliacao.auc(ordem, real), "auc_nivel_ic": avaliacao.ic_auc(ordem, real)}


def _calibracao(chances, real, grupos=5):
    """Compara a chance prevista com a evasão real em grupos de mesmo tamanho, do menor risco ao maior."""
    ordem = sorted(range(len(real)), key=lambda i: chances[i])
    saida = []
    for g in range(grupos):
        parte = ordem[g * len(ordem) // grupos:(g + 1) * len(ordem) // grupos]
        saida.append({"alunos": len(parte), "previsto": round(sum(chances[i] for i in parte) / len(parte), 3),
                      "real": round(sum(real[i] for i in parte) / len(parte), 3)})
    return saida


def _dados_de_treino():
    """(matrículas em ordem, evadiu?, variáveis, resumo por matrícula): a mesma ordem gera a mesma divisão."""
    evadiu, dados = avaliacao.gabarito(), modelo_risco.variaveis()
    resumo = {a["matricula"]: a for a in alunos.listar({"perfil": "secretaria"})}
    matriculas = sorted(m for m in evadiu if m in dados and m in resumo)
    return matriculas, [evadiu[m] for m in matriculas], [dados[m] for m in matriculas], resumo


@functools.lru_cache(maxsize=2)
def _fora_da_dobra_guardado(modelo_id, auc_guardada):
    matriculas, real, valores, resumo = _dados_de_treino()
    chances = fora_da_dobra(valores, real)
    if avaliacao.auc(chances, real) != auc_guardada:
        return None
    return [{"aluno": resumo[m], "evadiu": r, "chance": c} for m, r, c in zip(matriculas, real, chances)]


def alunos_previstos_fora(modelo):
    """Todos os alunos com a chance que receberam na validação cruzada (de um modelo que não os viu):
    [{aluno, evadiu, chance}]. Refaz as rodadas e confere se elas reproduzem a AUC guardada. Se os dados mudaram desde
    o treino, devolve None em vez de medir com chances que não são as da prova. Fica em memória por versão."""
    return _fora_da_dobra_guardado(modelo["id"], modelo["metricas"]["modelo"]["auc"])


def treinar():
    """Treina, prova por validação cruzada e guarda uma nova versão. Devolve {id, aprovado, referencia, metricas}."""
    matriculas, real, valores, resumo = _dados_de_treino()
    if min(sum(real), len(real) - sum(real)) < EVASOES_MINIMAS:
        raise ErroModelo(400, f"são necessários pelo menos {EVASOES_MINIMAS} alunos que evadiram e {EVASOES_MINIMAS} que ficaram")
    chances = fora_da_dobra(valores, real)  # a prova: cada aluno previsto por um modelo que não o viu
    todos = [resumo[m] for m in matriculas]
    niveis = [predicao.aplicar_regras_duras(a, modelo_risco.nivel(c))[0] for a, c in zip(todos, chances)]
    regras = [predicao.calcular_risco(a) for a in todos]
    atual = modelo_risco.ativo()
    if atual:
        # a versão em uso já viu estes alunos (aprendeu com todos): a comparação a favorece, então a troca é cautelosa
        referencia = f"modelo v{atual['id']}"
        pontos_ref = [modelo_risco.probabilidade(atual["pesos"], v) for v in valores]
    else:
        referencia, pontos_ref = "regras", [r["score"] for r in regras]
    ganho = _ganho(chances, pontos_ref, real)
    aprovado = ganho["ic"][0] > 0
    base = sum(real) / len(real)
    metricas = {
        "treino": {"alunos": len(real), "evasoes": sum(real)},  # a versão guardada aprende com todos
        "teste": {"alunos": len(real), "evasoes": sum(real), "dobras": DOBRAS},  # e todos são provados, fora da dobra
        "modelo": _medidas(niveis, chances, real),
        "regras": _medidas([r["risco"] for r in regras], [r["score"] for r in regras], real),
        "referencia": referencia, "ganho_auc": ganho,
        "brier": {"modelo": round(sum((c - y) ** 2 for c, y in zip(chances, real)) / len(real), 4),
                  "taxa_geral": round(base * (1 - base), 4)},
        "calibracao": _calibracao(chances, real),
        "cortes": {"medio": modelo_risco.CORTE_MEDIO, "alto": modelo_risco.CORTE_ALTO},
    }
    pesos = ajustar(valores, real)
    return {"id": modelo_risco.salvar(pesos, metricas, aprovado), "aprovado": aprovado, "referencia": referencia,
            "metricas": metricas}
