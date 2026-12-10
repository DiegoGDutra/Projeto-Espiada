"""Verificação em duas etapas (MFA) por e-mail. Só vale para quem tem e-mail de verificação cadastrado
(usuario.email_mfa): depois da senha certa, o login manda um código de 6 dígitos para esse e-mail e só abre a sessão
quando o código volta. Sem e-mail cadastrado, o login é só com a senha.

O mesmo código serve ao "esqueci minha senha" (finalidade "senha", tabela codigo_senha): vai para o e-mail de
verificação ou, sem ele, para o próprio login (que é um e-mail), e troca a senha em vez de abrir a sessão.

O código vale VALIDADE_MIN minutos e TENTATIVAS_MAX tentativas; no banco fica só o hash dele.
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

# finalidade -> tabela do código (nome fixo, nunca vindo de fora), assunto e texto do e-mail
FINALIDADES = {
    "login": ("codigo_mfa", "Espiada: código de verificação",
              "Seu código de acesso ao Espiada é {codigo}.\n\nEle vale por {min} minutos. "
              "Se não foi você que tentou entrar, ignore este e-mail e troque a sua senha."),
    "senha": ("codigo_senha", "Espiada: troca de senha",
              "Seu código para criar uma senha nova no Espiada é {codigo}.\n\nEle vale por {min} minutos. "
              "Se não foi você que pediu, ignore este e-mail: a sua senha continua a mesma."),
    "vincular": ("codigo_vinculo", "Espiada: confirme o e-mail de verificação",
                 "Seu código para ligar a verificação por e-mail no Espiada é {codigo}.\n\nEle vale por {min} minutos. "
                 "Se não foi você que pediu, ignore este e-mail."),
}


def mascarar(email):
    """d****@gmail.com: a tela mostra para onde foi o código sem expor o e-mail inteiro."""
    nome, dominio = email.split("@", 1)
    return f"{nome[0]}{'*' * max(1, len(nome) - 1)}@{dominio}"


def enviar(destino, codigo, finalidade="login"):
    _, assunto, texto = FINALIDADES[finalidade]
    host = os.environ.get("SMTP_HOST")
    if not host:
        log.warning("SMTP não configurado (só desenvolvimento): código (%s) para %s: %s",
                    finalidade, mascarar(destino), codigo)
        return
    msg = EmailMessage()
    msg["Subject"] = assunto
    msg["From"] = os.environ.get("SMTP_REMETENTE") or os.environ.get("SMTP_USUARIO")
    msg["To"] = destino
    msg.set_content(texto.format(codigo=codigo, min=VALIDADE_MIN))
    try:
        with smtplib.SMTP(host, int(os.environ.get("SMTP_PORTA") or 587), timeout=10) as smtp:
            smtp.starttls()
            if os.environ.get("SMTP_USUARIO"):
                smtp.login(os.environ["SMTP_USUARIO"], os.environ.get("SMTP_SENHA", ""))
            smtp.send_message(msg)
    except (OSError, smtplib.SMTPException) as e:
        log.error("código (%s) não enviado para %s: %s", finalidade, mascarar(destino), e)
        raise ErroModelo(502, "não foi possível enviar o código por e-mail. Tente de novo") from e


def iniciar(login, email, finalidade="login"):
    """Gera um código novo (o anterior deixa de valer), manda por e-mail e devolve o e-mail mascarado."""
    codigo = f"{secrets.randbelow(10 ** 6):06d}"
    with transacao() as con:
        con.execute(f"""
            INSERT INTO {FINALIDADES[finalidade][0]} (login, codigo_hash, expira_em)
            VALUES (%s, %s, to_char(now() AT TIME ZONE 'UTC' + make_interval(mins => %s), 'YYYY-MM-DD HH24:MI:SS'))
            ON CONFLICT (login) DO UPDATE SET codigo_hash = EXCLUDED.codigo_hash, expira_em = EXCLUDED.expira_em,
                                              tentativas = 0""", (login, generate_password_hash(codigo), VALIDADE_MIN))
    enviar(email, codigo, finalidade)
    return mascarar(email)


def apagar(login, finalidade="login"):
    with transacao() as con:
        con.execute(f"DELETE FROM {FINALIDADES[finalidade][0]} WHERE login = %s", (login,))


def conferir(login, codigo, finalidade="login"):
    """Nada se o código confere (e ele deixa de valer). Errado, vencido ou sem tentativas: ErroModelo 401.
    Na troca de senha a mensagem de erro é sempre a mesma, para não contar se o e-mail pedido tem login."""
    # ponytail: duas tentativas ao mesmo tempo podem contar como uma; o bloqueio do login (auditoria) segura o resto
    tabela = FINALIDADES[finalidade][0]
    de_novo = "Entre de novo com e-mail e senha" if finalidade == "login" else "Peça um novo código"
    generico = "código incorreto ou vencido. Confira o e-mail ou peça um novo código"
    achado = consultar(f"""SELECT codigo_hash, tentativas, expira_em < {AGORA} AS vencido
                             FROM {tabela} WHERE login = %s""", login)
    if not achado:
        raise ErroModelo(401, generico if finalidade == "senha" else f"nenhum código pendente. {de_novo}")
    c = achado[0]
    if c["vencido"] or c["tentativas"] >= TENTATIVAS_MAX:
        apagar(login, finalidade)
        raise ErroModelo(401, generico if finalidade == "senha" else
                         f"código vencido ou tentativas esgotadas. {de_novo}")
    if check_password_hash(c["codigo_hash"], str(codigo).strip()):
        apagar(login, finalidade)
        return
    with transacao() as con:
        con.execute(f"UPDATE {tabela} SET tentativas = tentativas + 1 WHERE login = %s", (login,))
    if finalidade == "senha":
        raise ErroModelo(401, generico)
    restam = TENTATIVAS_MAX - c["tentativas"] - 1
    raise ErroModelo(401, f"código incorreto, {'resta 1 tentativa' if restam == 1 else f'restam {restam} tentativas'}"
                     if restam else f"código incorreto. {de_novo}")
