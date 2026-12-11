from __future__ import annotations

import os
import sys
import threading
import uuid
import webbrowser
from datetime import date, datetime
from pathlib import Path

try:
    from flask import Flask, jsonify, request, send_file
except ImportError:
    sys.exit("O Flask não está instalado. No terminal do VS Code, rode:\n    python -m pip install flask")

from is_tcc.base import ler_anuncios
from is_tcc.lojas import reconhecer_loja
from is_tcc.coleta.extratores import Coleta, montar, plataforma_da_url, url_canonica
from is_tcc.coleta.favorito import MARCA
from is_tcc.coleta.ous import ModeloOficial, buscar_original, pasta_modelo
from is_tcc.coleta.util import idade_dominio, nome_arquivo
from is_tcc.config import config_padrao
from is_tcc.escrita import PlanilhaLocal
from is_tcc.indice import Anuncio, Avaliador
from is_tcc.xlsx import achar_planilha

import coletar  

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

AQUI = os.path.dirname(os.path.abspath(__file__))
PORTA_WEB = 8777
PAGINA = os.path.join(AQUI, "is_tcc", "interface_pagina.html")
FAVORITO = os.path.join(AQUI, "favorito_analisar.html")

app = Flask(__name__)
TRAVA = threading.Lock()
ANALISES: dict[str, dict] = {}          
_base_cache: dict = {"mtime": None, "base": []}


# ------------------------------------------------------------------ base e cálculo
def planilha() -> str:
    p = os.environ.get("TCC_PLANILHA") or achar_planilha(AQUI)
    if not p or not os.path.exists(p):
        raise RuntimeError("Planilha da base não encontrada.")
    return p


def base_atual() -> list[Anuncio]:
    p = planilha()
    m = os.path.getmtime(p)
    if _base_cache["mtime"] != (p, m):
        _base_cache["base"], _ = ler_anuncios(p)
        _base_cache["mtime"] = (p, m)
    return _base_cache["base"]


def _modelo_dict(m: ModeloOficial | None) -> dict | None:
    if not m:
        return None
    return {"nome": m.nome, "preco": m.preco, "url": m.url, "imagem": (m.imagens or [None])[0]}


def calcular(an: dict) -> dict:
    """Calcula IS v1, IS v2 e só preço para a coleta guardada em `an`."""
    c: Coleta = an["coleta"]
    orig: ModeloOficial | None = an.get("original")
    base = base_atual()
    a = Anuncio.de_dict(dict(
        id="(novo)", titulo=c.titulo, descricao=c.descricao, preco=c.preco,
        preco_ref=orig.preco if orig else None, vendedor=c.vendedor, plataforma=c.plataforma,
        url=c.url, idade_loja_meses=c.idade_meses, tamanhos=c.tamanhos, estoque=c.estoque,
        variacoes=c.cores, selo=c.selo))
    r = Avaliador(config_padrao(), base).avaliar(a, base + [a])
    an["resultado"] = r
    sinais = lambda lst: [{"nome": s.nome, "pontos": s.pontos, "detalhe": s.detalhe} for s in lst]
    canon = url_canonica(c.url)
    na_base = [x.id for x in base if x.url and url_canonica(x.url) == canon]
    return {
        "id": an["id"],
        "anuncio": {
            "titulo": c.titulo, "url": c.url, "plataforma": c.plataforma, "vendedor": c.vendedor,
            "preco": c.preco, "preco_outros": c.preco_outros, "preco_de": c.preco_de,
            "idade_meses": c.idade_meses, "fonte_idade": c.fonte_idade, "seguidores": c.seguidores,
            "avaliacoes_loja": c.avaliacoes_loja, "produtos_loja": c.produtos_loja,
            "vendidos": c.vendidos, "selo": c.selo, "tamanhos": c.tamanhos, "estoque": c.estoque,
            "cores": c.cores, "obs": c.obs, "n_fotos": len(c.imagens),
            "imagem": (c.imagens or [None])[0],
        },
        "original": _modelo_dict(orig),
        "sugestoes": [_modelo_dict(m) for m in an.get("sugestoes", [])],
        "razao_preco": r.razao_preco,
        "v1": {"valor": r.is_v1, "classe": r.classe_v1, "sinais": sinais(r.sinais_v1)},
        "v2": {"valor": r.is_v2, "classe": r.classe_v2, "sinais": sinais(r.sinais_v2)},
        "so_preco": r.suspeito_so_preco,
        "termos": r.termos_encontrados, "termos_tecnicos": r.termos_tecnicos,
        "evidencia_sugerida": coletar.sugerir_evidencia(r),
        "obs_sugerida": "; ".join(c.obs + ([f"Preço \"de\" R$ {c.preco_de:.2f}".replace(".", ",")] if c.preco_de else [])),
        "na_base": na_base,
        "loja": None if not r.loja else {"texto": r.loja.linha(), "confirmada": r.loja.confirmada,
                                         "tipo": r.loja.tipo, "fonte": r.loja.fonte},
    }


