"""Auditoria e limite de chamadas: toda chamada à API fica registrada no banco, e cada usuário faz no máximo
10 alterações pela mesma função a cada 3 h (429 depois disso). A secretaria consulta o registro na área Config."""
from flask import Blueprint, abort, current_app, g, jsonify, request, session

from controllers.comum import exige
from models import auditoria

bp = Blueprint("auditoria", __name__)

ALTERA = {"POST", "PUT", "PATCH", "DELETE"}
SEM_LIMITE = {"auth.entrar", "auth.conferir_codigo", "auth.sair"}  # o login já tem o bloqueio próprio por senha errada
NAO_REGISTRA = {"predicoes.andamento_do_recalculo"}  # a tela pergunta a cada segundo enquanto o recálculo roda


@bp.before_app_request
def limitar():
    """Roda depois do exige_login (auth é registrado antes). Guarda quem chamou: o logout limpa a sessão."""
    g.login, g.perfil = session.get("login"), session.get("perfil")
    if (g.login and request.method in ALTERA and request.path.startswith("/api/")
            and request.endpoint and request.endpoint not in SEM_LIMITE):
        espera = auditoria.espera_minutos(g.login, request.endpoint)
        if espera:
            abort(429, f"limite de {auditoria.LIMITE_CHAMADAS} chamadas desta função a cada {auditoria.JANELA_H} h; "
                       f"tente de novo em {espera} min")


@bp.after_app_request
def registrar(resposta):
    if not request.path.startswith("/api/") or request.endpoint in NAO_REGISTRA:
        return resposta
    corpo = request.get_json(silent=True) if request.method in ALTERA else None
    login, perfil = session.get("login") or g.get("login"), session.get("perfil") or g.get("perfil")
    if request.endpoint == "auth.entrar" and isinstance(corpo, dict):  # tentativa de login: vale o e-mail tentado,
        login = str(corpo.get("login", "")).strip().lower()[:254] or None  # não o de quem já estava logado
        perfil = session.get("perfil") if resposta.status_code == 200 else None
    caminho = request.path + ("?" + request.query_string.decode(errors="replace") if request.query_string else "")
    if g.get("novo"):  # valor calculado pelo servidor, como o nível de uma predição gerada
        corpo = (corpo if isinstance(corpo, dict) else {}) | g.novo
    try:
        auditoria.registrar(login, perfil, request.method, caminho,
                            request.endpoint, resposta.status_code, request.remote_addr, corpo, g.get("anterior"))
    except Exception:  # o registro falhar não desfaz o que a chamada já fez, fica no log do servidor
        current_app.logger.exception("auditoria não gravada: %s %s", request.method, caminho)
    return resposta


@bp.get("/api/auditoria")
def listar():
    """?login=e-mail filtra por usuário, ?alteracoes=1 mostra só o que não é consulta."""
    exige("secretaria")
    login = (request.args.get("login") or "").strip().lower() or None
    return jsonify(auditoria.listar(login, request.args.get("alteracoes") == "1"))
