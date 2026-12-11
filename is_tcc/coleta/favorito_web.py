"""Favorito "Analisar (TCC)" para a interface web: lê o anúncio na página aberta (no seu
Chrome, já logado) e abre o resultado na interface local (http://127.0.0.1:8777)."""
from __future__ import annotations

import urllib.parse

from .extratores import JS_GENERICO, JS_MERCADO_LIVRE, JS_NETSHOES, JS_ROLAR, JS_SHOPEE
from .favorito import MARCA


def codigo_favorito(endereco: str) -> str:
    js = (
        "(async()=>{"
        "const H=location.hostname;"
        "const P=/shopee\\./.test(H)?'Shopee':/mercadoli/.test(H)?'Mercado Livre':/netshoes\\./.test(H)?'Netshoes':'Site proprio';"
        f"const ROLAR={JS_ROLAR};"
        f"const EX={{'Shopee':{JS_SHOPEE},'Mercado Livre':{JS_MERCADO_LIVRE},'Netshoes':{JS_NETSHOES},'Site proprio':{JS_GENERICO}}};"
        "const aviso=document.createElement('div');"
        "aviso.style.cssText='position:fixed;z-index:2147483647;top:16px;right:16px;background:#14213d;color:#fff;"
        "padding:14px 16px;border-radius:10px;font:14px/1.4 sans-serif;box-shadow:0 6px 24px rgba(0,0,0,.35);max-width:320px';"
        "aviso.textContent='Analisar (TCC): lendo o anúncio...';document.body.appendChild(aviso);"
        "await ROLAR();"
        "let d;try{d=EX[P]()}catch(e){d={erro:String(e)}}"
        f"const j=JSON.stringify({{marca:'{MARCA}',url:location.href,plataforma:P,dados:d}});"
        "aviso.innerHTML='';"
        "const t=document.createElement('div');"
        "t.textContent=d.erro?('Não achei o anúncio nesta página ('+d.erro+').'):('Lido: '+(d.titulo||'').slice(0,70));"
        "const b=document.createElement('button');b.textContent='Ver análise';"
        "b.style.cssText='margin-top:10px;padding:8px 12px;border:0;border-radius:6px;background:#fca311;color:#14213d;font-weight:700;cursor:pointer';"
        "const x=document.createElement('button');x.textContent='Fechar';"
        "x.style.cssText='margin:10px 0 0 8px;padding:8px 10px;border:0;border-radius:6px;background:#555;color:#fff;cursor:pointer';"
        "x.onclick=()=>aviso.remove();"
        f"b.onclick=()=>{{window.open('{endereco}#'+encodeURIComponent(j),'tcc_interface');aviso.remove()}};"
        "if(!d.erro)aviso.append(t,b,x);else aviso.append(t,x);"
        "})();"
    )
    return "javascript:" + urllib.parse.quote(js, safe="")


def gerar_pagina(caminho: str, endereco: str) -> str:
    href = codigo_favorito(endereco)
    html = f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<title>Favorito Analisar (TCC)</title>
<style>body{{font:16px/1.5 system-ui,sans-serif;max-width:720px;margin:40px auto;padding:0 16px;color:#222}}
a.fav{{display:inline-block;padding:10px 16px;background:#fca311;color:#14213d;border-radius:8px;
text-decoration:none;font-weight:700}} code{{background:#eee;padding:1px 5px;border-radius:4px}}</style></head>
<body><h1>Favorito "Analisar (TCC)"</h1>
<p>1. Mostre a barra de favoritos do Chrome (<code>Ctrl+Shift+B</code>).</p>
<p>2. <b>Arraste</b> este botão para a barra de favoritos:</p>
<p><a class="fav" href="{href}">Analisar (TCC)</a></p>
<p>3. Com a interface aberta (<code>python interface.py</code>), entre no anúncio no seu Chrome,
clique no favorito e depois em <b>Ver análise</b>. O resultado aparece na interface.</p>
<p><a href="{endereco}">Voltar para a interface</a></p>
</body></html>"""
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(html)
    return caminho