def nova_analise(c: Coleta) -> dict:
    if c.plataforma == "Site proprio" or (c.plataforma == "Netshoes" and c.vendedor.lower() == "netshoes"):
        idade, fonte = idade_dominio(c.url)
        c.idade_meses = idade
        c.fonte_idade = fonte + (" (vendido pela própria Netshoes)" if c.plataforma == "Netshoes" else "")
    try:
        sugestoes = buscar_original(c.titulo, c.descricao)
    except Exception:  # noqa: BLE001
        sugestoes = []
    an = {"id": uuid.uuid4().hex[:10], "coleta": c, "sugestoes": sugestoes,
          "original": sugestoes[0] if sugestoes else None, "page_print": None}
    ANALISES[an["id"]] = an
    return calcular(an)


# ------------------------------------------------------------------ rotas
@app.get("/")
def inicio():
    return send_file(PAGINA)


@app.get("/favorito")
def pagina_favorito():
    from is_tcc.coleta.favorito_web import gerar_pagina
    gerar_pagina(FAVORITO, f"http://127.0.0.1:{PORTA_WEB}/")
    return send_file(FAVORITO)


@app.post("/api/analisar")
def api_analisar():
    url = (request.json or {}).get("url", "").strip()
    if not url.startswith("http"):
        return jsonify(erro="Cole um link de anúncio (começando com http)."), 400
    plataforma = plataforma_da_url(url)
    if plataforma == "Shopee" or os.environ.get("TCC_SO_FAVORITO") == "1":
        return jsonify(modo="favorito", url=url)
    from is_tcc.coleta.navegador import Navegador
    with TRAVA:
        try:
            with Navegador(os.path.join(AQUI, ".perfil_navegador")) as nav:
                c, _page = nav.coletar(url)
        except SystemExit as e:
            return jsonify(erro=str(e)), 500
        except Exception as e:  # noqa: BLE001
            return jsonify(erro=f"Não consegui ler o anúncio: {e}"), 500
    return jsonify(nova_analise(c))


@app.post("/api/analisar_dados")
def api_analisar_dados():
    d = request.json or {}
    if d.get("marca") != MARCA or "dados" not in d:
        return jsonify(erro="Dados do favorito inválidos."), 400
    if d["dados"].get("erro"):
        return jsonify(erro="O favorito não encontrou o anúncio nessa página. Espere carregar e tente de novo."), 400
    c = montar(d["url"], d.get("plataforma") or plataforma_da_url(d["url"]), d["dados"])
    return jsonify(nova_analise(c))


@app.post("/api/original")
def api_original():
    d = request.json or {}
    an = ANALISES.get(d.get("id"))
    if not an:
        return jsonify(erro="Análise não encontrada; analise o anúncio de novo."), 404
    if d.get("indice") is not None:
        i = int(d["indice"])
        an["original"] = an["sugestoes"][i] if 0 <= i < len(an["sugestoes"]) else None
    else:
        try:
            preco = float(str(d.get("preco", "")).replace(".", "").replace(",", ".")) if d.get("preco") else None
        except ValueError:
            return jsonify(erro="Preço inválido."), 400
        an["original"] = ModeloOficial(nome=d.get("nome") or "", preco=preco,
                                       url=d.get("url") or "Fora do catálogo atual de ous.com.br")
    return jsonify(calcular(an))


