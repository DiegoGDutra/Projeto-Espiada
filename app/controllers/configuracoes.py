"""Área Config.: dados institucionais (mostrados também na página Sobre, sem login) e perfis de acesso (lista de
usuários, desativação e e-mail de verificação do login). Só a secretaria altera."""
from flask import Blueprint, abort, jsonify, request, session

from controllers.comum import exige, ler_json, registrar_mudanca
from models import instituicao, usuario

bp = Blueprint("configuracoes", __name__)


@bp.get("/api/instituicao")
def dados_publicos():
    """Sem login: a página Sobre mostra estes dados a qualquer visitante."""
    return jsonify(instituicao.ler())


@bp.get("/api/config/instituicao")
def dados_institucionais():
    exige("secretaria")
    return jsonify(instituicao.listar())


@bp.put("/api/config/instituicao")
def salvar_dados_institucionais():
    exige("secretaria")
    novos = ler_json()
    atuais = instituicao.ler()
    registrar_mudanca({c: atuais[c] for c in novos if c in atuais})
    return jsonify(instituicao.salvar(novos, session["login"]))


@bp.get("/api/usuarios")
def listar_usuarios():
    """?busca= procura no e-mail e no nome, ?perfil= aluno, professor ou secretaria."""
    exige("secretaria")
    perfil = request.args.get("perfil") or None
    return jsonify(usuario.listar((request.args.get("busca") or "").strip().lower(), perfil))


@bp.put("/api/usuarios/<login>/ativo")
def definir_ativo(login):
    """Corpo {"ativo": true|false}. Desativar não apaga nada: só impede o acesso."""
    exige("secretaria")
    login = login.strip().lower()
    valor = ler_json("ativo")["ativo"]
    registrar_mudanca({"ativo": usuario.ativo(login)})
    return jsonify(usuario.definir_ativo(login, valor, session["login"]))


@bp.put("/api/usuarios/<login>/email_mfa")
def definir_email_mfa(login):
    """Corpo {"email_mfa": "pessoa@exemplo.com"} liga a verificação por e-mail no login; "" desliga."""
    exige("secretaria")
    login = login.strip().lower()
    dados = ler_json()  # aqui o vazio vale: desliga a verificação
    if "email_mfa" not in dados:
        abort(400, "campos obrigatórios: email_mfa")
    email = dados["email_mfa"]
    registrar_mudanca({"email_mfa": usuario.email_mfa(login)})
    return jsonify(usuario.definir_email_mfa(login, email))
