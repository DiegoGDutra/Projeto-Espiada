"""Relatórios por curso, por turma e por aluno, em JSON (a tela mostra e imprime em PDF) e em CSV.

Cada relatório é {"titulo", "resumo": [(rótulo, valor)], "colunas": [(chave, título)], "linhas": [...]}.
O aluno só pede o próprio relatório, que mostra o nível sem a porcentagem. Professor: só as próprias turmas.
"""
from datetime import datetime, timezone

from models import academico, alunos, modelo_risco, predicao
from models.banco import ErroModelo

ROTULO = {"baixo": "baixo", "medio": "médio", "alto": "alto"}


def _riscos(lista):
    """{matricula: risco atual} dos alunos da lista (resumos de alunos.listar/buscar), como as telas mostram."""
    ultimas = predicao.ultimas_por_aluno()
    previsoes = modelo_risco.prever([a["matricula"] for a in lista])
    return {a["matricula"]: predicao.risco_atual(a, ultimas.get(a["matricula"]), previsoes.get(a["matricula"]))
            for a in lista}


def _pct(risco):
    return None if risco["probabilidade"] is None else round(risco["probabilidade"] * 100)


def _gerado():
    return ("Gerado em (UTC)", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"))


def _contagem(riscos):
    return [(f"Risco {ROTULO[n]}", sum(r["risco"] == n for r in riscos)) for n in predicao.NIVEIS]


def curso(usuario):
    """Todos os alunos que o usuário pode ver, com indicadores e risco."""
    lista = alunos.listar(usuario)
    riscos = _riscos(lista)
    linhas = [{"matricula": a["matricula"], "nome": a["nome"], "periodo": a["periodo"], "situacao": a["situacao"],
               "nota": a["nota"], "freq": a["freq"], "reprovacoes": a["reprovacoes"],
               "risco": ROTULO[riscos[a["matricula"]]["risco"]], "chance": _pct(riscos[a["matricula"]])}
              for a in lista]
    cursos = sorted({a["curso"] for a in lista})
    return {"titulo": "Relatório do curso" + (f": {', '.join(cursos)}" if cursos else ""),
            "resumo": [("Alunos", len(lista)), *_contagem(riscos.values()), _gerado()],
            "colunas": [("matricula", "Matrícula"), ("nome", "Nome"), ("periodo", "Período"),
                        ("situacao", "Situação"), ("nota", "Nota média"), ("freq", "Frequência (%)"),
                        ("reprovacoes", "Reprovações"), ("risco", "Risco"), ("chance", "Chance de evasão (%)")],
            "linhas": _para_leitura(linhas)}


def turma(turma_id, usuario):
    """Alunos da turma com nota, frequência e situação nela, e o risco atual de cada um. Professor: só as dele."""
    t = academico.turma(turma_id)
    if not t:
        raise ErroModelo(404, "turma não encontrada")
    if usuario["perfil"] == "professor" and t["docente_id"] != usuario["docente_id"]:
        raise ErroModelo(403, "sem permissão: turma de outro professor")
    registros = academico.registros_da_turma(turma_id)
    resumos = {a["matricula"]: a for a in alunos.listar({"perfil": "secretaria"})
               if a["matricula"] in {r["matricula"] for r in registros}}
    riscos = _riscos(list(resumos.values()))
    for r in registros:
        risco = riscos.get(r["matricula"])  # formado não está na lista e não tem risco
        r["risco"] = ROTULO[risco["risco"]] if risco else "Formado"
        r["chance"] = _pct(risco) if risco else None
    notas = [r["nota"] for r in registros if r["nota"] is not None]
    freqs = [r["frequencia"] for r in registros if r["frequencia"] is not None]

    def media(valores):
        return round(sum(valores) / len(valores), 1) if valores else None

    return {"titulo": f"Relatório da turma {t['codigo_turma']}: {t['disciplina']}",
            "resumo": [("Docente", t["docente"]), ("Semestre", t["semestre"]), ("Turno", t["turno"]),
                       ("Alunos", len({r["matricula"] for r in registros})), ("Nota média", media(notas)), ("Frequência média (%)", media(freqs)),
                       ("Aprovados", sum(r["situacao"] == "APROVADO" for r in registros)),
                       ("Reprovados", sum(r["situacao"].startswith("REPROVADO") for r in registros)),
                       *_contagem(riscos.values()), _gerado()],
            "colunas": [("matricula", "Matrícula"), ("nome", "Nome"), ("tentativa", "Tentativa"), ("nota_n1", "N1"),
                        ("nota_n2", "N2"), ("nota_projeto", "Projeto"), ("nota", "Nota"),
                        ("frequencia", "Frequência (%)"), ("situacao", "Situação"), ("risco", "Risco"),
                        ("chance", "Chance de evasão (%)")],
            "linhas": _para_leitura(registros)}


AVALIACOES = ("nota_n1", "nota_n2", "nota_projeto")
# códigos do banco viram palavras (os mesmos rótulos da ficha do aluno)
SITUACOES = {"APROVADO": "Aprovado", "EM_CURSO": "Em curso", "REPROVADO_NOTA": "Reprovado por nota",
             "REPROVADO_FREQUENCIA": "Reprovado por frequência", "ATIVO": "Ativo", "FORMADO": "Formado"}


def _situacao(codigo):
    return SITUACOES.get(codigo) or (codigo or "").replace("_", " ").capitalize() or None


def _para_leitura(linhas):
    """Situação em palavras e prova ou projeto sem nota como "Não realizado" (na tela, no PDF e no CSV)."""
    for linha in linhas:
        linha["situacao"] = _situacao(linha.get("situacao"))
        for campo in AVALIACOES:
            if campo in linha and linha[campo] is None:
                linha[campo] = "Não realizado"
    return linhas


def aluno(resumo, usuario):
    """Relatório de desempenho de um aluno (resumo: alunos.buscar já conferido). É também o relatório final que o
    aluno baixa para si."""
    risco = _riscos([resumo])[resumo["matricula"]]
    disciplinas = alunos.disciplinas(resumo["matricula"])
    for d in disciplinas:
        d["nota"] = d["nota_final"] if d["nota_final"] is not None else d["nota_parcial"]
    nivel = f"{ROTULO[risco['risco']]}" + ("" if _pct(risco) is None else f" ({_pct(risco)}%)")
    return {"titulo": f"Relatório de desempenho: {resumo['nome']}",
            "resumo": [("Matrícula", resumo["matricula"]), ("Curso", resumo["curso"]), ("Período", resumo["periodo"]),
                       ("Situação", _situacao(resumo["situacao"])), ("Nota média", resumo["nota"]),
                       ("Frequência média (%)", resumo["freq"]), ("Reprovações", resumo["reprovacoes"]),
                       ("Risco de evasão", ROTULO[risco["risco"]] if usuario["perfil"] == "aluno" else nivel),
                       _gerado()],
            "colunas": [("semestre", "Semestre"), ("disciplina", "Disciplina"), ("tentativa", "Tentativa"),
                        ("nota_n1", "N1"), ("nota_n2", "N2"), ("nota_projeto", "Projeto"), ("nota", "Nota"),
                        ("frequencia_percentual", "Frequência (%)"), ("situacao", "Situação")],
            "linhas": _para_leitura(disciplinas)}