@app.post("/api/salvar")
def api_salvar():
    d = request.json or {}
    an = ANALISES.get(d.get("id"))
    if not an:
        return jsonify(erro="Análise não encontrada; analise o anúncio de novo."), 404
    c: Coleta = an["coleta"]
    original: ModeloOficial | None = an.get("original")
    classificacao = d.get("classificacao") or ""
    nivel = d.get("nivel") or ""
    conjunto = d.get("conjunto") or "Validação"
    caminho = planilha()
    with TRAVA:
        novo_id = PlanilhaLocal(caminho).proximo_id()
        banco = os.environ.get("TCC_BANCO") or os.path.join(os.path.dirname(AQUI), "Banco de imagens")
        grupo = {"Falsificado": "Replicas", "Original": "Anuncios legitimos"}.get(classificacao, "A classificar")
        if original and original.nome:
            familia, nome_modelo = pasta_modelo(original.nome)
        else:
            familia, nome_modelo = "Outros", nome_arquivo(c.titulo, 50)
        familia_rep = "Imigrante - Ous" if (grupo == "Replicas" and familia == "Imigrante") else familia
        pasta_anuncio = os.path.join(banco, grupo, familia_rep, nome_modelo)
        pasta_oficial = os.path.join(banco, "Originais", familia, nome_modelo) if original and original.imagens else ""
        fotos = 0
        if d.get("fotos", True):
            loja = "".join(ch for ch in c.vendedor if ch.isalnum()) or "loja"
            fotos = coletar.salvar_imagens(None, c.imagens, pasta_anuncio, f"{loja}_{novo_id}")
            if pasta_oficial and not (os.path.isdir(pasta_oficial) and any(os.scandir(pasta_oficial))):
                coletar.salvar_imagens(None, original.imagens, pasta_oficial, "oficial")
        hoje = datetime.combine(date.today(), datetime.min.time())
        valores = dict(
            id=novo_id, plataforma=c.plataforma, url=c.url, data=hoje, titulo=c.titulo, descricao=c.descricao,
            preco=c.preco, preco_ref=original.preco if original else None,
            url_original=original.url if original else None,
            img_anuncio=pasta_anuncio, img_oficial=pasta_oficial or None,
            vendedor=c.vendedor, classificacao=classificacao or None, obs=d.get("obs") or None,
            conjunto=conjunto, nivel=nivel or None, evidencia=d.get("evidencia") or None,
            data_sinais=hoje, idade=c.idade_meses, fonte_idade=c.fonte_idade or None,
            seguidores=c.seguidores, avaliacoes=c.avaliacoes_loja, produtos=c.produtos_loja,
            vendidos=c.vendidos, selo=c.selo, tamanhos=c.tamanhos or None, estoque=c.estoque or None,
            cores=c.cores or None,
            loja_legitima=coletar.valor_loja(reconhecer_loja(c.vendedor, c.plataforma, c.url, c.selo)),
        )
        try:
            coletar.gravar(caminho, [(valores, pasta_anuncio)])
        except SystemExit as e:
            return jsonify(erro=str(e)), 500
        _base_cache["mtime"] = None
    if url_canonica(c.url) not in {url_canonica(u) for _, u in PlanilhaLocal(caminho).urls() if u}:
        return jsonify(erro="O anúncio não foi gravado (já estava na base?)."), 409
    return jsonify(ok=True, id=valores["id"], fotos=fotos, pasta=pasta_anuncio, planilha=caminho)


def main():
    try:
        print(f"Planilha: {planilha()}")
    except RuntimeError as e:
        sys.exit(str(e))
    endereco = f"http://127.0.0.1:{PORTA_WEB}/"
    print(f"Interface aberta em {endereco}  (Ctrl+C aqui encerra)")
    if os.environ.get("TCC_NAO_ABRIR") != "1":
        threading.Timer(1.2, lambda: webbrowser.open(endereco)).start()
    app.run(host="127.0.0.1", port=PORTA_WEB, debug=False, threaded=False)


if __name__ == "__main__":
    main()
