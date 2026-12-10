"""Login (com verificação por e-mail para quem tem e-mail de verificação cadastrado), logout, sessão e cadastro de
usuários. Também barra a API para quem não fez login."""
import threading

import click
from flask import Blueprint, abort, current_app, g, jsonify, request, session

from controllers.comum import exige, ler_json, registrar_mudanca
from models import auditoria, mfa, usuario
from models.banco import ErroModelo, criar_banco

bp = Blueprint("auth", __name__, cli_group=None)  # cli_group=None: o comando fica "flask criar-usuario"

# rotas da API que não pedem login (a Sobre é pública)
ABERTAS = {"/api/login", "/api/login/codigo", "/api/senha/esqueci", "/api/senha/redefinir", "/api/instituicao"}
MAX_FALHAS, BLOQUEIO_MIN = 5, 15  # as senhas erradas são contadas na tabela auditoria (valem depois de reiniciar)
MAX_PEDIDOS = 3  # códigos de troca de senha por e-mail a cada BLOQUEIO_MIN minutos (não vira spam na caixa de ninguém)

# Tentativas em andamento: a tentativa só é contada na auditoria no fim da requisição. Sem isto, 100 senhas mandadas ao
# mesmo tempo, de IPs diferentes, eram todas conferidas antes de a primeira ser contada. Agora o limite vale para as
# contadas mais as em andamento, e quem passa dele recebe 429 na hora (ninguém fica parado ocupando uma thread do
# servidor). A conta das gravadas e a reserva da vaga acontecem sob a mesma trava (faixas fixas pelo hash do login, só
# durante a consulta). A vaga só é devolvida depois de a tentativa entrar na auditoria. Vale porque o app roda em um
# processo só (ver AGENTS.md).
_TRAVAS = [threading.Lock() for _ in range(64)]
_em_andamento, _trava_contagem = {}, threading.Lock()


def _reservar(login, contar, limite, minutos):
    """Reserva a vez de uma tentativa do login, ou 429 se as já contadas mais as em andamento chegaram ao limite."""
    with _TRAVAS[hash(login) % len(_TRAVAS)]:
        contadas = contar()
        with _trava_contagem:
            andamento = _em_andamento.get(login, 0)
            if contadas + andamento < limite:
                _em_andamento[login] = andamento + 1
                g.reserva_login = login
                return
    if contadas >= limite:
        abort(429, f"muitas tentativas erradas. Tente de novo em {minutos} minutos")
    abort(429, "muitas tentativas ao mesmo tempo nesta conta. Tente de novo em alguns segundos")


@bp.teardown_app_request
def _devolver_vaga(_erro=None):
    """Depois do after_request (a auditoria já gravou a tentativa): a vaga em andamento volta."""
    login = g.pop("reserva_login", None)
    if login:
        with _trava_contagem:
            restante = _em_andamento[login] - 1
            if restante:
                _em_andamento[login] = restante
            else:
                del _em_andamento[login]  # a tabela não cresce com logins inventados


@bp.before_app_request
def exige_login():
    if not request.path.startswith("/api/") or request.path in ABERTAS:
        return
    if "login" not in session:
        abort(401, "faça login")
    if not usuario.ativo(session["login"]):  # desativado pela secretaria: cai na próxima chamada
        session.clear()
        abort(401, "acesso desativado. Procure a secretaria")


@bp.post("/api/login")
def entrar():
    dados = ler_json("login", "senha")
    login = str(dados["login"]).strip().lower()
    _reservar(login, lambda: auditoria.falhas_de_login(login, BLOQUEIO_MIN), MAX_FALHAS, BLOQUEIO_MIN)
    u = usuario.autenticar(login, dados["senha"])
    if not u:
        current_app.logger.warning("login falhou: %s (%s)", login, request.remote_addr)
        abort(401, "usuário ou senha inválidos")
    if not u["ativo"]:
        abort(403, "acesso desativado. Procure a secretaria")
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
        session.clear()  # bloqueada: a etapa do código recomeça pelo login
    _reservar(login, lambda: auditoria.falhas_de_login(login, BLOQUEIO_MIN), MAX_FALHAS, BLOQUEIO_MIN)
    mfa.conferir(login, ler_json("codigo")["codigo"])
    u = usuario.buscar(login)
    if not u or not u["ativo"]:
        session.clear()
        abort(403, "acesso desativado. Procure a secretaria")
    return _abrir_sessao(u)


@bp.post("/api/senha/esqueci")
def esqueci_senha():
    """Esqueci minha senha, 1ª etapa: {"login": "e-mail"}. Manda um código para o e-mail vinculado à conta
    (email_mfa). Conta sem e-mail vinculado recebe 400 pedindo para vincular um (isso revela que a conta existe).
    Login que não existe ou desativado recebe a mesma resposta de quem recebeu o código."""
    login = str(ler_json("login")["login"]).strip().lower()[:254]
    session.clear()
    g.login = login  # a auditoria registra o pedido no login pedido (é ela que conta o limite de pedidos)
    if auditoria.chamadas_recentes(login, "auth.esqueci_senha", BLOQUEIO_MIN) >= MAX_PEDIDOS:
        abort(429, f"muitos pedidos de código para este e-mail. Tente de novo em {BLOQUEIO_MIN} minutos")
    _reservar(login, lambda: auditoria.chamadas_recentes(login, "auth.esqueci_senha", BLOQUEIO_MIN), MAX_PEDIDOS, BLOQUEIO_MIN)
    u = usuario.buscar(login)
    # ponytail: com login de verdade a resposta demora o envio do e-mail; o tempo ainda pode contar quem tem conta
    if u and u["ativo"]:
        if not u["email_mfa"]:
            abort(400, "esta conta não tem e-mail de verificação, então não há para onde mandar o código. Procure a "
                       "secretaria. Depois de entrar, você pode vincular um e-mail em Config. > Minha conta")
        mfa.iniciar(login, u["email_mfa"], "senha")
    session["senha_login"] = login
    return jsonify(ok=True)


