"""Login (com verificação por e-mail para quem tem e-mail de verificação cadastrado), logout, sessão e cadastro de
usuários. Também barra a API para quem não fez login."""
import click
from flask import Blueprint, abort, current_app, g, jsonify, request, session

from controllers.comum import exige, ler_json
from models import auditoria, mfa, usuario
from models.banco import ErroModelo, criar_banco

bp = Blueprint("auth", __name__, cli_group=None)  # cli_group=None: o comando fica "flask criar-usuario"

ABERTAS = {"/api/login", "/api/login/codigo", "/api/instituicao"}  # rotas da API que não pedem login (a Sobre é pública)
MAX_FALHAS, BLOQUEIO_MIN = 5, 15  # as senhas erradas são contadas na tabela auditoria (valem depois de reiniciar)


@bp.before_app_request
def exige_login():
    if not request.path.startswith("/api/") or request.path in ABERTAS:
        return
    if "login" not in session:
        abort(401, "faça login")
    if not usuario.ativo(session["login"]):  # desativado pela secretaria: cai na próxima chamada
        session.clear()
        abort(401, "acesso desativado; procure a secretaria")


@bp.post("/api/login")
def entrar():
    dados = ler_json("login", "senha")
    login = str(dados["login"]).strip().lower()
    # ponytail: a tentativa só entra na auditoria no fim da requisição, várias ao mesmo tempo passam juntas da 5ª
    if auditoria.falhas_de_login(login, BLOQUEIO_MIN) >= MAX_FALHAS:
        abort(429, f"muitas tentativas erradas; tente de novo em {BLOQUEIO_MIN} minutos")
    u = usuario.autenticar(login, dados["senha"])
    if not u:
        current_app.logger.warning("login falhou: %s (%s)", login, request.remote_addr)
        abort(401, "usuário ou senha inválidos")
    if not u["ativo"]:
        abort(403, "acesso desativado; procure a secretaria")
    session.clear()
    if u["email_mfa"]:  # com e-mail de verificação, a sessão só abre quando o código voltar
        destino = mfa.iniciar(u["login"], u["email_mfa"])
        session["mfa_login"] = u["login"]
        return jsonify(mfa=True, destino=destino), 202  # 202: senha certa, falta o código (não zera o bloqueio)
    return _abrir_sessao(u)


@bp.post("/api/login/codigo")
def conferir_codigo():
    """Segunda etapa do login: {"codigo": "123456"}, o código mandado para o e-mail de verificação."""
    login = session.get("mfa_login")
    if not login:
        abort(401, "entre primeiro com e-mail e senha")
    g.login = login  # a auditoria registra a tentativa no login certo (as erradas contam para o bloqueio)
    if auditoria.falhas_de_login(login, BLOQUEIO_MIN) >= MAX_FALHAS:
        session.clear()
        abort(429, f"muitas tentativas erradas; tente de novo em {BLOQUEIO_MIN} minutos")
    mfa.conferir(login, ler_json("codigo")["codigo"])
    u = usuario.buscar(login)
    if not u or not u["ativo"]:
        session.clear()
        abort(403, "acesso desativado; procure a secretaria")
    return _abrir_sessao(u)


def _abrir_sessao(u):
    session.clear()
    session.update(login=u["login"], perfil=u["perfil"], nome=u["nome"],
                   aluno_id=u["aluno_id"], docente_id=u["docente_id"])
    return sessao_atual()


@bp.post("/api/logout")
def sair():
    session.clear()
    return jsonify(ok=True)


@bp.get("/api/sessao")
def sessao_atual():
    return jsonify({k: session[k] for k in ("login", "perfil", "nome")})


@bp.post("/api/usuarios")
def cadastrar_usuario():
    exige("secretaria")  # só a secretaria cadastra perfis
    d = ler_json("login", "perfil", "nome", "senha")
    return jsonify(usuario.criar(d["login"], d["perfil"], d["nome"], d["senha"], d.get("vinculo"),
                                 d.get("email_mfa"))), 201


@bp.cli.command("criar-usuario")
@click.argument("login")
@click.argument("perfil", type=click.Choice(["aluno", "professor", "secretaria"]))
@click.argument("nome")
@click.option("--vinculo", help="matrícula do aluno ou docente_id do professor")
@click.option("--email-mfa", help="e-mail que recebe o código de verificação no login (vazio: só a senha)")
@click.password_option("--senha")
def criar_usuario_cli(login, perfil, nome, vinculo, email_mfa, senha):
    """Cadastra um usuário pelo terminal (o primeiro da secretaria nasce assim)."""
    criar_banco()
    try:
        click.echo(usuario.criar(login, perfil, nome, senha, vinculo, email_mfa))
    except ErroModelo as e:
        raise click.ClickException(e.mensagem)
