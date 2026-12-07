"""Dados institucionais (tabela instituicao): editados pela secretaria na área Config. e mostrados na página Sobre."""
import re

from models.banco import ErroModelo, consultar, transacao
from models.usuario import EMAIL

# campo, rótulo e tamanho máximo
CAMPOS = [("nome", "Nome da instituição", 120), ("cidade", "Cidade", 120), ("cnpj", "CNPJ", 18),
          ("encarregado", "Encarregado de dados (DPO)", 120), ("email_encarregado", "E-mail do encarregado", 120),
          ("prazo_guarda", "Prazo de guarda dos dados", 200)]
_ROTULO = {c: r for c, r, _ in CAMPOS}


def ler():
    """{campo: valor} de todos os campos, vazio quando ainda não foi preenchido."""
    valores = {l["campo"]: l["valor"] for l in consultar("SELECT campo, valor FROM instituicao")}
    return {c: valores.get(c, "") for c, _, _ in CAMPOS}


def listar():
    """Para o formulário da área Config.: rótulo, valor e quem alterou por último."""
    linhas = {l["campo"]: l for l in consultar("SELECT * FROM instituicao")}
    return [{"campo": c, "rotulo": r, "maximo": m, "valor": linhas.get(c, {}).get("valor", ""),
             "alterado_por": linhas.get(c, {}).get("alterado_por"), "alterado_em": linhas.get(c, {}).get("alterado_em")}
            for c, r, m in CAMPOS]


def _cnpj(valor):
    """Aceita com ou sem pontuação, confere os dígitos verificadores e devolve no formato 00.000.000/0000-00."""
    d = re.sub(r"[.\-/\s]", "", valor)
    if not (len(d) == 14 and d.isascii() and d.isdigit()) or len(set(d)) == 1:
        raise ErroModelo(400, "CNPJ deve ter 14 dígitos")
    for n in (12, 13):
        pesos = list(range(n - 7, 1, -1)) + list(range(9, 1, -1))
        resto = sum(int(x) * p for x, p in zip(d, pesos)) % 11
        if int(d[n]) != (0 if resto < 2 else 11 - resto):
            raise ErroModelo(400, "CNPJ inválido: confira os dígitos")
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"


def salvar(dados, login):
    """dados: {campo: texto}, só os campos enviados mudam. Texto vazio apaga o valor."""
    if not isinstance(dados, dict) or not dados:
        raise ErroModelo(400, "envie os dados como {campo: valor}")
    limpos = {}
    for campo, valor in dados.items():
        if campo not in _ROTULO:
            raise ErroModelo(400, f"campo desconhecido: {campo}")
        if not isinstance(valor, str):
            raise ErroModelo(400, f"{_ROTULO[campo]} deve ser texto")
        valor = valor.strip()
        maximo = next(m for c, _, m in CAMPOS if c == campo)
        if len(valor) > maximo:
            raise ErroModelo(400, f"{_ROTULO[campo]} passa de {maximo} caracteres")
        if valor and campo == "cnpj":
            valor = _cnpj(valor)
        if valor and campo == "email_encarregado" and not EMAIL.fullmatch(valor):
            raise ErroModelo(400, "e-mail do encarregado inválido")
        limpos[campo] = valor
    with transacao() as con:
        for campo, valor in limpos.items():
            con.execute("""
                INSERT INTO instituicao (campo, valor, alterado_por, alterado_em)
                VALUES (%s, %s, %s, to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
                ON CONFLICT (campo) DO UPDATE
                   SET valor = EXCLUDED.valor, alterado_por = EXCLUDED.alterado_por, alterado_em = EXCLUDED.alterado_em""",
                        (campo, valor, login))
    return listar()


if __name__ == "__main__":  # confere a conta do CNPJ sem banco, dentro de app/:  python -m models.instituicao
    assert _cnpj("11.222.333/0001-81") == _cnpj("11222333000181") == "11.222.333/0001-81"
    for ruim in ("11.222.333/0001-82", "123", "00000000000000"):
        try:
            _cnpj(ruim)
        except ErroModelo:
            continue
        raise AssertionError(ruim)
    print("ok: CNPJ")
