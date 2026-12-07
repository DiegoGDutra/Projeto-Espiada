"""Estrutura acadêmica (cursos, disciplinas, docentes, turmas). Só leitura: vem do dataset."""
from models.banco import consultar

LISTAS = {
    "cursos": "SELECT * FROM cursos ORDER BY curso_id",
    "disciplinas": "SELECT * FROM disciplinas ORDER BY disciplina_id",
    "docentes": "SELECT * FROM docentes ORDER BY docente_id",
    "turmas": "SELECT * FROM turmas ORDER BY turma_id",
}


def listar(recurso, usuario):
    """Professor vê só as próprias turmas, as outras listas são iguais para todos."""
    if recurso == "turmas" and usuario["perfil"] == "professor":
        return consultar("SELECT * FROM turmas WHERE docente_id = %s ORDER BY turma_id", usuario["docente_id"])
    return consultar(LISTAS[recurso])


def turma(turma_id):
    """Turma com o nome da disciplina e do docente, ou None."""
    achadas = consultar("""
        SELECT t.turma_id, t.codigo_turma, t.docente_id, d.nome AS disciplina, dc.nome_sintetico AS docente,
               t.ano_letivo || '.' || t.semestre_letivo AS semestre, t.turno, t.modalidade
          FROM turmas t JOIN disciplinas d USING (disciplina_id) JOIN docentes dc USING (docente_id)
         WHERE t.turma_id = %s""", turma_id)
    return achadas[0] if achadas else None


def registros_da_turma(turma_id):
    """Notas e frequência de cada aluno na turma (uma linha por tentativa)."""
    return consultar("""
        SELECT a.codigo_academico AS matricula, a.nome_sintetico AS nome, r.tentativa, r.nota_n1, r.nota_n2,
               r.nota_projeto, coalesce(r.nota_final, r.nota_parcial) AS nota, r.frequencia_percentual AS frequencia,
               r.situacao
          FROM registros_academicos r JOIN matriculas_curso USING (matricula_curso_id) JOIN alunos a USING (aluno_id)
         WHERE r.turma_id = %s ORDER BY a.nome_sintetico, r.tentativa""", turma_id)
