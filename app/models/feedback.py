"""Comentários do aluno sobre o curso ou a instituição (tabela feedback)."""
from models import alunos
from models.banco import consultar, transacao


def registrar(matricula, alvo, comentarios=None, avaliacao_curso=None):
    with transacao() as con:  # alvo fora de curso/instituição ou nota fora de 1 a 5: o banco recusa
        novo_id = con.execute("""
            INSERT INTO feedback (aluno_id, alvo, comentarios, avaliacao_curso)
            SELECT aluno_id, %s, %s, %s FROM alunos WHERE codigo_cifrado = cifrar(%s)
            RETURNING feedback_id""", (alvo, comentarios, avaliacao_curso, matricula)).fetchone()
    alunos.limpar_cache()  # avaliação 1 ou 2 conta como reclamação na lista de alunos
    return consultar("SELECT * FROM feedback WHERE feedback_id = %s", novo_id["feedback_id"])[0]


def listar(matricula):
    """Feedbacks do aluno, do mais novo para o mais antigo."""
    return consultar("""
        SELECT f.feedback_id, f.alvo, f.avaliacao_curso, f.comentarios, f.criado_em
          FROM feedback f JOIN alunos a USING (aluno_id)
         WHERE a.codigo_cifrado = cifrar(%s) ORDER BY f.feedback_id DESC""", matricula)
