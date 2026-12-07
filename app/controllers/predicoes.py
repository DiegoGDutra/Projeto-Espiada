"""Recálculo das predições de todos os alunos (regras + LLM): roda em segundo plano e o andamento fica numa consulta.
Só a secretaria dispara. Também existe como comando de terminal:  flask --app app/Espiada.py recalcular-predicoes"""
import threading

import click
from flask import Blueprint, abort, jsonify, request, session

from controllers.comum import exige, ler_json, registrar_mudanca
from models import avaliacao, llm, notificacao, predicao, treino
from models.banco import ErroModelo, criar_banco

bp = Blueprint("predicoes", __name__, cli_group=None)  # cli_group=None: o comando fica "flask recalcular-predicoes"

trava = threading.Lock()
andamento = {"estado": "ocioso"}  # ocioso | rodando | concluido | erro (fica em memória, zera ao reiniciar)


def _rodar(forcar):
    """Corpo da thread do recálculo: atualiza o andamento a cada aluno e nunca morre calada."""
    try:
        resumo = predicao.recalcular_todos(forcar, ao_progredir=andamento.update)
        if resumo["interrompido"]:
            andamento.update(resumo, estado="erro", erro="a LLM falhou várias vezes seguidas; recálculo interrompido")
        else:
            andamento.update(resumo, estado="concluido")
    except Exception as e:
        andamento.update(estado="erro", erro=str(e))


@bp.post("/api/predicoes/recalcular")
def recalcular():
    """Dispara o recálculo (202). ?forcar=1 reanalisa também quem não mudou desde a última análise da LLM."""
    exige("secretaria")
    with trava:
        if andamento["estado"] == "rodando":
            abort(409, "já existe um recálculo em andamento")
        llm.verificar()  # 503 na hora se o Ollama estiver fora, em vez de falhar dentro da thread
        andamento.clear()
        andamento.update(estado="rodando", total=0, feitos=0, puladas=0, falhas=0)
        threading.Thread(target=_rodar, args=(request.args.get("forcar") == "1",), daemon=True).start()
        return jsonify(dict(andamento)), 202


@bp.get("/api/predicoes/recalculo")
def andamento_do_recalculo():
    exige("secretaria")
    return jsonify(dict(andamento))


@bp.get("/api/config/pesos")
def pesos():
    exige("secretaria")
    return jsonify(predicao.listar_pesos())


@bp.put("/api/config/pesos")
def salvar_pesos():
    """Corpo {regra: peso}. Vale para as próximas predições, o recálculo em lote aplica a todos."""
    exige("secretaria")
    novos = ler_json()
    atuais = {p["regra"]: p["peso"] for p in predicao.listar_pesos()}
    registrar_mudanca({r: atuais[r] for r in novos if r in atuais})
    return jsonify(predicao.salvar_pesos(novos, session["login"]))


@bp.get("/api/config/notificacoes")
def notificacoes():
    exige("secretaria")
    return jsonify(notificacao.resumo())


@bp.post("/api/config/notificacoes/teste")
def testar_notificacao():
    """Manda uma mensagem de teste, para conferir o token e o chat."""
    exige("secretaria")
    if not notificacao.configurada():
        abort(400, "defina TELEGRAM_TOKEN e TELEGRAM_CHAT_ID no .env e reinicie o sistema")
    try:
        notificacao.enviar("Espiada: mensagem de teste dos avisos de alto risco.")
    except Exception as e:
        abort(502, f"o Telegram não aceitou a mensagem: {e}")
    return jsonify({"enviada": True})


@bp.get("/api/avaliacao")
def avaliacao_do_modelo():
    """Quanto o risco previsto acerta, comparado com quem de fato evadiu. Visão agregada da instituição: só a
    secretaria (RN09)."""
    exige("secretaria")
    return jsonify(avaliacao.avaliar())


@bp.cli.command("recalcular-predicoes")
@click.option("--forcar", is_flag=True, help="reanalisa também quem não mudou desde a última análise")
def recalcular_cli(forcar):
    """Gera a predição (regras + LLM) de todos os alunos, quem não mudou é pulado."""
    criar_banco()

    def mostrar(r):
        click.echo(f"\r{r['feitos'] + r['puladas'] + r['falhas']}/{r['total']}  analisados {r['feitos']}  "
                   f"pulados {r['puladas']}  falhas {r['falhas']}", nl=False)

    try:
        resumo = predicao.recalcular_todos(forcar, ao_progredir=mostrar)
    except ErroModelo as e:
        raise click.ClickException(e.mensagem)
    click.echo()
    if resumo["interrompido"]:
        raise click.ClickException("a LLM falhou várias vezes seguidas; recálculo interrompido")


@bp.cli.command("treinar-modelo")
def treinar_cli():
    """Treina o modelo de risco, testa em alunos à parte e só o coloca em uso se superar a referência."""
    criar_banco()
    try:
        r = treino.treinar()
    except ErroModelo as e:
        raise click.ClickException(e.mensagem)
    m = r["metricas"]
    click.echo(f"Versão {r['id']}: treino com {m['treino']['alunos']} alunos, teste com {m['teste']['alunos']}")
    click.echo(f"AUC no teste: modelo {m['modelo']['auc']:.3f} | regras {m['regras']['auc']:.3f}")
    click.echo(f"Ganho sobre {r['referencia']}: {m['ganho_auc']['valor']:+.3f} "
               f"(IC 95%: {m['ganho_auc']['ic'][0]:+.3f} a {m['ganho_auc']['ic'][1]:+.3f})")
    click.echo("Aprovado: o sistema passa a usar esta versão." if r["aprovado"]
               else "Não aprovado: o sistema continua como estava.")
