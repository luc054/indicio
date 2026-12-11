from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import sys
from datetime import date, datetime

from is_tcc.base import ler_anuncios
from is_tcc.coleta.extratores import Coleta, montar, url_canonica
from is_tcc.coleta.ous import ModeloOficial, buscar_original, pasta_modelo
from is_tcc.coleta.util import AGENTE, idade_dominio, nome_arquivo, preco_br
from is_tcc.config import config_padrao
from is_tcc.escrita import PlanilhaLocal
from is_tcc.indice import Anuncio, Avaliador, brl, pct
from is_tcc.lojas import reconhecer_loja
from is_tcc.relatorio import texto_resultado
from is_tcc.xlsx import achar_planilha

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

AQUI = os.path.dirname(os.path.abspath(__file__))
AUTO = False   


# ------------------------------------------------------------------ entrada
def perguntar(texto: str, padrao: str = "") -> str:
    if AUTO:
        return padrao
    sufixo = f" [{padrao}]" if padrao else ""
    v = input(f"{texto}{sufixo}: ").strip()
    return v or padrao


def escolher(texto: str, opcoes: list[str], padrao: int = 1) -> int:
    for i, o in enumerate(opcoes, start=1):
        print(f"  {i}) {o}")
    while True:
        v = perguntar(texto, str(padrao))
        if v.isdigit() and 0 <= int(v) <= len(opcoes):
            return int(v)
        print("  (digite um dos números)")


# ------------------------------------------------------------------ etapas
CAMPOS_EDITAVEIS = [
    ("titulo", "Título"), ("preco", "Preço usado (Pix quando houver)"), ("preco_outros", "Preço outros meios"),
    ("vendedor", "Vendedor"), ("idade_meses", "Idade da loja (meses)"), ("seguidores", "Seguidores"),
    ("avaliacoes_loja", "Avaliações da loja"), ("produtos_loja", "Produtos na loja"),
    ("vendidos", "Vendidos"), ("selo", "Selo"), ("tamanhos", "Tamanhos"), ("estoque", "Estoque"),
    ("cores", "Cores (separadas por ' | ')"),
]


def mostrar_e_corrigir(c: Coleta):
    while True:
        print("\nDados lidos do anúncio:")
        for i, (campo, rotulo) in enumerate(CAMPOS_EDITAVEIS, start=1):
            v = getattr(c, campo)
            if campo.startswith("preco") and v is not None:
                v = brl(v)
            print(f"  {i:2d}) {rotulo}: {v if v not in (None, '') else '-'}")
        print(f"      Descrição: {len(c.descricao)} caracteres | Fotos encontradas: {len(c.imagens)}")
        for o in c.obs:
            print(f"      Obs.: {o}")
        v = perguntar("Número do campo para corrigir (Enter = está certo)")
        if not v:
            return
        if not v.isdigit() or not 1 <= int(v) <= len(CAMPOS_EDITAVEIS):
            continue
        campo, rotulo = CAMPOS_EDITAVEIS[int(v) - 1]
        novo = perguntar(f"Novo valor para {rotulo}")
        if campo in ("preco", "preco_outros", "idade_meses", "seguidores", "avaliacoes_loja",
                     "produtos_loja", "vendidos"):
            setattr(c, campo, preco_br(novo) if novo else None)
        else:
            setattr(c, campo, novo)


def escolher_original(c: Coleta) -> ModeloOficial | None:
    print("\nProcurando o modelo no catálogo da Öus...")
    sugestoes = buscar_original(c.titulo, c.descricao)
    opcoes = [f"{m.nome} - {brl(m.preco)}" for m in sugestoes]
    opcoes.append("Digitar manualmente (modelo fora do catálogo)")
    if not sugestoes:
        print("  Nenhuma sugestão encontrada.")
    print("Modelo original de referência (0 = deixar em branco):")
    n = escolher("Escolha", opcoes, 1 if sugestoes else len(opcoes))
    if n == 0:
        return None
    if n <= len(sugestoes):
        return sugestoes[n - 1]
    nome = perguntar("Nome do modelo (ex.: Imigrante Mescla)")
    preco = preco_br(perguntar("Preço de referência (ex.: 449,90)"))
    url = perguntar("URL do produto original", "Fora do catálogo atual de ous.com.br")
    return ModeloOficial(nome=nome, preco=preco, url=url)