@bp.post("/api/senha/redefinir")
def redefinir_senha():
    """Esqueci minha senha, 2ª etapa: {"codigo": "123456", "senha": "nova"}. Não abre a sessão: depois, login normal."""
    login = session.get("senha_login")
    if not login:
        abort(401, "peça primeiro o código pelo seu e-mail")
    g.login = login  # códigos errados contam no mesmo bloqueio das senhas erradas
    if auditoria.falhas_de_login(login, BLOQUEIO_MIN) >= MAX_FALHAS:
        session.clear()  # bloqueada: a troca recomeça pelo pedido do código
    _reservar(login, lambda: auditoria.falhas_de_login(login, BLOQUEIO_MIN), MAX_FALHAS, BLOQUEIO_MIN)
    dados = ler_json("codigo", "senha")
    usuario.validar_senha(dados["senha"])  # senha fraca não gasta o código
    mfa.conferir(login, dados["codigo"], "senha")
    usuario.trocar_senha(login, dados["senha"])
    session.clear()
    current_app.logger.info("senha trocada pelo e-mail: %s", login)
    return jsonify(ok=True)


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
    # o e-mail de verificação (MFA) é escolha de cada usuário, em Config. > Minha conta: a secretaria não define
    return jsonify(usuario.criar(d["login"], d["perfil"], d["nome"], d["senha"], d.get("vinculo"))), 201


# ---------- Minha conta: cada usuário liga e desliga a própria verificação por e-mail (MFA) ----------

@bp.get("/api/conta/mfa")
def mfa_conta():
    return jsonify({"email_mfa": usuario.email_mfa(session["login"])})


@bp.post("/api/conta/mfa/codigo")
def pedir_codigo_mfa_conta():
    """1ª etapa de ligar: {"email_mfa": "..."}. Manda um código para esse e-mail, que só vale depois do código voltar."""
    login = session["login"]
    email = usuario.validar_email_mfa(ler_json("email_mfa")["email_mfa"])
    if not email:
        abort(400, "informe o e-mail que vai receber o código")
    _reservar(login, lambda: auditoria.chamadas_recentes(login, "auth.pedir_codigo_mfa_conta", BLOQUEIO_MIN),
              MAX_PEDIDOS, BLOQUEIO_MIN)
    destino = mfa.iniciar(login, email, "vincular")
    session["mfa_novo_email"] = email  # cookie assinado: o usuário não troca o e-mail entre o pedido e o código
    return jsonify(destino=destino)


@bp.post("/api/conta/mfa/confirmar")
def confirmar_mfa_conta():
    """2ª etapa de ligar: {"codigo": "123456"}. Código certo: o e-mail passa a valer no próximo login."""
    login, email = session["login"], session.get("mfa_novo_email")
    if not email:
        abort(400, "peça primeiro o código para o e-mail novo")
    _reservar(login, lambda: auditoria.falhas_de_login(login, BLOQUEIO_MIN), MAX_FALHAS, BLOQUEIO_MIN)
    mfa.conferir(login, ler_json("codigo")["codigo"], "vincular")
    session.pop("mfa_novo_email")
    registrar_mudanca({"email_mfa": usuario.email_mfa(login)})
    return jsonify(usuario.definir_email_mfa(login, email))


@bp.post("/api/conta/senha")
def trocar_senha_conta():
    """{"senha_atual", "senha_nova"}: troca a própria senha. A atual é conferida (errada conta no bloqueio do login), a
    nova segue a regra de senha forte e a sessão continua aberta."""
    login = session["login"]
    dados = ler_json("senha_atual", "senha_nova")
    _reservar(login, lambda: auditoria.falhas_de_login(login, BLOQUEIO_MIN), MAX_FALHAS, BLOQUEIO_MIN)
    if not usuario.autenticar(login, dados["senha_atual"]):
        abort(401, "senha atual incorreta")
    if dados["senha_nova"] == dados["senha_atual"]:
        abort(400, "a senha nova precisa ser diferente da atual")
    usuario.trocar_senha(login, dados["senha_nova"])
    return jsonify(ok=True)


@bp.post("/api/conta/mfa/desligar")
def desligar_mfa_conta():
    """{"senha": "..."}: desligar pede a senha de novo, para quem pegar uma sessão aberta não tirar a proteção."""
    login = session["login"]
    _reservar(login, lambda: auditoria.falhas_de_login(login, BLOQUEIO_MIN), MAX_FALHAS, BLOQUEIO_MIN)
    if not usuario.autenticar(login, ler_json("senha")["senha"]):
        abort(401, "senha incorreta")
    registrar_mudanca({"email_mfa": usuario.email_mfa(login)})
    return jsonify(usuario.definir_email_mfa(login, ""))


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
