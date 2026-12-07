"""SIMPA, ponto de entrada: monta o app Flask juntando as camadas do MVC.

  models/       dados e regras de negócio (SQL, cálculo de risco, validação de usuário)
  views/        telas HTML, o JavaScript delas consome a API
  controllers/  rotas HTTP: conferem login e permissão, chamam o model e devolvem JSON

Rodar:  python app/Espiada.py   ->  http://127.0.0.1:5000
Toda resposta da API é JSON. Erros sempre vêm como {"erro": "mensagem"} com o status HTTP certo; fora de /api/,
o 404 é a página views/404.html.
Logins padrão de cada perfil: criados pelo scripts/importar.py (LOGINS_PADRAO), outros pelo comando criar-usuario.
"""
import os
import secrets

from flask import Flask, jsonify, request, send_file
from werkzeug.exceptions import HTTPException

from controllers import (academico, alunos, auditoria, auth, configuracoes, estatisticas, paginas, predicoes,
                         relatorios)
from models.banco import ErroModelo, criar_banco

app = Flask(__name__)  # arquivos do front (fonte) ficam em app/static/ e saem em /static/
# sem SECRET_KEY no ambiente, gera uma por execução (reiniciar o servidor desloga todo mundo)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict")
# no Docker, atrás do proxy HTTPS (o único caminho até a aplicação): o cookie de login nunca viaja sem criptografia.
# O IP real do usuário vem do cabeçalho do proxy, lido pelo Waitress (scripts/iniciar.py)
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("HTTPS") == "1"

# auth vem antes de auditoria: o exige_login roda antes do limite de chamadas
for controller in (auth, auditoria, paginas, academico, alunos, predicoes, estatisticas, relatorios, configuracoes):
    app.register_blueprint(controller.bp)


@app.after_request
def cabecalhos_de_seguranca(resposta):
    """Em toda resposta: o navegador não adivinha o tipo do conteúdo (um JSON nunca vira página), nenhum outro site
    abre o Espiada dentro de um quadro (para enganar o clique) e o endereço das telas não vai para links de fora."""
    resposta.headers["X-Content-Type-Options"] = "nosniff"
    resposta.headers["X-Frame-Options"] = "DENY"
    resposta.headers["Content-Security-Policy"] = "frame-ancestors 'none'; object-src 'none'; base-uri 'self'"
    resposta.headers["Referrer-Policy"] = "same-origin"
    return resposta


@app.errorhandler(HTTPException)
def erro_http(e):
    if e.code == 404 and not request.path.startswith("/api/"):  # endereço de tela errado: página, não JSON
        return send_file(paginas.VIEWS / "404.html"), 404
    return jsonify(erro=e.description), e.code


@app.errorhandler(ErroModelo)
def erro_modelo(e):
    return jsonify(erro=e.mensagem), e.status


if __name__ == "__main__":
    criar_banco()
    app.run(debug=True)
    print("Rodando em http://127.0.0.1:5000")
