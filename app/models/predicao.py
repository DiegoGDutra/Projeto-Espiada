"""Risco de evasão: regras do cálculo, modelo treinado, comentário da LLM e histórico de predições (predicao_ia).

Com modelo treinado: a chance de evasão define o nível, as regras duras têm a palavra final e a LLM só comenta.
Sem modelo: pontuação por regras -> a LLM (Ollama) opina, sem se afastar muito do nível das regras -> regras duras.
Sem LLM disponível, a predição fica marcada com origem 'regras'. O funcionamento completo está no readme.md
(seção "Como o risco é calculado").
"""
import hashlib
import json
import re

from models import alunos, llm, modelo_risco, notificacao
from models.banco import ErroModelo, consultar, transacao

NIVEIS = ("baixo", "medio", "alto")
ROTULO = {"baixo": "baixo", "medio": "médio", "alto": "alto"}

FREQ_CORTE = 75          # frequência média abaixo disso força o risco "alto" (regra dura)
HISTORICO_MINIMO = 8     # registros acadêmicos mínimos para o aluno poder ser "alto" (um semestre tem 5)
LLM_PASSO_MAXIMO = 1     # quantos níveis a LLM pode se afastar do nível das regras (2 = sem limite)
FALHAS_SEGUIDAS_MAX = 3  # no recálculo em lote, a LLM falhar tantas vezes seguidas interrompe tudo

# (campo, regra, peso padrão, descrição). O peso em uso vem da tabela pesos_regras (aba Config.), o daqui é o padrão.
# Padrões revistos em 08/12/2026 nos alunos de treino do modelo: reprovação separa bem (22% de evasão com ela, 4% sem)
# e subiu para 2; distância quase não separa (14% contra 11%) e foi para 0. Nos alunos de teste, a AUC do nível foi de
# 0,723 para 0,758. Com esses pesos, 3 pontos só acontece com reclamação, e os cortes (2 e 4) seguem fixos.
REGRAS = [
    ("freq", lambda v: v < FREQ_CORTE, 2, f"Frequência abaixo de {FREQ_CORTE}%"),
    ("nota", lambda v: v < 60, 2, "Nota média abaixo de 60"),
    ("reprovacoes", lambda v: v > 0, 2, "Reprovações no histórico"),
    ("reclamacoes", lambda v: v > 0, 1, "Reclamações no feedback"),
    ("distancia", lambda v: v > 30, 0, "Mora a mais de 30 km do campus"),
]


PESO_MAXIMO = 5
_pesos = None  # cache dos pesos do banco: calcular_risco roda para 5000 alunos, zera ao salvar (app de um processo só)


def pesos():
    global _pesos
    if _pesos is None:
        _pesos = {linha["regra"]: linha["peso"] for linha in consultar("SELECT regra, peso FROM pesos_regras")}
    return _pesos


def listar_pesos():
    linhas = {linha["regra"]: linha for linha in consultar("SELECT * FROM pesos_regras")}
    return [{"regra": campo, "descricao": descricao, "padrao": padrao, "peso": linhas.get(campo, {}).get("peso", padrao),
             "alterado_por": linhas.get(campo, {}).get("alterado_por"),
             "alterado_em": linhas.get(campo, {}).get("alterado_em")}
            for campo, _, padrao, descricao in REGRAS]


def salvar_pesos(novos, login):
    """novos: {regra: peso inteiro de 0 a PESO_MAXIMO}. Só a secretaria (quem chama confere). Os cortes de nível
    (4 pontos = alto, 2 = médio) e as regras duras não mudam."""
    global _pesos
    validas = {campo for campo, *_ in REGRAS}
    if not isinstance(novos, dict) or not novos:
        raise ErroModelo(400, "envie os pesos como {regra: peso}")
    for regra, peso in novos.items():
        if regra not in validas:
            raise ErroModelo(400, f"regra desconhecida: {regra}")
        if type(peso) is not int or not 0 <= peso <= PESO_MAXIMO:
            raise ErroModelo(400, f"peso de {regra} deve ser um inteiro de 0 a {PESO_MAXIMO}")
    with transacao() as con:
        for regra, peso in novos.items():
            con.execute("""
                INSERT INTO pesos_regras (regra, peso, alterado_por, alterado_em)
                VALUES (%s, %s, %s, to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
                ON CONFLICT (regra) DO UPDATE
                   SET peso = EXCLUDED.peso, alterado_por = EXCLUDED.alterado_por, alterado_em = EXCLUDED.alterado_em""",
                        (regra, peso, login))
    _pesos = None
    return listar_pesos()


