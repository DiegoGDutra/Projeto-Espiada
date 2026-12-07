"""Aviso de alto risco para a coordenação pelo Telegram (bot gratuito, o WhatsApp exige conta comercial paga).

Liga com TELEGRAM_TOKEN e TELEGRAM_CHAT_ID no .env, sem eles, nada é enviado. A mensagem leva só matrícula e
período, sem nome (o Telegram é um serviço de fora). O mesmo aluno não é avisado de novo em 24 h, a falha no
envio só vai para o log e nunca derruba a predição.
"""
import json
import logging
import os
import urllib.request

from models.banco import consultar, transacao

POR_MENSAGEM = 100  # alunos por mensagem: cabe no limite de 4096 caracteres do Telegram
TIMEOUT_S = 5
log = logging.getLogger(__name__)

PENDENTES = """
SELECT a.codigo_academico AS matricula, mc.periodo_atual AS periodo, mc.matricula_curso_id AS id
  FROM alunos a JOIN matriculas_curso mc USING (aluno_id)
 WHERE a.codigo_cifrado = ANY(cifrar_varios(%s))
   AND NOT EXISTS (SELECT 1 FROM notificacoes n
                    WHERE n.matricula_curso_id = mc.matricula_curso_id
                      AND n.enviado_em > to_char(now() AT TIME ZONE 'UTC' - interval '24 hours',
                                                 'YYYY-MM-DD HH24:MI:SS'))
 ORDER BY a.codigo_academico"""


def configurada():
    return bool(os.environ.get("TELEGRAM_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"))


def enviar(texto):
    """Manda uma mensagem ao chat da coordenação. Levanta exceção se o Telegram recusar ou não responder."""
    url = f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN']}/sendMessage"
    corpo = json.dumps({"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": texto}).encode("utf-8")
    pedido = urllib.request.Request(url, corpo, {"Content-Type": "application/json"})
    with urllib.request.urlopen(pedido, timeout=TIMEOUT_S) as resposta:
        if not json.load(resposta).get("ok"):
            raise RuntimeError("o Telegram recusou a mensagem")


def avisar_altos(matriculas):
    """Avisa sobre os alunos em risco alto que não foram avisados nas últimas 24 h. Devolve quantos foram avisados."""
    if not matriculas or not configurada():
        return 0
    # ponytail: dois envios ao mesmo tempo podem avisar o mesmo aluno duas vezes, trava no banco se isso incomodar
    pendentes = consultar(PENDENTES, list(matriculas))
    avisados = 0
    for i in range(0, len(pendentes), POR_MENSAGEM):
        lote = pendentes[i:i + POR_MENSAGEM]
        texto = (f"Espiada: {len(lote)} aluno(s) em risco ALTO de evasão\n"
                 + "\n".join(f"• {p['matricula']} ({p['periodo']}º período)" for p in lote)
                 + "\nAbra o Espiada para ver a ficha de cada um.")
        try:
            enviar(texto)
        except Exception as e:  # rede, token errado, Telegram fora: registra e segue
            log.warning("aviso de alto risco não enviado: %s", e)
            break
        with transacao() as con:
            for p in lote:
                con.execute("INSERT INTO notificacoes (matricula_curso_id) VALUES (%s)", (p["id"],))
        avisados += len(lote)
    return avisados


def resumo():
    """Para a aba Config.: se está ligada e quantos alunos foram avisados nas últimas 24 h."""
    n = consultar("""SELECT count(DISTINCT matricula_curso_id) AS n FROM notificacoes
                      WHERE enviado_em > to_char(now() AT TIME ZONE 'UTC' - interval '24 hours',
                                                 'YYYY-MM-DD HH24:MI:SS')""")[0]["n"]
    return {"configurada": configurada(), "avisados_24h": n}
