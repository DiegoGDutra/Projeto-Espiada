"""Verificação em duas etapas (MFA) por e-mail. Só vale para quem tem e-mail de verificação cadastrado
(usuario.email_mfa): depois da senha certa, o login manda um código de 6 dígitos para esse e-mail e só abre a sessão
quando o código volta. Sem e-mail cadastrado, o login é só com a senha.

O código vale VALIDADE_MIN minutos e TENTATIVAS_MAX tentativas; no banco fica só o hash dele (tabela codigo_mfa).
Envio por SMTP: SMTP_HOST, SMTP_PORTA (padrão 587, com STARTTLS), SMTP_USUARIO, SMTP_SENHA e SMTP_REMETENTE.
Sem SMTP_HOST (desenvolvimento), o código sai no log do servidor, para o login não travar por falta de e-mail.
"""
import logging
import os
import secrets
import smtplib
from email.message import EmailMessage

from werkzeug.security import check_password_hash, generate_password_hash

from models.banco import ErroModelo, consultar, transacao

VALIDADE_MIN = 10
TENTATIVAS_MAX = 5
AGORA = "to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS')"
log = logging.getLogger(__name__)


def mascarar(email):
    """d****@gmail.com: a tela mostra para onde foi o código sem expor o e-mail inteiro."""
    nome, dominio = email.split("@", 1)
    return f"{nome[0]}{'*' * max(1, len(nome) - 1)}@{dominio}"


def enviar(destino, codigo):
    host = os.environ.get("SMTP_HOST")
    if not host:
        log.warning("SMTP não configurado (só desenvolvimento): código de verificação para %s: %s",
                    mascarar(destino), codigo)
        return
    msg = EmailMessage()
    msg["Subject"] = "Espiada: código de verificação"
    msg["From"] = os.environ.get("SMTP_REMETENTE") or os.environ.get("SMTP_USUARIO")
    msg["To"] = destino
    msg.set_content(f"Seu código de acesso ao Espiada é {codigo}.\n\nEle vale por {VALIDADE_MIN} minutos. "
                    "Se não foi você que tentou entrar, ignore este e-mail e troque a sua senha.")
    try:
        with smtplib.SMTP(host, int(os.environ.get("SMTP_PORTA") or 587), timeout=10) as smtp:
            smtp.starttls()
            if os.environ.get("SMTP_USUARIO"):
                smtp.login(os.environ["SMTP_USUARIO"], os.environ.get("SMTP_SENHA", ""))
            smtp.send_message(msg)
    except (OSError, smtplib.SMTPException) as e:
        log.error("código de verificação não enviado para %s: %s", mascarar(destino), e)
        raise ErroModelo(502, "não foi possível enviar o código por e-mail; tente entrar de novo") from e


def iniciar(login, email):
    """Gera um código novo (o anterior deixa de valer), manda por e-mail e devolve o e-mail mascarado."""
    codigo = f"{secrets.randbelow(10 ** 6):06d}"
    with transacao() as con:
        con.execute("""
            INSERT INTO codigo_mfa (login, codigo_hash, expira_em)
            VALUES (%s, %s, to_char(now() AT TIME ZONE 'UTC' + make_interval(mins => %s), 'YYYY-MM-DD HH24:MI:SS'))
            ON CONFLICT (login) DO UPDATE SET codigo_hash = EXCLUDED.codigo_hash, expira_em = EXCLUDED.expira_em,
                                              tentativas = 0""", (login, generate_password_hash(codigo), VALIDADE_MIN))
    enviar(email, codigo)
    return mascarar(email)


def _apagar(login):
    with transacao() as con:
        con.execute("DELETE FROM codigo_mfa WHERE login = %s", (login,))


def conferir(login, codigo):
    """Nada se o código confere (e ele deixa de valer). Errado, vencido ou sem tentativas: ErroModelo 401."""
    # ponytail: duas tentativas ao mesmo tempo podem contar como uma; o bloqueio do login (auditoria) segura o resto
    achado = consultar(f"""SELECT codigo_hash, tentativas, expira_em < {AGORA} AS vencido
                             FROM codigo_mfa WHERE login = %s""", login)
    if not achado:
        raise ErroModelo(401, "nenhum código pendente; entre de novo com e-mail e senha")
    c = achado[0]
    if c["vencido"] or c["tentativas"] >= TENTATIVAS_MAX:
        _apagar(login)
        raise ErroModelo(401, "código vencido ou tentativas esgotadas; entre de novo com e-mail e senha")
    if check_password_hash(c["codigo_hash"], str(codigo).strip()):
        _apagar(login)
        return
    with transacao() as con:
        con.execute("UPDATE codigo_mfa SET tentativas = tentativas + 1 WHERE login = %s", (login,))
    restam = TENTATIVAS_MAX - c["tentativas"] - 1
    raise ErroModelo(401, f"código incorreto; {'resta 1 tentativa' if restam == 1 else f'restam {restam} tentativas'}"
                     if restam else "código incorreto; entre de novo com e-mail e senha")
