"""Teste de carga (RNF04): vários usuários ao mesmo tempo nas telas principais, com o mesmo servidor do Docker
(Waitress, 8 threads, auditoria ligada) e o banco com os 5000 alunos e o modelo treinado, num esquema próprio.

O servidor roda num processo à parte, como no container: se rodasse junto com os 50 "navegadores" do teste, os dois
disputariam o mesmo processo Python e a medida sairia pior do que a realidade.

Cada usuário entra e, em RODADAS voltas, pede o que as telas principais pedem: a lista de alunos com o risco (Painel
e Monitoramento), as medidas do Painel, as turmas e a ficha de um aluno. Metade é secretaria (vê os 5000 alunos) e
metade são professores (só os das próprias turmas). Cada usuário entra com a própria conta, como 50 pessoas de verdade:
as secretarias são criadas no esquema do teste (o login barra muitas tentativas ao mesmo tempo na mesma conta).
Meta: 95% das respostas abaixo de META_S em cada tela.

Rodar:  docker compose exec web python testes/teste_carga.py [usuarios] [rodadas]     (padrão: 50 e 3, ~1 min)
"""
import http.cookiejar
import json
import multiprocessing
import statistics
import sys
import threading
import time
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ / "app"), str(RAIZ / "scripts")]  # o sistema fica em app/ e o importador em scripts/

ESQUEMA = "teste_carga"
SENHA_CARGA = "Carga#Teste2026"  # das secretarias criadas no esquema do teste
META_S = 2.0
PORTA = 5099


def servir():
    """Processo do servidor: o mesmo Waitress do container, apontado para o esquema do teste."""
    from waitress import serve

    import Espiada
    import iniciar
    from models import banco
    banco.ESQUEMA = ESQUEMA  # o esquema já foi montado pelo processo do teste
    iniciar.esquentar()  # como na subida do container
    Espiada.app.config["SESSION_COOKIE_SECURE"] = False  # o teste fala HTTP direto com o servidor, sem o proxy
    serve(Espiada.app, host="127.0.0.1", port=PORTA, threads=iniciar.THREADS, _quiet=True)


def no_ar():
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORTA}/sobre.html", timeout=1)
        return True
    except OSError:
        return False


def main(usuarios, rodadas):
    from importar import LOGINS_PADRAO, importar
    from models import banco, treino, usuario as usuarios_db
    senhas = {perfil: senha for _, perfil, senha, _ in LOGINS_PADRAO}

    banco.usar_esquema_de_teste(ESQUEMA)  # esquema próprio, recriado vazio: não mexe nos dados de verdade
    importar()
    for n in range(usuarios // 2 + 1):  # uma conta por secretaria simulada
        usuarios_db.criar(f"secretaria{n}@simpa.test", "secretaria", f"Secretaria {n}", SENHA_CARGA)
    treino.treinar()
    servidor = multiprocessing.get_context("spawn").Process(target=servir, daemon=True)
    servidor.start()
    for _ in range(120):
        if no_ar():
            break
        time.sleep(0.5)
    else:
        raise AssertionError("o servidor do teste não subiu")

    tempos, erros, trava = {}, [], threading.Lock()  # tempos: tela -> segundos de cada resposta

    def usuario(i, largada):
        """Um navegador: cookies próprios, login e as telas principais."""
        navegador = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        secretaria = i % 2 == 0
        login = f"secretaria{i // 2}@simpa.test" if secretaria else f"docente{i // 2 + 2}@simpa.test"

        def pedir(tela, caminho, corpo=None):
            dados = None if corpo is None else json.dumps(corpo).encode()
            pedido = urllib.request.Request(f"http://127.0.0.1:{PORTA}{caminho}", dados,
                                            {"Content-Type": "application/json"})
            inicio = time.perf_counter()
            try:
                with navegador.open(pedido, timeout=120) as r:
                    texto = r.read()
            except Exception as e:
                with trava:
                    erros.append(f"{login} {caminho}: {e}")
                return None
            with trava:
                tempos.setdefault(tela, []).append(time.perf_counter() - inicio)
            return texto

        largada.wait()  # todos começam juntos
        pedir("login", "/api/login", {"login": login, "senha": SENHA_CARGA if secretaria else senhas["professor"]})
        matricula = None
        for _ in range(rodadas):
            lista = pedir("lista de alunos", "/api/alunos")
            if matricula is None and lista:  # o navegador lê a lista uma vez para escolher um aluno
                alunos = json.loads(lista)
                matricula = alunos[i % len(alunos)]["matricula"]
            pedir("medidas do painel", "/api/estatisticas/descritiva")
            pedir("turmas", "/api/turmas")
            pedir("ficha do aluno", f"/api/alunos/{matricula or 'AES0001'}")

    largada = threading.Barrier(usuarios)
    grupo = [threading.Thread(target=usuario, args=(i, largada)) for i in range(usuarios)]
    inicio = time.perf_counter()
    for t in grupo:
        t.start()
    for t in grupo:
        t.join()
    total = time.perf_counter() - inicio
    servidor.terminate()

    def p95(valores):
        return statistics.quantiles(valores, n=20, method="inclusive")[-1] if len(valores) > 1 else valores[0]

    print(f"{usuarios} usuários ao mesmo tempo, {rodadas} rodadas, {sum(map(len, tempos.values()))} respostas "
          f"em {total:.1f} s")
    print(f"{'tela':<20}{'pedidos':>9}{'mediana':>10}{'p95':>9}{'máximo':>9}")
    for tela, valores in tempos.items():
        print(f"{tela:<20}{len(valores):>9}{statistics.median(valores):>9.2f}s{p95(valores):>8.2f}s{max(valores):>8.2f}s")
    assert not erros, erros[:5]
    lentas = {tela: round(p95(v), 2) for tela, v in tempos.items() if p95(v) >= META_S}
    assert not lentas, f"acima da meta de {META_S} s no p95: {lentas}"
    print(f"ok: com {usuarios} usuários, 95% das respostas de cada tela ficaram abaixo de {META_S} s")


if __name__ == "__main__":  # o processo do servidor (spawn) importa este arquivo de novo: nada roda fora daqui
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 50, int(sys.argv[2]) if len(sys.argv) > 2 else 3)