# ---------- regras ----------

def _limitar(nivel, piso, teto):
    """Mantém o nível entre o piso e o teto."""
    return NIVEIS[min(max(NIVEIS.index(nivel), NIVEIS.index(piso)), NIVEIS.index(teto))]


def limites_duros(aluno):
    """Piso e teto das regras duras, que valem acima da pontuação e da LLM.
    Histórico curto: no máximo "médio" (pouco dado para cravar "alto"). Frequência baixa: no mínimo "alto", ou
    "médio" se o histórico for curto (a regra do histórico vence). Campo sem dado não aplica a regra."""
    historico_curto = aluno.get("registros") is not None and aluno["registros"] < HISTORICO_MINIMO
    freq_baixa = aluno.get("freq") is not None and aluno["freq"] < FREQ_CORTE
    teto = "medio" if historico_curto else "alto"
    return (teto if freq_baixa else "baixo"), teto


def aplicar_regras_duras(aluno, nivel):
    """Devolve (nível final, frases que explicam o ajuste, lista vazia se não houve)."""
    piso, teto = limites_duros(aluno)
    final = _limitar(nivel, piso, teto)
    if final == nivel:
        return final, []
    if NIVEIS.index(final) > NIVEIS.index(nivel):
        return final, [f"Frequência abaixo de {FREQ_CORTE}%: risco no mínimo {ROTULO[final]}"]
    return final, [f"Menos de {HISTORICO_MINIMO} registros no histórico: risco limitado a {ROTULO[final]}"]


def calcular_risco(aluno):
    score, fatores = 0, []
    atuais = pesos()
    for campo, ruim, padrao, descricao in REGRAS:
        peso = atuais.get(campo, padrao)
        if aluno[campo] is None or not peso:
            continue  # sem dado, não conta nem a favor nem contra. Peso 0 desliga a regra, que sai da explicação
        negativo = ruim(aluno[campo])
        score += peso * negativo
        fatores.append({"descricao": descricao, "negativo": negativo})
    pontuacao = "alto" if score >= 4 else "medio" if score >= 2 else "baixo"
    risco, ajustes = aplicar_regras_duras(aluno, pontuacao)
    return {"risco": risco, "score": score, "fatores": fatores, "ajustes": ajustes}


# ---------- LLM ----------

def _por_semestre(matricula):
    """Nota média, frequência média e reprovações de cada semestre: a tendência que a LLM enxerga."""
    semestres = {}
    for d in alunos.disciplinas(matricula):
        s = semestres.setdefault(d["semestre"], {"notas": [], "freqs": [], "reprovacoes": 0})
        nota = d["nota_final"] if d["nota_final"] is not None else d["nota_parcial"]
        if nota is not None:
            s["notas"].append(nota)
        if d["frequencia_percentual"] is not None:
            s["freqs"].append(d["frequencia_percentual"])
        s["reprovacoes"] += d["situacao"].startswith("REPROVADO")

    def media(valores):
        return round(sum(valores) / len(valores), 1) if valores else None

    return [{"semestre": sem, "nota_media": media(s["notas"]), "frequencia_media": media(s["freqs"]),
             "reprovacoes": s["reprovacoes"]} for sem, s in sorted(semestres.items())]


# o que pode identificar alguém num comentário livre vira um marcador antes de ir para a LLM
_MASCARAS = [
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[e-mail]"),
    (re.compile(r"(?:https?://|www\.)\S+", re.I), "[link]"),
    (re.compile(r"\b[A-Za-z]{2,5}\d{3,}\b"), "[código]"),                    # matrícula (AES0001) e parecidos
    (re.compile(r"(?<!\w)\+?\(?\d[\d\s().-]{6,}\d(?!\w)"), None),             # telefone, CPF, RG: 8 ou mais dígitos
]


def mascarar(texto, nome=None):
    """Tira do texto livre e-mail, link, código de matrícula, números longos e o nome do próprio aluno.
    ponytail: nomes de outras pessoas passam, pegar todos pediria um reconhecedor de nomes (biblioteca nova)."""
    for padrao, marcador in _MASCARAS:
        texto = padrao.sub(lambda m: marcador or ("[número]" if sum(c.isdigit() for c in m.group()) >= 8 else m.group()),
                           texto)
    for parte in sorted({nome or "", *(nome or "").split()}, key=len, reverse=True):
        if len(parte) >= 3:  # "da", "de" ficam
            texto = re.sub(rf"\b{re.escape(parte)}\b", "[nome]", texto, flags=re.I)
    return texto


