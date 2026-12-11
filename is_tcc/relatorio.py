"""Saídas da ferramenta: planilha de resultados (.xlsx) e relatório (.html)."""
from __future__ import annotations

import html
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .config import Config
from .indice import Resultado
from .metricas import calcular, rotulo


def _pct(v):
    return "-" if v is None else f"{v:.1%}".replace(".", ",")


def _f1(v):
    return "-" if v is None else f"{v:.3f}".replace(".", ",")


def justificativa(sinais) -> str:
    return "\n".join(s.linha() for s in sinais)


# --------------------------------------------------------------------------- xlsx
def salvar_xlsx(resultados: list[Resultado], cfg: Config, caminho: str) -> str:
    """Salva a planilha de resultados e devolve o caminho."""
    wb = Workbook()
    cab_fill = PatternFill("solid", fgColor="404040")
    cab_font = Font(bold=True, color="FFFFFF")

    def cabecalho(ws, nomes, larguras):
        ws.append(nomes)
        for i, w in enumerate(larguras, start=1):
            c = ws.cell(1, i)
            c.fill, c.font = cab_fill, cab_font
            c.alignment = Alignment(wrap_text=True, vertical="center")
            ws.column_dimensions[get_column_letter(i)].width = w
        ws.freeze_panes = "B2"

    ws = wb.active
    ws.title = "Anúncios"
    cabecalho(ws, ["ID", "Conjunto", "Rótulo de referência", "Plataforma", "Vendedor",
                   "Preço / referência", "IS v1", "Risco v1", "IS v2", "Risco v2",
                   "Suspeito só pelo preço", "Termos fortes", "Termos técnicos",
                   "Justificativa IS v1", "Justificativa IS v2", "Loja legítima reconhecida"],
              [9, 12, 22, 13, 20, 11, 7, 10, 7, 10, 11, 20, 24, 60, 70, 45])
    for r in resultados:
        a = r.anuncio
        ws.append([a.id, a.conjunto, rotulo(r), a.plataforma, a.vendedor,
                   r.razao_preco, r.is_v1, r.classe_v1, r.is_v2, r.classe_v2,
                   "" if r.suspeito_so_preco is None else ("Sim" if r.suspeito_so_preco else "Não"),
                   ", ".join(r.termos_fortes), ", ".join(r.termos_tecnicos),
                   justificativa(r.sinais_v1), justificativa(r.sinais_v2),
                   r.loja.linha() if r.loja else ""])
        ws.cell(ws.max_row, 6).number_format = "0.0%"
        for col in (14, 15):
            ws.cell(ws.max_row, col).alignment = Alignment(wrap_text=True, vertical="top")

    wm = wb.create_sheet("Métricas")
    cabecalho(wm, ["Conjunto", "Escopo", "Método", "VP", "FP", "FN", "VN",
                   "Precisão", "Revocação", "Especificidade", "F1", "Acurácia"],
              [13, 26, 10, 6, 6, 6, 6, 11, 11, 14, 8, 10])
    for l in calcular(resultados):
        m = l["m"]
        wm.append([l["conjunto"], l["escopo"], l["metodo"], m.vp, m.fp, m.fn, m.vn,
                   m.precisao, m.revocacao, m.especificidade, m.f1, m.acuracia])
        for col in (8, 9, 10, 12):
            wm.cell(wm.max_row, col).number_format = "0.0%"
        wm.cell(wm.max_row, 11).number_format = "0.000"

    wp = wb.create_sheet("Parâmetros")
    cabecalho(wp, ["Parâmetro", "Valor"], [45, 12])
    for nome, valor in list(vars(cfg.v1).items()):
        wp.append([f"IS v1 - {nome}", valor])
    for nome, valor in list(vars(cfg.v2).items()):
        wp.append([f"IS v2 - {nome}", valor])
    wp.append([])
    wp.append(["Origem dos critérios", cfg.origem])
    wp.append(["Termos fortes", ", ".join(t.termo for t in cfg.termos_fortes)])
    wp.append(["Termos técnicos (indicam legítimo)", ", ".join(t.termo for t in cfg.termos_tecnicos)])
    wp.append(["Trechos no nome da loja", ", ".join(cfg.trechos_nome_loja)])
    wb.save(caminho)
    return caminho


# --------------------------------------------------------------------------- html
CSS = """
:root{--fg:#1f2328;--muted:#59636e;--line:#d1d9e0;--bg:#fff;--alta:#b42318;--mod:#b54708;--baixa:#027a48}
body{font-family:system-ui,Segoe UI,Roboto,Arial,sans-serif;color:var(--fg);background:var(--bg);max-width:1100px;margin:24px auto;padding:0 16px;line-height:1.45}
h1{font-size:1.5rem;margin-bottom:4px}h2{font-size:1.15rem;margin-top:32px;border-bottom:1px solid var(--line);padding-bottom:4px}
.muted{color:var(--muted);font-size:.9rem}
table{border-collapse:collapse;width:100%;font-size:.88rem;margin:8px 0}
th,td{border:1px solid var(--line);padding:5px 7px;text-align:left;vertical-align:top}
th{background:#f6f8fa}td.n{text-align:right;font-variant-numeric:tabular-nums}
.Alta{color:var(--alta);font-weight:600}.Moderada{color:var(--mod);font-weight:600}.Baixa{color:var(--baixa);font-weight:600}
details{border:1px solid var(--line);border-radius:6px;padding:6px 10px;margin:6px 0}
summary{cursor:pointer}pre{white-space:pre-wrap;margin:4px 0;font-size:.85rem}
.aviso{background:#fff8e6;border:1px solid #f1d38a;border-radius:6px;padding:8px 12px;font-size:.9rem}
"""


