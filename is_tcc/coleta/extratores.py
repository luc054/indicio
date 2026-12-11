"""Leitura dos dados de um anúncio na página aberta no navegador.

Cada plataforma tem um script (JavaScript) que roda dentro da página e devolve os
campos encontrados. O Python só padroniza os valores. Se o layout de um site mudar,
basta ajustar o script correspondente.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

from .util import dominio, meses_desde, preco_br, quantidade_br


@dataclass
class Coleta:
    url: str
    plataforma: str
    titulo: str = ""
    descricao: str = ""
    preco: float | None = None            # preço usado no IS (Pix quando houver)
    preco_outros: float | None = None     # cartão / sem cupom
    preco_de: float | None = None         # preço "de" riscado
    vendedor: str = ""
    idade_meses: float | None = None
    fonte_idade: str = ""
    seguidores: float | None = None
    avaliacoes_loja: float | None = None
    produtos_loja: float | None = None
    vendidos: float | None = None
    selo: str = "Não"
    tamanhos: str = ""
    estoque: str = ""
    cores: str = ""
    imagens: list[str] = field(default_factory=list)
    obs: list[str] = field(default_factory=list)
    bruto: dict = field(default_factory=dict)


def plataforma_da_url(url: str) -> str:
    d = dominio(url)
    if "shopee." in d:
        return "Shopee"
    if "mercadolivre." in d or "mercadolibre." in d:
        return "Mercado Livre"
    if "netshoes." in d:
        return "Netshoes"
    return "Site proprio"


def url_canonica(url: str) -> str:
    """Forma usada para achar anúncios repetidos na base."""
    u = url.strip()
    p = urlparse(u)
    d = dominio(u)
    if "shopee." in d:
        m = re.search(r"i\.(\d+)\.(\d+)", u) or re.search(r"product/(\d+)/(\d+)", u)
        if m:
            return f"shopee:{m.group(1)}:{m.group(2)}"
    if "mercadoli" in d:
        m = re.search(r"item_id%3A(MLB\d+)", u) or re.search(r"(MLB-?\d{6,})", u)
        if m:
            return "ml:" + m.group(1).replace("-", "")
    if "netshoes." in d:
        m = re.search(r"([A-Z0-9]{3}-[A-Z0-9]{4}-\d{3})", u)
        if m:
            return "ns:" + m.group(1)
    return f"{d}{p.path.rstrip('/')}".lower()


# --------------------------------------------------------------------------- JS
JS_ROLAR = r"""async () => {
  const z = (ms) => new Promise(r => setTimeout(r, ms));
  for (let i = 0; i < 8; i++) { window.scrollBy(0, 500); await z(450); }
  await z(1200);
  // Shopee: o bloco da loja (nome, idade, seguidores, selo) só carrega quando fica visível.
  // Leva o bloco para o centro da tela e espera até 15 s pelos dados.
  if (/shopee\./.test(location.hostname)) {
    const achar = () => [...document.querySelectorAll('*')].find(e => e.children.length === 0 && /Ver P[áa]gina Da Loja/i.test(e.textContent));
    let loja = achar();
    for (let t = 0; t < 20 && !loja; t++) { await z(500); loja = achar(); }   // bloco ainda não montado: espera até 10 s
    if (loja) {
      loja.scrollIntoView({ block: 'center' });
      const pronto = () => { const m = document.body.innerText.match(/Seguidores[ \t]*\n[ \t]*([^\n]+)/i); return m && !/^(N\/D|-)$/.test(m[1].trim()); };
      for (let t = 0; t < 30 && !pronto(); t++) await z(500);
      await z(300);
    }
  }
  window.scrollTo(0, 0);
  await z(400); return true; }"""

JS_SHOPEE = r"""() => {
  const t = document.body.innerText;
  const title = ((document.querySelector('h1') || {}).innerText || '').trim();
  if (!title) return { erro: 'sem_titulo', amostra: t.slice(0, 400) };
  const after = t.slice(t.indexOf(title) + title.length);
  const g = (re, s = t) => { const m = s.match(re); return m ? m[1].trim() : null; };
  const ci = t.indexOf('Conversar Agora');
  const di = t.search(/Detalhes Do Produto/i);
  const sb = ci >= 0 ? t.slice(Math.max(0, ci - 200), di > ci ? di : ci + 700) : '';
  const lab = (L) => { const m = sb.match(new RegExp(L + '\\s*\\n\\s*([^\\n]+)', 'i')); return m ? m[1].trim() : null; };
  const sec = (name, stop) => { const m = after.match(new RegExp('\\n' + name + '\\n([\\s\\S]*?)\\n(' + stop + ')', 'i')); return m ? m[1].split('\n').map(s => s.trim()).filter(Boolean) : []; };
  let store = null;
  if (ci >= 0) {
    const pre = t.slice(0, ci).trim().split('\n').map(s => s.trim()).filter(Boolean);
    for (let k = pre.length - 1; k >= Math.max(0, pre.length - 5); k--) {
      if (!/Último Login|Ativo|online|Indicado|Loja Oficial|Mall|^\d/i.test(pre[k])) { store = pre[k]; break; }
    }
  }
  const di2 = t.search(/Descrição do produto/i);
  let desc = di2 >= 0 ? t.slice(di2 + 21) : '';
  const fim = desc.search(/\n(Avaliações do Produto|Da mesma loja|Você também pode gostar)/i);
  desc = (fim > 0 ? desc.slice(0, fim) : desc.slice(0, 5000)).replace(/[ \t]+\n/g, '\n').replace(/\n{3,}/g, '\n\n').trim();
  const det = di >= 0 ? t.slice(di, di + 900) : '';
  const storeEl = [...document.querySelectorAll('*')].find(e => e.children.length === 0 && /Ver Página Da Loja/i.test(e.textContent));
  const sy = storeEl ? storeEl.getBoundingClientRect().top + window.scrollY : 1e9;
  const ids = [];
  for (const e of document.querySelectorAll('img,picture source')) {
    const r = e.getBoundingClientRect(); if (r.top + window.scrollY > sy - 50) continue;
    for (const m of ((e.currentSrc || e.src || '') + ' ' + (e.srcset || '')).matchAll(/(?:sg|br)-\d{8}-[a-z0-9]+-[a-z0-9]+/g))
      if (!/11134216|11134258/.test(m[0]) && !ids.includes(m[0])) ids.push(m[0]);
  }
  // Selo da loja: na Shopee é uma imagem no bloco da loja, sem texto. Loja oficial (Mall):
  // imagem com alt "mall shop badge" dentro de .official-shop-new-badge; Indicado: imagem
  // 26a4aaf2169be509.png. O texto fica como alternativa para layouts antigos.
  let badge = null;
  if (storeEl) {
    let box = storeEl; for (let k = 0; k < 6 && box.parentElement; k++) box = box.parentElement;
    const im = [...box.querySelectorAll('img')];
    if (box.querySelector('.official-shop-new-badge') || im.some(i => /mall|official|oficial/i.test(i.alt || ''))) badge = ['Loja oficial Shopee'];
    else if (im.some(i => /26a4aaf2169be509/.test(i.src || '') || /preferred|indicad/i.test(i.alt || ''))) badge = ['Indicado'];
  }
  if (!badge) { const m = (sb + after.slice(0, 300)).match(/Indicado|Loja Oficial|Shopee Mall/i); if (m) badge = [/oficial|mall/i.test(m[0]) ? 'Loja oficial Shopee' : 'Indicado']; }
  return {
    titulo: title, loja: store,
    pix: g(/R\$\s?([\d.]+,\d{2})\s*\n*\s*no Pix/),
    primeiro_preco: g(/R\$\s?([\d.]+,\d{2})/, after),
    outros_meios: g(/ou R\$\s?([\d.]+,\d{2})[^\n]{0,40}(?:sem cupom|outros)/i, after.slice(0, 800)),
    pix_com_cupom: /no Pix com cupom/i.test(after.slice(0, 600)),
    riscado: g(/R\$\s?([\d.]+,\d{2})\s*\n\s*R\$\s?[\d.]+,\d{2}/, after.slice(0, Math.max(50, after.search(/\n(Frete|Enviado De|Cupons De Loja)/)))),
    vendidos: g(/\n([\d.,]+\s*(?:mil)?)\s*\n?\s*Vendidos/i, after),
    desde: lab('Loja Shopee Desde'), seguidores: lab('Seguidores'),
    avaliacoes: lab('Avalia[cç][oõ]es'), produtos: lab('Produtos'),
    selo: badge ? badge[0] : null,
    tamanhos: sec('Tamanho', 'Quantidade|Tabela De Medidas|Guia de Tamanhos').join(' '),
    cores: sec('Cor', 'Tamanho').join(' | '),
    estoque: g(/(\d+)\s*quantidades? dispon/i, after) || (/Estoque dispon[ií]vel/i.test(after) ? 'não informado (Estoque disponível)' : null),
    estoque_detalhe: g(/Estoque\s*\n\s*([^\n]+)/, det),
    descricao: desc,
    imagens: ids.map(id => 'https://down-br.img.susercontent.com/file/' + id),
  };
}"""

JS_MERCADO_LIVRE = r"""() => {
  const t = document.body.innerText;
  const q = (s) => document.querySelector(s);
  const g = (re, s = t) => { const m = s.match(re); return m ? m[1].trim() : null; };
  const title = ((q('h1.ui-pdp-title') || q('h1') || {}).innerText || '').trim();
  if (!title) return { erro: 'sem_titulo', amostra: t.slice(0, 400) };
  const meta = q('meta[itemprop="price"]');
  let preco = meta ? meta.getAttribute('content') : null;
  if (!preco) {
    const f = q('.ui-pdp-price__second-line .andes-money-amount__fraction');
    const c = q('.ui-pdp-price__second-line .andes-money-amount__cents');
    if (f) preco = f.innerText.replace(/\./g, '') + (c ? '.' + c.innerText : '');
  }
  const deF = q('.ui-pdp-price__original-value .andes-money-amount__fraction');
  const desc = ((q('.ui-pdp-description__content') || {}).innerText || '').trim();
  const carac = [...document.querySelectorAll('.andes-table__row, .ui-vpp-striped-specs__row, tr')]
      .map(r => r.innerText.replace(/\s*\n\s*/g, ': ').trim()).filter(s => s && s.length < 120);
  const header = t.slice(0, t.indexOf(title));
  const vendedor = g(/Vendido por\s*\n?\s*([^\n]+)/) || ((q('.ui-pdp-seller__link-trigger-button span:last-child, .ui-seller-data-header__title') || {}).innerText || null);
  const pickers = [...document.querySelectorAll('.ui-pdp-variations__picker, [class*="variations__picker"]')];
  const pick = (re) => {
    const p = pickers.find(x => re.test(x.innerText.split('\n')[0] || ''));
    if (!p) return [];
    const it = [...p.querySelectorAll('a,button,[role="option"]')].map(b => (b.getAttribute('aria-label') || b.innerText || (b.querySelector('img') || {}).alt || '').trim()).filter(Boolean);
    return [...new Set(it)];
  };
  let tam = pick(/Tamanho/i).map(s => (s.match(/\b(3[3-9]|4[0-6])\b/) || [])[1]).filter(Boolean);
  if (!tam.length) { const m = t.match(/Tamanho[^\n]*\n([\s\S]{0,300})/); if (m) tam = [...new Set((m[1].match(/\b(3[3-9]|4[0-6])\b/g) || []))]; }
  const limpa = (s) => s.split(',').map(x => x.trim()).filter(x => x && !/^Bot[oó]n|^Botão|^Selecionad|^Dispon[ií]vel|^Cor:?$/i.test(x)).join(', ');
  const brutoCores = pick(/^Cor/i);
  let cores = [...new Set(brutoCores.map(s => limpa(s.replace(/^Cor:?\s*/i, ''))).filter(Boolean))];
  const sel = brutoCores.find(s => /Selecionad/i.test(s));
  const vi = t.indexOf('Vendido por');
  const vf = t.indexOf('Meios de pagamento', vi);
  const vb = vi >= 0 ? t.slice(vi, vf > vi ? vf : vi + 900) : '';
  // Selo de loja oficial: no layout antigo aparece no bloco "Vendido por"; no novo,
  // como "Loja oficial <nome do vendedor>" ao lado do botão de compra.
  const escRe = (x) => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const lojaOficial = /Loja oficial/i.test(vb.split('Ver mais produtos')[0])
    || (!!vendedor && new RegExp('Loja oficial\\s*\\n?\\s*' + escRe(vendedor.trim()), 'i').test(t));
  const vistos = new Set();
  const imgs = [...document.querySelectorAll('.ui-pdp-gallery img, figure img')]
      .map(i => i.getAttribute('data-zoom') || i.getAttribute('src') || '')
      .filter(u => /mlstatic\.com\/D_/.test(u))
      .filter(u => { const k = (u.match(/(\d{5,}-ML[A-Z]\d+)/) || [u])[0]; if (vistos.has(k)) return false; vistos.add(k); return true; });
  return {
    titulo: title, preco: preco, preco_de: deF ? deF.innerText : null,
    pix: g(/R\$\s?([\d.]+(?:,\d{2})?)\s*no Pix/i, t.slice(t.indexOf(title), t.indexOf(title) + 800)),
    vendedor: vendedor, loja_oficial: lojaOficial,
    mercadolider: g(/(MercadoL[ií]der(?: Gold| Platinum)?)/),
    vendas_vendedor: g(/\+?([\d.]+\s*(?:mil)?)\s*vendas/i, vb),
    produtos_vendedor: g(/\+?([\d.]+)\s*Produtos/, vb),
    atendimento: g(/(Atendimento [^\n]+)/, vb),
    vendidos: g(/\+?([\d.]+\s*(?:mil)?)\s*vendidos/i, header + t.slice(t.indexOf(title), t.indexOf(title) + 300)),
    estoque: g(/\(\+?(\d+)\s*dispon[ií]veis\)/i) || g(/(\+?\d+)\s*dispon[ií]veis/i),
    cor_atual: sel ? limpa(sel) : null,
    tamanhos: tam.join(' '), cores: cores.join(' | '),
    descricao: desc, caracteristicas: carac.slice(0, 30),
    catalogo: /\/p\/MLB/.test(location.pathname),
    imagens: imgs,
  };
}"""

JS_NETSHOES = r"""() => {
  const t = document.body.innerText;
  const g = (re, s = t) => { const m = s.match(re); return m ? m[1].trim() : null; };
  const title = ((document.querySelector('h1') || {}).innerText || '').trim();
  if (!title) return { erro: 'sem_titulo', amostra: t.slice(0, 400) };
  const code = (location.pathname.match(/([A-Z0-9]{3}-[A-Z0-9]{4}-\d{3})/) || [])[1] || '';
  const di = t.indexOf('Descrição do produto\n'), df = t.indexOf('Avaliação do produto');
  const vendedor = g(/Vendido e enviado por\s*\n\s*([^\n]+)/) || g(/Vendido por\s+([^\n]+)/);
  const sizesEls = [...document.querySelectorAll('[class*="size"] button, [class*="size"] a, [class*="Size"] button, [class*="Size"] a')];
  const indisp = (b) => b.disabled || /disabled|unavailable|indispon/i.test(b.className + ' ' + (b.parentElement ? b.parentElement.className : '') + ' ' + (b.getAttribute('aria-disabled') || ''));
  let sizes = [...new Set(sizesEls.filter(b => /^\s*\d{2}\s*$/.test(b.innerText) && !indisp(b)).map(b => b.innerText.trim()))];
  const bloco = t.slice(Math.max(0, t.indexOf(title)), di > 0 ? di : t.length);
  if (!sizes.length) { const m = t.match(/Tamanho:\n([\s\S]*?)\n\n/); if (m) sizes = m[1].split('\n').map(s => s.trim()).filter(s => /^\d{2}$/.test(s)); }
  const imgs = [...new Set([...document.querySelectorAll('img')].map(e => (e.currentSrc || e.src || '').split('?')[0])
      .filter(u => /static\.netshoes\.com\.br\/produtos/.test(u) && (!code || u.includes('/' + code + '/'))))];
  return {
    titulo: title, codigo: code,
    pix: g(/R\$\s?([\d.]+,\d{2}) no Pix/, bloco),
    cartao: g(/ou R\$\s?([\d.]+,\d{2}) em até/, bloco),
    a_partir: g(/A partir de\s*\n+\s*R\$\s?([\d.]+,\d{2})/, bloco),
    principal: g(/\n\s*R\$\s?([\d.]+,\d{2})\s*\n/, bloco.slice(bloco.indexOf('Tamanho'))),
    preco_de: g(/R\$\s?([\d.]+,\d{2})\s*\n?\s*\d+% OFF/, bloco),
    desconto: g(/-?(\d+)% OFF/, bloco),
    vendedor: vendedor, enviado_por: g(/Enviado por\s*\n?\s*([^\n]+)/, bloco),
    avaliacoes_vendedor: g(/\n([^\n]*\d[^\n]*avaliações)\n\n(?:Regular|Ótimo|Bom|Ruim)/, bloco),
    avaliacoes_produto: g(/\(([\d.]+) avaliações\)/), nota: g(/Ref\.:[^\n]+\n\n([\d.]+)\n/),
    cor: g(/Cor: ([^\n]+)/), tamanhos: sizes.join(' '),
    descricao: (di >= 0 ? t.slice(di + 21, df > di ? df : di + 5000) : '').trim(),
    imagens: imgs,
  };
}"""

JS_GENERICO = r"""() => {
  const t = document.body.innerText;
  const g = (re, s = t) => { const m = s.match(re); return m ? m[1].trim() : null; };
  const metaC = (n) => { const e = document.querySelector('meta[property="' + n + '"], meta[name="' + n + '"]'); return e ? e.getAttribute('content') : null; };
  // Lojas como a Nuvemshop colocam na página dados (JSON-LD) de vários produtos,
  // inclusive de produtos relacionados. Usa o produto cujo nome mais se parece
  // com o título da página; se nenhum se parecer, ignora o JSON-LD.
  const h1 = ((document.querySelector('h1') || {}).innerText || '').trim();
  const palavras = (x) => new Set(String(x || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')
    .split(/[^a-z0-9]+/).filter(w => w.length >= 3));
  const parecido = (a, b) => { const A = palavras(a), B = palavras(b); if (!A.size || !B.size) return 0;
    let n = 0; for (const w of A) if (B.has(w)) n++; return n / Math.min(A.size, B.size); };
  const produtos = [];
  for (const s of document.querySelectorAll('script[type="application/ld+json"]')) {
    try {
      let j = JSON.parse(s.textContent);
      const lista = Array.isArray(j) ? j : (j['@graph'] || [j]);
      for (const x of lista) { const tp = [].concat(x['@type'] || []); if (tp.includes('Product')) produtos.push(x); }
    } catch (e) {}
  }
  const ref = h1 || metaC('og:title') || document.title;
  let prod = null, melhor = 0;
  for (const x of produtos) { const p = parecido(x.name, ref); if (p > melhor) { melhor = p; prod = x; } }
  if (melhor < 0.6) prod = null;
  let title = h1 || (prod && prod.name) || metaC('og:title') || document.title;
  if (!h1) title = title.replace(/\s+[-|–]\s+[^-|–]{2,40}$/, '').trim();
  let oferta = prod && prod.offers ? [].concat(prod.offers)[0] : null;
  if (oferta && oferta.offers) oferta = [].concat(oferta.offers)[0];
  const ldPreco = oferta ? (oferta.price || oferta.lowPrice) : null;
  const ti = t.toLowerCase().indexOf(title.toLowerCase().slice(0, 25));
  if (!h1 && ti >= 0) title = t.slice(ti, t.indexOf('\n', ti) > 0 ? t.indexOf('\n', ti) : ti + 120).trim();
  let depois = ti >= 0 ? t.slice(ti, ti + 2500) : t.slice(0, 4000);
  const fimBloco = depois.slice(30).search(/\n\s*(DESCRIÇÃO|Descrição|PRODUTOS RELACIONADOS|Produtos relacionados|COMPRAR|Comprar|Adicionar ao carrinho|ADICIONAR AO CARRINHO)/);
  if (fimBloco > 0) depois = depois.slice(0, fimBloco + 30);
  const pix = g(/R\$[ \t]?([\d.]+,\d{2})[ \t]*(?:à vista)?[^\n]{0,40}Pix/i, depois) || g(/Pix[^\n]{0,30}R\$[ \t]?([\d.]+,\d{2})/i, depois);
  const por = g(/Por:?\s*\n?\s*R\$\s?([\d.]+,\d{2})/i, depois);
  const de = g(/(?:^|\n)\s*De:?\s*R\$\s?([\d.]+,\d{2})/i, depois);
  const primeiro = g(/R\$\s?([\d.]+,\d{2})/, depois);
  const pixPct = g(/(\d{1,2})\s?%\s*(?:de desconto|off)[^\n]{0,30}pix/i, depois) || g(/pix[^\n]{0,30}?(\d{1,2})\s?%\s*(?:de desconto|off)/i, depois);
  let desc = prod && prod.description ? String(prod.description) : '';
  if (desc.length < 80) {
    const m = t.search(/\n\s*(DESCRIÇÃO( GERAL| DO PRODUTO)?|Descrição( do produto)?)\s*\n/);
    if (m >= 0) desc = t.slice(m).replace(/^\s*\S+[^\n]*\n/, '').slice(0, 3000);
    desc = desc.replace(/^(\s*(FORMAS DE PAGAMENTO|COMENTÁRIOS|AVALIAÇÕES|ESPECIFICAÇÕES|Formas de pagamento|Comentários|Avaliações)\s*\n)+/, '');
    const corte = desc.search(/\n(PRODUTOS RELACIONADOS|COMPRE JUNTO|Produtos relacionados|Quem viu|Você também)/);
    if (corte > 0) desc = desc.slice(0, corte);
  }
  if (!desc) desc = metaC('description') || metaC('og:description') || '';
  let tam = [];
  const mt = t.match(/(Escolha (o )?Tamanho|Tamanho:?|Numeração:?)\s*\n([\s\S]{0,250})/i);
  if (mt) tam = [...new Set((mt[3].match(/\b(3[3-9]|4[0-6])\b/g) || []))];
  let imgs = [];
  if (prod && prod.image) imgs = [].concat(prod.image).map(i => typeof i === 'string' ? i : (i.url || i.contentUrl)).filter(Boolean);
  const og = metaC('og:image'); if (og) imgs.push(og);
  for (const e of document.querySelectorAll('img, a[data-zoom-image], [data-zoom-image]')) {
    const u = e.getAttribute('data-zoom-image') || e.getAttribute('data-zoom') || e.getAttribute('data-large') || e.currentSrc || e.src || '';
    if (!/\.(jpe?g|png|webp)/i.test(u) || /logo|icon|sprite|banner|selo|bandeira|pagamento/i.test(u)) continue;
    const w = e.naturalWidth || 0;
    if (e.tagName === 'IMG' && w && w < 300) continue;
    imgs.push(u);
  }
  imgs = [...new Set(imgs.map(u => new URL(u, location.href).href))];
  const nome = (u) => u.split('?')[0].split('/').pop();
  imgs = imgs.filter(u => !(/^\d{2,4}_/.test(nome(u)) && imgs.some(v => nome(v) === nome(u).replace(/^\d{2,4}_/, ''))));
  if (imgs.length) {
    const n0 = nome(imgs[0]).replace(/^\d{2,4}_/, '');
    const corte = n0.search(/[_-]1[_-]/);
    const pre = corte > 8 ? n0.slice(0, corte) : '';
    if (pre) { const f = imgs.filter(u => nome(u).replace(/^\d{2,4}_/, '').startsWith(pre)); if (f.length) imgs = f; }
  }
  imgs = imgs.slice(0, 12);
  return {
    titulo: title, preco_ld: ldPreco ? String(ldPreco) : null,
    pix: pix, pix_pct: pixPct, por: por, preco_de: de, primeiro: primeiro, json_ld: prod ? 'sim' : (produtos.length ? 'ignorado' : 'não'),
    vendedor_ld: oferta && oferta.seller ? (oferta.seller.name || null) : null,
    tamanhos: tam.join(' '), descricao: desc.replace(/\n{3,}/g, '\n\n').trim(),
    cor: g(/\nCor:\s*([^\n]+)/), avaliacoes: g(/Avaliações\s*\((\d+)\)/i),
    imagens: imgs,
  };
}"""

JS_POR_PLATAFORMA = {
    "Shopee": JS_SHOPEE,
    "Mercado Livre": JS_MERCADO_LIVRE,
    "Netshoes": JS_NETSHOES,
    "Site proprio": JS_GENERICO,
}


# --------------------------------------------------------------------------- Python
def montar(url: str, plataforma: str, d: dict) -> Coleta:
    """Converte o dicionário devolvido pelo JavaScript em uma Coleta padronizada."""
    c = Coleta(url=url, plataforma=plataforma, bruto=d)
    c.titulo = (d.get("titulo") or "").strip()
    c.descricao = (d.get("descricao") or "").strip()
    c.imagens = list(d.get("imagens") or [])

    if plataforma == "Shopee":
        c.vendedor = d.get("loja") or ""
        pix, primeiro = preco_br(d.get("pix")), preco_br(d.get("primeiro_preco"))
        c.preco = pix or primeiro
        c.preco_outros = preco_br(d.get("outros_meios"))
        if not c.preco_outros and pix and primeiro and abs(pix - primeiro) > 0.01:
            c.preco_outros = primeiro
        if pix:
            txt = f"Pix {'com cupom ' if d.get('pix_com_cupom') else ''}R$ {d['pix']}"
            if c.preco_outros:
                txt += f"; {'sem cupom' if d.get('pix_com_cupom') else 'outros meios'} R$ {d.get('outros_meios') or d.get('primeiro_preco')}"
            c.obs.append(txt)
        c.preco_de = preco_br(d.get("riscado"))
        c.idade_meses = meses_desde(d.get("desde"))
        c.fonte_idade = f"Shopee - Loja Shopee desde: {d.get('desde')}" if d.get("desde") else "Shopee - idade da loja não exibida"
        c.seguidores = quantidade_br(d.get("seguidores"))
        c.avaliacoes_loja = quantidade_br(d.get("avaliacoes"))
        c.produtos_loja = quantidade_br(d.get("produtos"))
        c.vendidos = quantidade_br(d.get("vendidos"))
        c.selo = f"Sim ({d['selo']})" if d.get("selo") else "Não"
        c.tamanhos = d.get("tamanhos") or ""
        c.cores = d.get("cores") or ""
        c.estoque = d.get("estoque") or (d.get("estoque_detalhe") or "")

    elif plataforma == "Mercado Livre":
        c.vendedor = (d.get("vendedor") or "").strip()
        c.preco = preco_br(d.get("pix")) or preco_br(d.get("preco"))
        if d.get("pix") and preco_br(d.get("preco")) and preco_br(d.get("pix")) != preco_br(d.get("preco")):
            c.preco_outros = preco_br(d.get("preco"))
        c.preco_de = preco_br(d.get("preco_de"))
        c.fonte_idade = "Mercado Livre - idade da conta não exibida"
        c.produtos_loja = quantidade_br(d.get("produtos_vendedor"))
        c.vendidos = quantidade_br(d.get("vendidos"))
        c.selo = ("Sim (Loja oficial ML)" if d.get("loja_oficial")
                  else f"Não ({d['mercadolider']})" if d.get("mercadolider") else "Não")
        c.imagens = [re.sub(r"-[A-Z]\.(webp|jpg|jpeg|png)$", r"-O.\1", re.sub(r"D_Q_NP_(2X_)?", "D_NQ_NP_", u)) for u in c.imagens]
        c.tamanhos = d.get("tamanhos") or ""
        c.cores = d.get("cores") or (d.get("cor_atual") or "")
        c.estoque = (d.get("estoque") or "").replace("+", "") or "não informado"
        if d.get("caracteristicas") and len(c.descricao) < 200:
            c.descricao = (c.descricao + "\n\nCaracterísticas do produto:\n" + "\n".join(d["caracteristicas"])).strip()
        if d.get("vendas_vendedor"):
            c.obs.append(f"Vendedor com +{d['vendas_vendedor']} vendas"
                         + (f" e +{d['produtos_vendedor']} produtos" if d.get("produtos_vendedor") else ""))
        if d.get("atendimento"):
            c.obs.append(d["atendimento"])
        if d.get("cor_atual"):
            c.obs.append(f"Cor anunciada: {d['cor_atual']}")
        if d.get("catalogo"):
            c.obs.append("Página de catálogo do Mercado Livre (foto padrão do catálogo)")

    elif plataforma == "Netshoes":
        c.vendedor = (d.get("vendedor") or "").strip()
        pix = preco_br(d.get("pix"))
        cart = preco_br(d.get("cartao"))
        base = preco_br(d.get("a_partir")) or preco_br(d.get("principal"))
        c.preco = pix or base or cart
        c.preco_outros = cart if cart and cart != c.preco else None
        c.preco_de = preco_br(d.get("preco_de"))
        c.fonte_idade = "Netshoes - idade do vendedor não exibida"
        c.avaliacoes_loja = quantidade_br(d.get("avaliacoes_vendedor"))
        c.tamanhos = d.get("tamanhos") or ""
        c.cores = d.get("cor") or ""
        c.estoque = "não informado"
        if d.get("codigo"):
            c.obs.append(f"Ref. {d['codigo']}")
        if d.get("enviado_por"):
            c.obs.append(f"Enviado por {d['enviado_por'].strip()}")
        if d.get("avaliacoes_produto"):
            c.obs.append(f"Nota {d.get('nota') or '-'} ({d['avaliacoes_produto']} avaliações do produto)")

    else:  # site próprio
        c.vendedor = dominio(url)
        pix = preco_br(d.get("pix"))
        cheio = preco_br(d.get("por")) or preco_br(d.get("preco_ld")) or preco_br(d.get("primeiro"))
        if not pix and cheio and d.get("pix_pct"):     # "10% de desconto pagando com Pix"
            pix = round(cheio * (1 - int(d["pix_pct"]) / 100), 2)
            c.obs.append(f"Pix com {d['pix_pct']}% de desconto sobre R$ {cheio:.2f}".replace(".", ","))
        c.preco = pix or cheio
        c.preco_outros = cheio if cheio and cheio != c.preco else None
        c.preco_de = preco_br(d.get("preco_de"))
        c.tamanhos = d.get("tamanhos") or ""
        c.cores = d.get("cor") or ""
        c.estoque = "não informado"

    if c.estoque and c.estoque.isdigit():
        pass
    elif not c.estoque:
        c.estoque = "não informado"
    return c
