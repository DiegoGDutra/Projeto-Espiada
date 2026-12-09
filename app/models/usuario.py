"""Usuários do sistema (tabela usuario): cadastro com validação e conferência de senha."""
import re

from werkzeug.security import check_password_hash, generate_password_hash

from models.banco import ErroModelo, consultar, transacao

EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
SENHA_FORTE = re.compile(r"(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9]).{8,}")


def buscar(login):
    """O usuário (com o nome do aluno decifrado), ou None."""
    achado = consultar("""SELECT u.*, coalesce(a.nome_sintetico, u.nome) AS nome
                            FROM usuario u LEFT JOIN alunos a USING (aluno_id) WHERE u.login = %s""", login)
    return achado[0] if achado else None


def autenticar(login, senha):
    """O usuário se login e senha conferem, senão None."""
    u = buscar(login)
    return u if u and check_password_hash(u["senha_hash"], str(senha)) else None


def validar_senha(senha):
    if not SENHA_FORTE.fullmatch(str(senha)):
        raise ErroModelo(400, "senha precisa de 8+ caracteres com maiúscula, minúscula, número e caractere especial")


def trocar_senha(login, senha):
    """Grava a senha nova (já conferido quem pede: código do e-mail). Códigos de login pendentes deixam de valer."""
    validar_senha(senha)
    with transacao() as con:
        con.execute("UPDATE usuario SET senha_hash = %s WHERE login = %s", (generate_password_hash(str(senha)), login))
        con.execute("DELETE FROM codigo_mfa WHERE login = %s", (login,))


def validar_email_mfa(email):
    """E-mail de verificação (MFA) normalizado; vazio vira None (login só com a senha)."""
    email = str(email or "").strip().lower()
    if email and (len(email) > 254 or not EMAIL.fullmatch(email)):
        raise ErroModelo(400, "e-mail de verificação inválido")
    return email or None


def criar(login, perfil, nome, senha, vinculo=None, email_mfa=None):
    """Valida e grava um usuário. vinculo = matrícula do aluno ou docente_id do professor. Com email_mfa, o login
    passa a pedir também um código mandado para esse e-mail."""
    login = str(login).strip().lower()
    if not EMAIL.fullmatch(login):
        raise ErroModelo(400, "login deve ser um e-mail")
    email_mfa = validar_email_mfa(email_mfa)
    validar_senha(senha)
    aluno_id = docente_id = None
    if perfil == "aluno":
        achado = consultar("SELECT aluno_id FROM alunos WHERE codigo_cifrado = cifrar(%s)", str(vinculo))
        if not achado:
            raise ErroModelo(400, "vinculo deve ser a matrícula de um aluno existente")
        aluno_id = achado[0]["aluno_id"]
    elif perfil == "professor":
        achado = consultar("SELECT docente_id FROM docentes WHERE docente_id::text = %s", str(vinculo))
        if not achado:
            raise ErroModelo(400, "vinculo deve ser o docente_id de um docente existente")
        docente_id = achado[0]["docente_id"]
    try:
        with transacao() as con:  # perfil inválido ou vínculo/login repetido: o banco recusa
            con.execute("""INSERT INTO usuario (login, perfil, nome, senha_hash, aluno_id, docente_id, email_mfa)
                           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                        (login, perfil, "" if aluno_id else nome, generate_password_hash(str(senha)), aluno_id,
                         docente_id, email_mfa))  # o nome do aluno já está cifrado na tabela dele
    except ErroModelo as e:
        if e.status == 409:  # a mensagem do banco ("duplicate key...") não diz nada para quem usa a tela
            raise ErroModelo(409, "já existe um usuário com esse e-mail, ou esse aluno/docente já tem login") from e
        raise
    return {"login": login, "perfil": perfil, "nome": nome, "aluno_id": aluno_id, "docente_id": docente_id,
            "email_mfa": email_mfa}


LISTA_MAX = 200  # linhas que a tela recebe por busca


def listar(busca="", perfil=None):
    """Usuários com o vínculo (matrícula do aluno ou docente_id do professor), filtrados por perfil e por e-mail ou nome.
    Devolve o total encontrado e as primeiras LISTA_MAX linhas."""
    linhas = consultar("""
        SELECT u.login, coalesce(a.nome_sintetico, u.nome) AS nome, u.perfil, u.ativo, u.email_mfa,
               a.codigo_academico AS matricula, u.docente_id,
               count(*) OVER () AS total
          FROM usuario u LEFT JOIN alunos a USING (aluno_id)
         WHERE (%s::text IS NULL OR u.perfil = %s)
           AND (%s = '' OR strpos(lower(u.login), %s) > 0 OR strpos(lower(coalesce(a.nome_sintetico, u.nome)), %s) > 0)
         ORDER BY u.perfil DESC, u.login LIMIT %s""", perfil, perfil, busca, busca, busca, LISTA_MAX)
    total = linhas[0]["total"] if linhas else 0
    for l in linhas:
        del l["total"]
    return {"total": total, "linhas": linhas}


def ativo(login):
    """Se o login existe e está ativo (o app confere a cada chamada: quem foi desativado cai na hora)."""
    achado = consultar("SELECT ativo FROM usuario WHERE login = %s", login)
    return bool(achado and achado[0]["ativo"])


def definir_ativo(login, valor, quem):
    """Desativa ou reativa um acesso. Ninguém desativa a si mesmo (a secretaria ficaria sem quem a reative)."""
    if type(valor) is not bool:
        raise ErroModelo(400, "ativo deve ser true ou false")
    if login == quem and not valor:
        raise ErroModelo(400, "você não pode desativar o próprio acesso")
    with transacao() as con:
        achado = con.execute("UPDATE usuario SET ativo = %s WHERE login = %s RETURNING login, nome, perfil, ativo",
                             (valor, login)).fetchall()
    if not achado:
        raise ErroModelo(404, "usuário não encontrado")
    return achado[0]


def email_mfa(login):
    achado = consultar("SELECT email_mfa FROM usuario WHERE login = %s", login)
    return achado[0]["email_mfa"] if achado else None


def definir_email_mfa(login, email):
    """Cadastra, troca ou tira (vazio) o e-mail de verificação. Vale a partir do próximo login."""
    email = validar_email_mfa(email)
    with transacao() as con:
        achado = con.execute("UPDATE usuario SET email_mfa = %s WHERE login = %s RETURNING login",
                             (email, login)).fetchone()
    if not achado:
        raise ErroModelo(404, "usuário não encontrado")
    return {"login": login, "email_mfa": email}