def salvar_html(resultados: list[Resultado], cfg: Config, caminho: str, titulo="Avaliação do Índice de Suspeição") -> None:
    e = html.escape
    agora = datetime.now().strftime("%d/%m/%Y %H:%M")
    p = []
    p.append(f"<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'><title>{e(titulo)}</title>"
             f"<meta name='viewport' content='width=device-width,initial-scale=1'><style>{CSS}</style></head><body>")
    p.append(f"<h1>{e(titulo)}</h1><div class='muted'>Gerado em {agora} · {len(resultados)} anúncios</div>")
    p.append("<p class='aviso'>Os resultados do conjunto de calibração usam os mesmos anúncios que definiram os pesos do IS v2 "
             "e não comprovam eficácia. O desempenho do índice deve ser lido no conjunto de validação. "
             "\"Suspeito (por indícios)\" indica rótulo sem confirmação direta da falsificação.</p>")

    # métricas
    p.append("<h2>Desempenho (suspeito = risco Alto ou Moderado)</h2>")
    p.append("<table><tr><th>Conjunto</th><th>Escopo</th><th>Método</th><th>VP</th><th>FP</th><th>FN</th><th>VN</th>"
             "<th>Precisão</th><th>Revocação</th><th>Especificidade</th><th>F1</th></tr>")
    for l in calcular(resultados):
        m = l["m"]
        p.append(f"<tr><td>{e(l['conjunto'])}</td><td>{e(l['escopo'])}</td><td>{e(l['metodo'])}</td>"
                 f"<td class='n'>{m.vp}</td><td class='n'>{m.fp}</td><td class='n'>{m.fn}</td><td class='n'>{m.vn}</td>"
                 f"<td class='n'>{_pct(m.precisao)}</td><td class='n'>{_pct(m.revocacao)}</td>"
                 f"<td class='n'>{_pct(m.especificidade)}</td><td class='n'>{_f1(m.f1)}</td></tr>")
    p.append("</table>")

    # tabela resumida
    p.append("<h2>Anúncios</h2><table><tr><th>ID</th><th>Conjunto</th><th>Rótulo</th><th>Vendedor</th>"
             "<th>Preço/ref.</th><th>IS v1</th><th>IS v2</th><th>Só preço</th></tr>")
    for r in resultados:
        a = r.anuncio
        p.append(f"<tr><td>{e(a.id)}</td><td>{e(a.conjunto)}</td><td>{e(rotulo(r))}</td><td>{e(a.vendedor)}</td>"
                 f"<td class='n'>{_pct(r.razao_preco)}</td>"
                 f"<td><span class='{r.classe_v1}'>{e(r.classe_v1)}</span> ({'' if r.is_v1 is None else f'{r.is_v1:g}'})</td>"
                 f"<td><span class='{r.classe_v2}'>{e(r.classe_v2)}</span> ({'' if r.is_v2 is None else f'{r.is_v2:g}'})</td>"
                 f"<td>{'' if r.suspeito_so_preco is None else ('Suspeito' if r.suspeito_so_preco else 'Não')}</td></tr>")
    p.append("</table>")

    # justificativas
    p.append("<h2>Justificativas por anúncio</h2>")
    for r in resultados:
        a = r.anuncio
        p.append(f"<details><summary><b>{e(a.id)}</b> · {e(a.titulo[:90])} · "
                 f"v2: <span class='{r.classe_v2}'>{e(r.classe_v2)}</span></summary>"
                 f"<div class='muted'>{e(a.plataforma)} · {e(a.vendedor)} · {e(rotulo(r))}</div>"
                 f"<b>IS v1 = {'' if r.is_v1 is None else f'{r.is_v1:g}'} ({e(r.classe_v1)})</b><pre>{e(justificativa(r.sinais_v1))}</pre>"
                 f"<b>IS v2 = {'' if r.is_v2 is None else f'{r.is_v2:g}'} ({e(r.classe_v2)})</b><pre>{e(justificativa(r.sinais_v2))}</pre>"
                 "</details>")
    p.append("</body></html>")
    with open(caminho, "w", encoding="utf-8") as f:
        f.write("".join(p))


def texto_resultado(r: Resultado) -> str:
    """Resumo em texto de um anúncio, para o terminal."""
    a = r.anuncio
    linhas = [f"Anúncio: {a.id or '(novo)'}  {a.titulo[:80]}",
              f"Vendedor: {a.vendedor or '-'}   Plataforma: {a.plataforma or '-'}"]
    if r.loja:
        linhas += [r.loja.linha() + (" Considerada no IS v2." if r.loja_legitima else " Não considerada no IS v2 (precisa de conferência).")]
    linhas += ["",
              f"IS v1 = {'' if r.is_v1 is None else f'{r.is_v1:g}'}  ->  risco {r.classe_v1 or '-'}"]
    linhas += ["  " + s.linha() for s in r.sinais_v1]
    linhas += ["", f"IS v2 = {'' if r.is_v2 is None else f'{r.is_v2:g}'}  ->  risco {r.classe_v2 or '-'}"]
    linhas += ["  " + s.linha() for s in r.sinais_v2]
    if r.suspeito_so_preco is not None:
        linhas += ["", f"Critério só de preço: {'suspeito' if r.suspeito_so_preco else 'não suspeito'}"]
    if r.termos_encontrados:
        linhas += [f"Termos encontrados na aba Termos (nem todos pontuam): {', '.join(r.termos_encontrados)}"]
    return "\n".join(linhas)
