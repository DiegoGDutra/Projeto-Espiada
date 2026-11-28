"""Relatórios: /api/relatorios/curso, /turma?turma=ID e /aluno?matricula=X. ?formato=csv baixa o CSV; sem ele,
devolve JSON, que a tela mostra e imprime em PDF (pelo próprio navegador)."""
from flask import Blueprint, Response, abort, jsonify, request, session

from controllers.alunos import aluno_visivel
from controllers.comum import exige
from models import estatistica, relatorio

bp = Blueprint("relatorios", __name__)


@bp.get("/api/relatorios/<tipo>")
def gerar(tipo):
    if tipo == "curso":
        exige("professor", "secretaria")
        rel, nome = relatorio.curso(session), "curso"
    elif tipo == "turma":
        exige("professor", "secretaria")
        turma = request.args.get("turma", "")
        if not turma.isascii() or not turma.isdigit() or len(turma) > 9:
            abort(400, "informe a turma (número)")
        rel, nome = relatorio.turma(int(turma), session), f"turma_{turma}"
    elif tipo == "aluno":  # o aluno pede o próprio; aluno_visivel barra os outros
        matricula = request.args.get("matricula", "")
        rel, nome = relatorio.aluno(aluno_visivel(matricula), session), f"aluno_{matricula}"
    else:
        abort(404, "relatório não encontrado")
    if request.args.get("formato") == "csv":
        corpo = estatistica.csv_de(rel["linhas"], rel["colunas"], rel["resumo"])
        return Response(corpo, mimetype="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="espiada_relatorio_{nome}.csv"'})
    return jsonify(rel)
