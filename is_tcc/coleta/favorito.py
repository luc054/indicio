"""Favorito (bookmarklet) para coletar no SEU Chrome, na aba onde você já está logado.

Clicando no favorito numa página de anúncio, os mesmos scripts de leitura do coletor
rodam na página e aparece um botão "Copiar dados". O coletar.py --colar lê esses dados
da área de transferência e segue o fluxo normal (original, IS, fotos e planilha).
"""
from __future__ import annotations

import json
import urllib.parse

from .extratores import JS_GENERICO, JS_MERCADO_LIVRE, JS_NETSHOES, JS_ROLAR, JS_SHOPEE

MARCA = "TCC_COLETOR_V1"


def codigo_favorito() -> str:
    js = (
        "(async()=>{"
        "const H=location.hostname;"
        "const P=/shopee\\./.test(H)?'Shopee':/mercadoli/.test(H)?'Mercado Livre':/netshoes\\./.test(H)?'Netshoes':'Site proprio';"
        f"const ROLAR={JS_ROLAR};"
        f"const EX={{'Shopee':{JS_SHOPEE},'Mercado Livre':{JS_MERCADO_LIVRE},'Netshoes':{JS_NETSHOES},'Site proprio':{JS_GENERICO}}};"
        "const aviso=document.createElement('div');"
        "aviso.style.cssText='position:fixed;z-index:2147483647;top:16px;right:16px;background:#1d1d1f;color:#fff;"
        "padding:14px 16px;border-radius:10px;font:14px/1.4 sans-serif;box-shadow:0 6px 24px rgba(0,0,0,.35);max-width:320px';"
        "aviso.textContent='Coletor TCC: lendo o anúncio...';document.body.appendChild(aviso);"
        "await ROLAR();"
        "let d;try{d=EX[P]()}catch(e){d={erro:String(e)}}"
        f"const j=JSON.stringify({{marca:'{MARCA}',url:location.href,plataforma:P,dados:d}});"
        "aviso.innerHTML='';"
        "const t=document.createElement('div');"
        "t.textContent=d.erro?('Não achei o anúncio nesta página ('+d.erro+').'):('Lido: '+(d.titulo||'').slice(0,70));"
        "const b=document.createElement('button');b.textContent='Copiar dados para o coletor';"
        "b.style.cssText='margin-top:10px;padding:8px 12px;border:0;border-radius:6px;background:#ee4d2d;color:#fff;font-weight:600;cursor:pointer';"
        "const x=document.createElement('button');x.textContent='Fechar';"
        "x.style.cssText='margin:10px 0 0 8px;padding:8px 10px;border:0;border-radius:6px;background:#555;color:#fff;cursor:pointer';"
        "x.onclick=()=>aviso.remove();"
        "b.onclick=async()=>{try{await navigator.clipboard.writeText(j)}catch(e){"
        "const a=document.createElement('textarea');a.value=j;document.body.appendChild(a);a.select();document.execCommand('copy');a.remove()}"
        "b.textContent='Copiado! Volte ao terminal e aperte Enter';setTimeout(()=>aviso.remove(),5000)};"
        "aviso.append(t,b,x);"
        "})();"
    )
    return "javascript:" + urllib.parse.quote(js, safe="")


def gerar_pagina(caminho: str) -> str:
    href = codigo_favorito()
    html = f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<title>Favorito do coletor TCC</title>
<style>body{{font:16px/1.5 system-ui,sans-serif;max-width:720px;margin:40px auto;padding:0 16px;color:#222}}
a.fav{{display:inline-block;padding:10px 16px;background:#ee4d2d;color:#fff;border-radius:8px;
text-decoration:none;font-weight:700}} code{{background:#eee;padding:1px 5px;border-radius:4px}}</style></head>
<body><h1>Favorito do coletor TCC</h1>
<p>1. Mostre a barra de favoritos do Chrome (<code>Ctrl+Shift+B</code>).</p>
<p>2. <b>Arraste</b> este botão para a barra de favoritos:</p>
<p><a class="fav" href="{href}">Coletor TCC</a></p>
<p>3. No terminal, rode <code>python coletar.py --colar</code>.</p>
<p>4. No seu Chrome (logado), abra o anúncio, clique no favorito <b>Coletor TCC</b> e depois em
<b>Copiar dados para o coletor</b>. Volte ao terminal e aperte Enter. Repita para os próximos anúncios.</p>
<p>Se o coletor for atualizado, gere esta página de novo com <code>python coletar.py --favorito</code>
e substitua o favorito.</p>
</body></html>"""
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(html)
    return caminho


def ler_colado(texto: str) -> dict | None:
    try:
        d = json.loads(texto)
    except (ValueError, TypeError):
        return None
    if not isinstance(d, dict) or d.get("marca") != MARCA or "dados" not in d:
        return None
    return d