def valor_loja(loja) -> str | None:
    """Valor da coluna "Loja legítima reconhecida": Sim (exato), Conferir (nome parecido) ou vazio."""
    if not loja:
        return None
    return "Sim" if loja.confirmada else "Conferir"


def sugerir_evidencia(r) -> str:
    partes = []
    if r.loja:
        partes.append(r.loja.linha().rstrip("."))
    if r.razao_preco is not None:
        abaixo = 1 - r.razao_preco
        if r.faixa_preco:
            partes.append(f"Preço {pct(abaixo)} abaixo do oficial")
        else:
            partes.append(f"Preço compatível com o oficial ({pct(abaixo)} abaixo)" if abaixo > 0
                          else "Preço igual ou acima do oficial")
    if r.termos_fortes:
        partes.append("termos " + ", ".join(f'"{t}"' for t in r.termos_fortes))
    for s in r.sinais_v2:
        if s.pontos > 0 and not s.nome.startswith("Preço") and s.nome != "Termo forte":
            partes.append(f"{s.nome.lower()} ({s.detalhe})")
    if r.termos_tecnicos:
        partes.append("descrição com termos técnicos do fabricante (" + ", ".join(r.termos_tecnicos[:4]) + ")")
    return "; ".join(partes) + "."


def baixar_direto(u: str) -> bytes | None:
    import urllib.request
    try:
        req = urllib.request.Request(u, headers={"User-Agent": AGENTE, "Referer": u})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read()
    except Exception:  # noqa: BLE001
        return None


def salvar_imagens(nav, urls: list[str], pasta: str, prefixo: str) -> int:
    os.makedirs(pasta, exist_ok=True)
    n = 0
    for i, u in enumerate(urls, start=1):
        dados = nav.baixar(u) if nav else baixar_direto(u)
        if not dados or len(dados) < 2000:
            continue
        ext = os.path.splitext(u.split("?")[0])[1].lower()
        if ext not in (".jpg", ".jpeg", ".png", ".webp"):
            ext = ".jpg"
        with open(os.path.join(pasta, f"{prefixo}_{i}{ext}"), "wb") as f:
            f.write(dados)
        n += 1
    return n