def entrada_llm(aluno, base, nivel_modelo=None):
    """Contexto enviado à LLM. Anonimizado: sem nome, matrícula, endereço ou outro identificador, só indicadores,
    resumo por semestre, comentários do aluno (texto livre, tratado como dado e mascarado), a pré-análise das regras e, se houver
    modelo treinado, o nível que ele definiu. A chance de evasão nunca entra: o aluno lê o comentário e não pode vê-la."""
    contexto = {
        "periodo_atual": aluno["periodo"],
        "indicadores": {
            "frequencia_media": aluno["freq"], "nota_media": aluno["nota"], "reprovacoes": aluno["reprovacoes"],
            "distancia_ate_o_campus_km": aluno["distancia"], "registros_academicos": aluno["registros"],
            "reclamacoes_no_feedback": aluno["reclamacoes"],
        },
        "por_semestre": _por_semestre(aluno["matricula"]),
        "feedback": [{"alvo": f["alvo"], "avaliacao": f["avaliacao"], "comentario": mascarar(f["comentario"] or "", aluno.get("nome"))[:300]}
                     for f in alunos.comentarios(aluno["matricula"])],
        "pre_analise_regras": {
            "nivel": base["risco"], "pontos": base["score"], "ajustes": base["ajustes"],
            "fatores_negativos": [f["descricao"] for f in base["fatores"] if f["negativo"]],
        },
    }
    if nivel_modelo:
        contexto["modelo_estatistico"] = {"nivel": nivel_modelo}
    return contexto


