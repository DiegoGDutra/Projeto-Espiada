"""Auditoria e limite de chamadas (tabela auditoria).

Cada chamada à API vira uma linha: quem, o quê, quando e com que resultado. As mesmas linhas contam o limite:
cada usuário faz no máximo LIMITE_CHAMADAS alterações pela mesma função a cada JANELA_H horas. Só contam as que
deram certo (a recusada pelo limite ou por dado inválido não gasta a cota). A senha nunca é gravada.
Nas alterações, a linha guarda o valor novo (corpo) e o que ele substituiu (anterior).
"""
import json

from models.banco import consultar, transacao

LIMITE_CHAMADAS, JANELA_H = 10, 3
OCULTOS = {"senha", "senha_atual", "senha_nova", "codigo"}  # campos do corpo que não vão para o registro
CORPO_MAX = 2000        # caracteres do corpo guardados por linha
LISTA_MAX = 200         # linhas que a tela recebe por consulta

INSERIR = """INSERT INTO auditoria (login, perfil, metodo, caminho, funcao, status, ip, corpo, anterior)
             VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)"""

CHAMADAS_NA_JANELA = """
SELECT count(*) AS n,
       ceil(extract(epoch FROM min(criado_em)::timestamp + make_interval(hours => %s)
                               - (now() AT TIME ZONE 'UTC')) / 60)::int AS espera
  FROM auditoria
 WHERE login = %s AND funcao = %s AND metodo <> 'GET' AND status < 400
   AND criado_em > to_char(now() AT TIME ZONE 'UTC' - make_interval(hours => %s), 'YYYY-MM-DD HH24:MI:SS')"""


def _json(valor):
    if isinstance(valor, dict):
        valor = {k: v for k, v in valor.items() if k not in OCULTOS}
    return None if valor is None else json.dumps(valor, ensure_ascii=False)[:CORPO_MAX]


def registrar(login, perfil, metodo, caminho, funcao, status, ip, corpo=None, anterior=None):
    """corpo: o que foi enviado (e o valor novo calculado pelo servidor), anterior: o valor que a alteração
    substituiu, quando houver."""
    with transacao() as con:
        con.execute(INSERIR, (login, perfil, metodo, caminho, funcao, status, ip, _json(corpo), _json(anterior)))


def espera_minutos(login, funcao):
    """0 se o usuário ainda pode chamar a função, senão, quantos minutos faltam para a mais antiga sair da janela."""
    # ponytail: duas chamadas ao mesmo tempo podem passar juntas da 10ª, trava no banco se isso incomodar
    r = consultar(CHAMADAS_NA_JANELA, JANELA_H, login, funcao, JANELA_H)[0]
    return max(r["espera"], 1) if r["n"] >= LIMITE_CHAMADAS else 0


def chamadas_recentes(login, funcao, minutos):
    """Quantas vezes o login chamou a função nos últimos minutos (pedidos de código de troca de senha)."""
    return consultar("""
        SELECT count(*) AS n FROM auditoria
         WHERE login = %s AND funcao = %s
           AND criado_em > to_char(now() AT TIME ZONE 'UTC' - make_interval(mins => %s), 'YYYY-MM-DD HH24:MI:SS')""",
                     login, funcao, minutos)[0]["n"]


def falhas_de_login(login, minutos):
    """Senhas e códigos de verificação errados do login nos últimos minutos, contados desde o último login certo
    (status 200; a senha certa de quem ainda precisa do código responde 202 e não zera a conta)."""
    return consultar("""
        SELECT count(*) AS n FROM auditoria
         WHERE login = %s AND funcao IN ('auth.entrar', 'auth.conferir_codigo', 'auth.redefinir_senha',
                                         'auth.confirmar_mfa_conta', 'auth.desligar_mfa_conta', 'auth.trocar_senha_conta')
           AND status = 401
           AND criado_em > to_char(now() AT TIME ZONE 'UTC' - make_interval(mins => %s), 'YYYY-MM-DD HH24:MI:SS')
           AND auditoria_id > coalesce((SELECT max(auditoria_id) FROM auditoria
                                         WHERE login = %s AND funcao IN ('auth.entrar', 'auth.conferir_codigo')
                                           AND status = 200), 0)""",
                     login, minutos, login)[0]["n"]


def listar(login=None, so_alteracoes=False):
    """As últimas linhas, da mais nova para a mais antiga, filtra por usuário e por alteração (tudo que não é GET)."""
    return consultar("""SELECT auditoria_id AS id, criado_em, login, perfil, metodo, caminho, status, ip, corpo, anterior
                          FROM auditoria
                         WHERE (%s::text IS NULL OR login = %s) AND (NOT %s OR metodo <> 'GET')
                         ORDER BY auditoria_id DESC LIMIT %s""",
                     login, login, so_alteracoes, LISTA_MAX)