def coletar_um(url: str, args, nav, planilha: PlanilhaLocal, base: list[Anuncio], pendentes: list,
               dados_json: dict | None = None):
    print("\n" + "=" * 78 + f"\nLink: {url}")
    canon = url_canonica(url)
    existentes = planilha.urls() + [(v["id"], v["url"]) for v, _ in pendentes]
    repetidos = [i for i, u in existentes if u and url_canonica(u) == canon]
    if repetidos:
        print(f"Este anúncio já está na base: {', '.join(repetidos)}. Pulando.")
        return None

    if dados_json is not None:
        c, page = montar(url, dados_json["plataforma"], dados_json["dados"]), None
    else:
        c, page = nav.coletar(url)
    print(f"Plataforma: {c.plataforma}  |  {c.titulo}")

    # idade do domínio para sites próprios e para anúncios vendidos pela própria Netshoes
    if c.plataforma == "Site proprio" or (c.plataforma == "Netshoes" and c.vendedor.lower() == "netshoes"):
        idade, fonte = idade_dominio(url)
        c.idade_meses, c.fonte_idade = idade, fonte + (" (vendido pela própria Netshoes)" if c.plataforma == "Netshoes" else "")

    mostrar_e_corrigir(c)
    original = escolher_original(c)

    novo_id = planilha.proximo_id(len(pendentes))
    loja = reconhecer_loja(c.vendedor, c.plataforma, url, c.selo)
    if loja:
        print("\n" + loja.linha())
        if loja.confirmada:
            print("  Evidência independente para classificar o anúncio como legítimo (nível Confirmado).")
        else:
            print("  Confira se é a mesma loja antes de usar como evidência.")
    print("\nClassificação manual (o seu rótulo de pesquisa):")
    k = escolher("Classificação", ["Falsificado", "Original", "Deixar em branco"], 2 if loja and loja.confirmada else 3)
    classificacao = {1: "Falsificado", 2: "Original"}.get(k, "")
    nivel = ""
    if classificacao:
        padrao = 1 if (classificacao == "Original" and loja and loja.confirmada) else 2
        nivel = ["Confirmado", "Por indícios"][escolher("Nível de evidência", ["Confirmado", "Por indícios"], padrao) - 1]
    conjunto = args.conjunto

    a = Anuncio.de_dict(dict(
        id=novo_id, titulo=c.titulo, descricao=c.descricao, preco=c.preco,
        preco_ref=original.preco if original else None, vendedor=c.vendedor, plataforma=c.plataforma,
        url=url, classificacao_manual=classificacao, conjunto=conjunto, nivel_evidencia=nivel,
        idade_loja_meses=c.idade_meses, tamanhos=c.tamanhos, estoque=c.estoque, variacoes=c.cores,
        selo=c.selo))
    r = Avaliador(config_padrao(), base).avaliar(a, base + [a])
    print("\n" + texto_resultado(r))

    evidencia = perguntar("\nEvidência da classificação (Enter = usar a sugestão)", sugerir_evidencia(r)) if classificacao else ""
    obs_auto = "; ".join(c.obs + ([f"Preço \"de\" R$ {c.preco_de:.2f}".replace(".", ",")] if c.preco_de else []))
    obs = perguntar("Observações (Enter = usar o texto automático)", obs_auto)

    # pastas de imagens
    banco = args.banco
    grupo = {"Falsificado": "Replicas", "Original": "Anuncios legitimos"}.get(classificacao, "A classificar")
    if original and original.nome:
        familia, nome_modelo = pasta_modelo(original.nome)
    else:
        familia, nome_modelo = "Outros", nome_arquivo(c.titulo, 50)
    familia_rep = "Imigrante - Ous" if (grupo == "Replicas" and familia == "Imigrante") else familia
    pasta_anuncio = os.path.join(banco, grupo, familia_rep, nome_modelo)
    pasta_oficial = os.path.join(banco, "Originais", familia, nome_modelo) if original and original.imagens else ""
    loja_tag = re.sub(r"[^A-Za-z0-9]+", "", c.vendedor) or "loja"

    if not args.sem_fotos:
        n = salvar_imagens(nav, c.imagens, pasta_anuncio, f"{loja_tag}_{novo_id}")
        print(f"\n{n} foto(s) do anúncio salvas em {pasta_anuncio}")
        if page is not None:
            page.evaluate("() => window.scrollTo(0, 0)")
            page.wait_for_timeout(800)
            arq = os.path.join(pasta_anuncio, f"Print anuncio - {novo_id} - {nome_arquivo(c.vendedor, 40)}.jpg")
            page.screenshot(path=arq, type="jpeg", quality=85)
            print(f"Print salvo: {arq}")
        else:
            print("Print: tire pelo Windows (Win+Shift+S) e salve nessa mesma pasta, se quiser.")
        if pasta_oficial:
            ja = os.path.isdir(pasta_oficial) and any(os.scandir(pasta_oficial))
            if ja:
                print(f"Fotos oficiais já existem em {pasta_oficial}")
            else:
                n = salvar_imagens(nav, original.imagens, pasta_oficial, "oficial")
                print(f"{n} foto(s) oficiais salvas em {pasta_oficial}")

    hoje = datetime.combine(date.today(), datetime.min.time())
    valores = dict(
        id=novo_id, plataforma=c.plataforma, url=url, data=hoje, titulo=c.titulo, descricao=c.descricao,
        preco=c.preco, preco_ref=original.preco if original else None,
        url_original=original.url if original else None,
        img_anuncio=pasta_anuncio, img_oficial=pasta_oficial or None,
        vendedor=c.vendedor, classificacao=classificacao or None, obs=obs or None,
        conjunto=conjunto, nivel=nivel or None, evidencia=evidencia or None,
        data_sinais=hoje, idade=c.idade_meses, fonte_idade=c.fonte_idade or None,
        seguidores=c.seguidores, avaliacoes=c.avaliacoes_loja, produtos=c.produtos_loja,
        vendidos=c.vendidos, selo=c.selo, tamanhos=c.tamanhos or None, estoque=c.estoque or None,
        cores=c.cores or None, loja_legitima=valor_loja(loja),
    )
    if args.nao_gravar:
        print("\n(--nao-gravar: a planilha não foi alterada)")
        return valores
    pendentes.append((valores, pasta_anuncio))
    base.append(a)
    print(f"\n{novo_id} pronto para gravar.")
    return valores