def hash_entrada(contexto, previsao=None):
    """Resumo da entrada, com modelo, versão do prompt e a previsão do modelo treinado (que fica fora do contexto da
    LLM, mas muda a predição guardada). Igual ao da última predição = nada mudou."""
    bruto = json.dumps({"modelo": llm.MODELO, "prompt": llm.PROMPT_VERSAO, "contexto": contexto,
                        "previsao": previsao and [previsao["modelo_id"], round(previsao["probabilidade"] * 100)]},
                       sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(bruto.encode("utf-8")).hexdigest()


def _decidir(aluno, base, nivel_llm):
    """Nível final: a LLM opina, mas só se afasta LLM_PASSO_MAXIMO níveis do das regras, depois as regras duras
    são aplicadas de novo. Devolve (nível, ajustes novos)."""
    ancora = NIVEIS.index(base["risco"])
    indice = min(max(NIVEIS.index(nivel_llm), ancora - LLM_PASSO_MAXIMO), ancora + LLM_PASSO_MAXIMO)
    return aplicar_regras_duras(aluno, NIVEIS[indice])


def analisar(matricula, aluno, forcar=True, avisar=True):
    """Gera e guarda a predição do aluno. aluno: o resumo de alunos.buscar(). Com modelo treinado, ele define o nível
    e a chance de evasão, e a LLM só escreve o comentário. Se a LLM falhar, guarda o cálculo sem comentário e devolve
    o motivo em "aviso". forcar=False reaproveita a última predição da LLM quando a entrada não mudou (é o que o
    recálculo em lote usa), o botão de gerar predição força. avisar=False deixa o aviso de alto risco para quem chamou
    (o lote manda um aviso só no fim)."""
    base = calcular_risco(aluno)
    previsao = modelo_risco.prever([matricula]).get(matricula)
    risco, ajustes = aplicar_regras_duras(aluno, previsao["nivel"]) if previsao else (base["risco"], base["ajustes"])
    contexto = entrada_llm(aluno, base, previsao and risco)
    entrada = hash_entrada(contexto, previsao)
    anterior = ultima(matricula)
    if not forcar and anterior and anterior["origem"] == "llm" and anterior["entrada_hash"] == entrada:
        return _como_resultado(anterior) | {"reaproveitada": True}
    resultado = {"risco": risco, "score": base["score"], "fatores": base["fatores"],
                 "ajustes": ajustes, "comentario": None, "origem": "regras", "modelo": None,
                 "nivel_regras": base["risco"], "nivel_llm": None,
                 "probabilidade": previsao and previsao["probabilidade"],
                 "modelo_risco_id": previsao and previsao["modelo_id"]}
    try:
        opiniao = llm.avaliar(contexto)
    except ErroModelo as e:
        resultado["aviso"] = e.mensagem
    else:
        if not previsao:  # sem modelo treinado, a LLM ainda pode mover o nível das regras
            risco, novos = _decidir(aluno, base, opiniao["nivel"])
            resultado.update(risco=risco, ajustes=list(dict.fromkeys(base["ajustes"] + novos)))
        resultado.update(comentario=opiniao["comentario"], origem="llm", modelo=opiniao["modelo"],
                         nivel_llm=opiniao["nivel"], prompt_versao=llm.PROMPT_VERSAO)
    salvar(matricula, resultado, entrada if resultado["origem"] == "llm" else None)
    if avisar and resultado["risco"] == "alto":
        notificacao.avisar_altos([matricula])
    return resultado


JUSTIFICATIVA_MAX = 1000


def alterar(matricula, aluno, nivel, justificativa, login):
    """Alteração manual do nível (secretaria ou professor da turma, quem chama confere o acesso). Vira uma linha nova
    com origem 'manual', que vale até alguém gerar outra predição. As regras duras continuam valendo: um nível fora
    do piso e do teto delas é recusado."""
    if nivel not in NIVEIS:
        raise ErroModelo(400, "nível inválido: use baixo, medio ou alto")
    justificativa = (justificativa or "").strip() if isinstance(justificativa, str) else ""
    if not justificativa:
        raise ErroModelo(400, "a justificativa é obrigatória")
    if len(justificativa) > JUSTIFICATIVA_MAX:
        raise ErroModelo(400, f"a justificativa passa de {JUSTIFICATIVA_MAX} caracteres")
    final, ajustes = aplicar_regras_duras(aluno, nivel)
    if final != nivel:
        raise ErroModelo(400, f"regra dura impede o nível {ROTULO[nivel]}: {ajustes[0]}")
    base = calcular_risco(aluno)
    resultado = {"risco": nivel, "score": base["score"], "fatores": base["fatores"], "ajustes": [],
                 "comentario": None, "origem": "manual", "modelo": None, "nivel_regras": base["risco"],
                 "nivel_llm": None, "probabilidade": None, "modelo_risco_id": None,
                 "alterada_por": login, "justificativa": justificativa}
    salvar(matricula, resultado)
    if nivel == "alto":
        notificacao.avisar_altos([matricula])
    return resultado


def recalcular_todos(forcar=False, ao_progredir=None):
    """Analisa todos os alunos. Quem não mudou desde a última análise da LLM é pulado (a não ser com forcar).
    Quem teve o nível alterado manualmente é sempre pulado: só uma predição pedida na ficha substitui a alteração.
    Confere o Ollama antes de começar (503 se estiver fora) e para se a LLM falhar várias vezes seguidas.
    ao_progredir(resumo) é chamada a cada aluno, para mostrar o andamento."""
    llm.verificar()
    todos = alunos.listar({"perfil": "secretaria"})
    manuais = {m for m, linha in ultimas_por_aluno().items() if linha["origem"] == "manual"}
    resumo = {"total": len(todos), "feitos": 0, "puladas": 0, "falhas": 0, "interrompido": False}
    seguidas, altos = 0, []
    for aluno in todos:
        if aluno["matricula"] in manuais:
            resumo["puladas"] += 1
            if ao_progredir:
                ao_progredir(dict(resumo))
            continue
        resultado = analisar(aluno["matricula"], aluno, forcar=forcar, avisar=False)
        if resultado["risco"] == "alto":
            altos.append(aluno["matricula"])
        if resultado.get("reaproveitada"):
            resumo["puladas"] += 1
        elif resultado.get("aviso"):
            resumo["falhas"] += 1
            seguidas += 1
        else:
            resumo["feitos"] += 1
            seguidas = 0
        if ao_progredir:
            ao_progredir(dict(resumo))
        if seguidas >= FALHAS_SEGUIDAS_MAX:
            resumo["interrompido"] = True
            break
    resumo["avisados"] = notificacao.avisar_altos(altos)  # um aviso só, no fim, com quem ainda não foi avisado em 24 h
    return resumo


# ---------- histórico ----------

def salvar(matricula, resultado, entrada_hash=None):
    """Cada cálculo vira uma linha nova no histórico (nada é sobrescrito)."""
    detalhes = json.dumps({c: resultado.get(c) for c in ("fatores", "ajustes", "nivel_regras", "nivel_llm", "prompt_versao")},
                          ensure_ascii=False)
    with transacao() as con:
        con.execute("""
            INSERT INTO predicao_ia (matricula_curso_id, nivel_risco, score, comentario_predicao, origem, modelo,
                                     entrada_hash, detalhes, probabilidade, modelo_risco_id, alterada_por, justificativa)
            SELECT matricula_curso_id, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
              FROM matriculas_curso JOIN alunos USING (aluno_id)
             WHERE codigo_cifrado = cifrar(%s)""",
                    (resultado["risco"], resultado["score"], resultado.get("comentario"),
                     resultado.get("origem", "regras"), resultado.get("modelo"), entrada_hash, detalhes,
                     resultado.get("probabilidade"), resultado.get("modelo_risco_id"),
                     resultado.get("alterada_por"), resultado.get("justificativa"), matricula))


def _linhas(matricula, limite=None):  # None = sem limite (LIMIT NULL)
    linhas = consultar("""
        SELECT p.predicao_id AS id, p.criado_em, p.nivel_risco AS risco, p.score, p.comentario_predicao,
               p.alterada_por, p.justificativa, p.origem, p.modelo, p.entrada_hash, p.detalhes,
               p.probabilidade, p.modelo_risco_id
          FROM predicao_ia p JOIN matriculas_curso USING (matricula_curso_id) JOIN alunos a USING (aluno_id)
         WHERE a.codigo_cifrado = cifrar(%s) ORDER BY p.predicao_id DESC LIMIT %s""", matricula, limite)
    for linha in linhas:
        linha["detalhes"] = json.loads(linha["detalhes"]) if linha["detalhes"] else None
    return linhas


def historico(matricula):
    return [{c: v for c, v in linha.items() if c != "entrada_hash"} for linha in _linhas(matricula)]


def historico_do_aluno(matricula):
    """Histórico como o próprio aluno pode ver: sem a porcentagem, sem quem alterou manualmente (login da equipe, a
    justificativa ele vê: revisão, art. 20 da LGPD) e sem o comentário antigo que podia citar a porcentagem. Até o
    prompt 2, a LLM recebia a chance de evasão, as linhas dessa época não têm "prompt_versao" nos detalhes."""
    linhas = [{c: v for c, v in linha.items() if c not in ("probabilidade", "alterada_por")} for linha in historico(matricula)]
    for linha in linhas:
        if linha["modelo_risco_id"] and not (linha["detalhes"] or {}).get("prompt_versao"):
            linha["comentario_predicao"] = None
    return linhas


def ultima(matricula):
    """Última predição do aluno (com o hash da entrada) ou None."""
    achadas = _linhas(matricula, 1)
    return achadas[0] if achadas else None


def ultimas_por_aluno():
    """Última predição de cada aluno que já tem alguma: {matricula: {risco, origem, ...}}. Uma consulta só."""
    linhas = consultar("""
        SELECT a.codigo_academico AS matricula, p.nivel_risco AS risco, p.origem, p.criado_em,
               p.probabilidade, p.modelo_risco_id
          FROM predicao_ia p JOIN matriculas_curso USING (matricula_curso_id) JOIN alunos a USING (aluno_id)
         WHERE p.predicao_id = (SELECT max(predicao_id) FROM predicao_ia
                                 WHERE matricula_curso_id = p.matricula_curso_id)""")
    return {linha["matricula"]: linha for linha in linhas}


def risco_atual(aluno, ultima_predicao, previsao=None):
    """Risco que as telas mostram: a alteração manual, se for a última predição, senão o do modelo treinado (com as
    regras duras), sem modelo, o da última predição guardada, sem nenhuma, o calculado pelas regras.
    previsao: item de modelo_risco.prever()."""
    if ultima_predicao and ultima_predicao["origem"] == "manual":
        return {"risco": aplicar_regras_duras(aluno, ultima_predicao["risco"])[0], "risco_origem": "manual",
                "probabilidade": None}
    if previsao:
        return {"risco": aplicar_regras_duras(aluno, previsao["nivel"])[0], "risco_origem": "modelo",
                "probabilidade": previsao["probabilidade"]}
    if ultima_predicao:
        return {"risco": ultima_predicao["risco"], "risco_origem": ultima_predicao["origem"],
                "probabilidade": ultima_predicao["probabilidade"]}
    return {"risco": calcular_risco(aluno)["risco"], "risco_origem": "regras", "probabilidade": None}


def _como_resultado(linha):
    detalhes = linha["detalhes"] or {}
    return {"risco": linha["risco"], "score": linha["score"], "fatores": detalhes.get("fatores", []),
            "ajustes": detalhes.get("ajustes", []), "comentario": linha["comentario_predicao"],
            "origem": linha["origem"], "modelo": linha["modelo"], "nivel_regras": detalhes.get("nivel_regras"),
            "nivel_llm": detalhes.get("nivel_llm"), "probabilidade": linha["probabilidade"],
            "modelo_risco_id": linha["modelo_risco_id"], "alterada_por": linha["alterada_por"],
            "justificativa": linha["justificativa"]}