def main(argv=None):
    global AUTO
    ap = argparse.ArgumentParser(description="Coleta anúncios pelo link e grava na planilha local.")
    ap.add_argument("links", nargs="*", help="um ou mais links de anúncio")
    ap.add_argument("--arquivo", help="arquivo .txt com um link por linha")
    ap.add_argument("--planilha", help="planilha local (padrão: Base_Dados_Anuncios_TCC*.xlsx mais recente)")
    ap.add_argument("--conjunto", default="Validação", help="Validação (padrão) ou Calibração")
    ap.add_argument("--banco", default=os.path.join(os.path.dirname(AQUI), "Banco de imagens"),
                    help="pasta do Banco de imagens")
    ap.add_argument("--sem-fotos", action="store_true", help="não salvar fotos nem print")
    ap.add_argument("--nao-gravar", action="store_true", help="só mostrar o resultado, sem alterar a planilha")
    ap.add_argument("--colar", action="store_true",
                    help="usar o seu Chrome logado: clique no favorito 'Coletor TCC' em cada anúncio")
    ap.add_argument("--favorito", action="store_true", help="gerar a página com o favorito 'Coletor TCC'")
    ap.add_argument("--login", action="store_true", help="abrir o navegador do coletor para fazer login na Shopee")
    ap.add_argument("--dados", help=argparse.SUPPRESS)      # teste: JSON já extraído, sem navegador
    ap.add_argument("--sim", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    AUTO = args.sim

    if args.favorito:
        from is_tcc.coleta.favorito import gerar_pagina
        import webbrowser
        from pathlib import Path
        arq = gerar_pagina(os.path.join(AQUI, "favorito_coletor.html"))
        print(f"Página do favorito: {arq}\nAbra no Chrome e arraste o botão para a barra de favoritos.")
        webbrowser.open(Path(arq).resolve().as_uri())
        return
    if args.login:
        from is_tcc.coleta.navegador import Navegador
        with Navegador(os.path.join(AQUI, ".perfil_navegador")) as nav:
            nav.login_shopee()
        return

    links = list(args.links)
    if args.arquivo:
        with open(args.arquivo, encoding="utf-8") as f:
            links += [l.strip() for l in f if l.strip() and not l.startswith("#")]
    if not links and not args.dados and not args.colar:
        print("\nO que você quer fazer?\n"
              "  1) Coletar anúncios pelo link (navegador do coletor)\n"
              "  2) Coletar pelo SEU Chrome logado (favorito 'Coletor TCC')\n"
              "  3) Fazer login na Shopee no navegador do coletor\n"
              "  4) Abrir a página do favorito 'Coletor TCC'\n"
              "  Ou cole direto um link de anúncio.")
        v = input("Escolha: ").strip()
        if v.startswith("http"):
            links = [v]
        elif v == "2":
            args.colar = True
        elif v in ("3", "4"):
            return main((["--login"] if v == "3" else ["--favorito"]) + (argv or []))
        elif v == "1":
            print("Cole um link por linha e deixe a linha vazia para começar:")
            while True:
                l = input("> ").strip()
                if not l:
                    break
                if l.startswith("http"):
                    links.append(l)
                else:
                    print("  (isso não parece um link; ignorado)")
        else:
            sys.exit("Opção inválida.")
    links = [l for l in links if l.startswith("http") or print(f"Ignorado (não é link): {l}")]
    if not links and not args.dados and not args.colar:
        sys.exit("Nenhum link informado.")

    caminho = args.planilha or achar_planilha(AQUI)
    if not caminho or not os.path.exists(caminho):
        sys.exit("Planilha não encontrada. Informe com --planilha CAMINHO.")
    print(f"Planilha: {caminho}")
    planilha = PlanilhaLocal(caminho)
    base, _ = ler_anuncios(caminho)

    feitos = 0
    pendentes: list = []
    if args.colar:
        modo_colar(args, planilha, base, pendentes)
    elif args.dados:
        with open(args.dados, encoding="utf-8") as f:
            lote = json.load(f)
        for item in (lote if isinstance(lote, list) else [lote]):
            if coletar_um(item["url"], args, None, planilha, base, pendentes, item):
                feitos += 1
    else:
        from is_tcc.coleta.navegador import Navegador
        with Navegador(os.path.join(AQUI, ".perfil_navegador")) as nav:
            for url in links:
                try:
                    if coletar_um(url, args, nav, planilha, base, pendentes):
                        feitos += 1
                except KeyboardInterrupt:
                    print("\nInterrompido.")
                    break
                except Exception as e:  # noqa: BLE001
                    print(f"\nErro ao coletar {url}: {e}")

    if pendentes and not args.nao_gravar:
        gravar(caminho, pendentes)


def ler_area_transferencia() -> str:
    try:
        import tkinter
        r = tkinter.Tk()
        r.withdraw()
        t = r.clipboard_get()
        r.destroy()
        return t
    except Exception:  # noqa: BLE001
        return ""


def modo_colar(args, planilha, base, pendentes):
    from is_tcc.coleta.favorito import ler_colado
    print("\nModo favorito: use o SEU Chrome, já logado.\n"
          "Em cada anúncio: clique no favorito 'Coletor TCC' > 'Copiar dados para o coletor',\n"
          "volte aqui e aperte Enter. Digite 'fim' para terminar e gravar na planilha.\n"
          "(Ainda não tem o favorito? Rode: python coletar.py --favorito)")
    ultimo = None
    while True:
        v = input("\nEnter = ler o anúncio copiado | fim = terminar: ").strip().lower()
        if v in ("fim", "sair", "q"):
            break
        d = ler_colado(ler_area_transferencia())
        if not d:
            print("Não encontrei dados do coletor na área de transferência. Clique em "
                  "'Copiar dados para o coletor' no anúncio e tente de novo.")
            continue
        if d["dados"].get("erro"):
            print(f"O favorito não achou o anúncio nessa página: {d['dados']['erro']}")
            continue
        if d["url"] == ultimo:
            print("Esse anúncio acabou de ser lido. Copie o próximo.")
            continue
        ultimo = d["url"]
        try:
            coletar_um(d["url"], args, None, planilha, base, pendentes, d)
        except Exception as e:  # noqa: BLE001
            print(f"Erro: {e}")


def renomear_arquivos(pasta: str, antigo: str, novo: str):
    if not pasta or not os.path.isdir(pasta):
        return
    for nome in os.listdir(pasta):
        if antigo in nome:
            os.replace(os.path.join(pasta, nome), os.path.join(pasta, nome.replace(antigo, novo)))


def gravar(caminho: str, pendentes: list):
    """Reabre a planilha logo antes de gravar (pega alterações feitas no Excel Online durante a
    coleta), confere IDs e repetidos, acrescenta as linhas e salva."""
    import time
    planilha = None
    for tentativa in range(5):
        try:
            planilha = PlanilhaLocal(caminho)
            break
        except PermissionError:
            print("A planilha está em uso (OneDrive sincronizando ou Excel aberto). Tentando de novo...")
            time.sleep(4)
    if planilha is None:
        sys.exit("Não consegui abrir a planilha para gravar. Feche o Excel e rode de novo.")

    ja = {url_canonica(u) for _, u in planilha.urls() if u}
    gravados = []
    for valores, pasta in pendentes:
        if url_canonica(valores["url"]) in ja:
            print(f"{valores['id']}: o anúncio foi incluído na planilha por outra via durante a coleta. Não gravado.")
            continue
        certo = planilha.proximo_id()
        if valores["id"] != certo:
            print(f"Linhas novas apareceram na planilha durante a coleta: {valores['id']} vira {certo}.")
            renomear_arquivos(pasta, valores["id"], certo)
            valores["id"] = certo
        linha = planilha.adicionar(valores)
        ja.add(url_canonica(valores["url"]))
        gravados.append(f"{valores['id']} (linha {linha})")
    if not gravados:
        return

    for tentativa in range(5):
        try:
            backup = planilha.salvar(os.path.join(AQUI, "backup_planilha"))
            break
        except PermissionError:
            print("A planilha está em uso. Tentando de novo...")
            time.sleep(4)
    else:
        reserva = os.path.join(AQUI, datetime.now().strftime("Base_Dados_Anuncios_TCC_pendente_%Y%m%d_%H%M.xlsx"))
        planilha.wb.save(reserva)
        sys.exit(f"Não consegui salvar na planilha. As linhas foram salvas em {reserva}.")

    print(f"\nGravado(s) em {caminho}: {', '.join(gravados)}")
    print(f"Cópia de segurança da versão anterior: {backup}")
    if "onedrive" in caminho.lower():
        print("O OneDrive envia a planilha para a nuvem em alguns segundos. "
              "Se ela estiver aberta no Excel Online, recarregue a página.")
    else:
        print("Abra a planilha no Excel para recalcular as fórmulas.")


if __name__ == "__main__":
    main()
