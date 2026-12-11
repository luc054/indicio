"""Ferramenta de avaliação do Índice de Suspeição (IS) - TCC Lucas Carneiro (UFPR).

Uso:
  Avaliar toda a base da planilha e gerar relatório:
      python avaliar.py Base_Dados_Anuncios_TCC.xlsx

  Avaliar um anúncio novo (arquivo JSON) comparando com a base:
      python avaliar.py Base_Dados_Anuncios_TCC.xlsx --anuncio exemplo_anuncio.json

  Avaliar um anúncio novo digitando os dados:
      python avaliar.py Base_Dados_Anuncios_TCC.xlsx --interativo
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import webbrowser
from datetime import datetime
from pathlib import Path

from is_tcc.base import ler_anuncios
from is_tcc.config import comparar, config_padrao, ler_config_planilha
from is_tcc.indice import Anuncio, Avaliador
from is_tcc.metricas import calcular
from is_tcc.painel import salvar_painel
from is_tcc.relatorio import salvar_xlsx, texto_resultado
from is_tcc.xlsx import achar_planilha

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def conferir(resultados, planilha) -> tuple[int, int]:
    """Compara o cálculo da ferramenta com os valores da planilha.
    Devolve (divergências, linhas conferidas)."""
    diverg = conferidas = 0
    for r, p in zip(resultados, planilha):
        if not p or all(v in (None, "") for v in p.values()):
            continue   # linha sem valores calculados (planilha salva pelo Python e ainda não aberta no Excel)
        conferidas += 1
        esperado = (p.get("is_v1"), p.get("classe_v1"), p.get("is_v2"), p.get("classe_v2"))
        obtido = (r.is_v1, r.classe_v1, r.is_v2, r.classe_v2)
        norm = lambda t: tuple(None if x in ("", None) else (float(x) if isinstance(x, (int, float)) else x) for x in t)
        if norm(esperado) != norm(obtido):
            diverg += 1
            print(f"  ! {r.anuncio.id}: ferramenta {obtido} x planilha {esperado}")
    return diverg, conferidas


def modo_base(args, cfg, anuncios, planilha):
    av = Avaliador(cfg, anuncios)
    resultados = av.avaliar_base()
    os.makedirs(args.saida, exist_ok=True)
    carimbo = datetime.now().strftime("%Y%m%d_%H%M")
    xlsx = os.path.join(args.saida, f"resultado_IS_{carimbo}.xlsx")
    htm = os.path.join(args.saida, f"painel_IS_{carimbo}.html")
    xlsx = salvar_xlsx(resultados, cfg, xlsx)
    salvar_painel(resultados, cfg, htm, args.planilha)

    print(f"{len(resultados)} anúncios avaliados.")
    print("Conferência com as colunas calculadas da planilha:")
    d, n = conferir(resultados, planilha)
    if n == 0:
        print("  nenhuma linha conferida: a planilha não tem os valores calculados salvos.\n"
              "  Abra a planilha no Excel (ou no Excel Online), espere recalcular, salve e rode de novo.")
    elif d == 0:
        print(f"  todos os valores conferem ({n} de {len(resultados)} linhas conferidas).")
    else:
        print(f"  {d} divergência(s) em {n} linhas conferidas (a planilha pode estar desatualizada).")
    if 0 < n < len(resultados):
        print(f"  {len(resultados) - n} linha(s) sem valores calculados não foram conferidas.")
    print("\nDesempenho (escopo: todos os rótulos):")
    print(f"  {'Conjunto':<12} {'Método':<9} {'VP':>3} {'FP':>3} {'FN':>3} {'VN':>3}  {'Prec.':>6} {'Revoc.':>6} {'Espec.':>6} {'F1':>5}")
    for l in calcular(resultados):
        if l["escopo"] != "Todos os rótulos":
            continue
        m = l["m"]
        f = lambda v: "  -   " if v is None else f"{v:6.1%}"
        f1 = "  -  " if m.f1 is None else f"{m.f1:5.3f}"
        print(f"  {l['conjunto']:<12} {l['metodo']:<9} {m.vp:>3} {m.fp:>3} {m.fn:>3} {m.vn:>3}  "
              f"{f(m.precisao)} {f(m.revocacao)} {f(m.especificidade)} {f1}")
    print(f"\nArquivos gerados:\n  {xlsx}\n  {htm}")
    if not args.nao_abrir:
        webbrowser.open(Path(htm).resolve().as_uri())
        print("\nPainel aberto no navegador.")


def perguntar(rotulo, obrigatorio=False):
    while True:
        v = input(f"{rotulo}: ").strip()
        if v or not obrigatorio:
            return v
        print("  (campo obrigatório)")


def modo_interativo() -> Anuncio:
    print("Preencha os dados do anúncio (Enter deixa em branco).")
    d = {
        "id": perguntar("ID (opcional)"),
        "plataforma": perguntar("Plataforma"),
        "titulo": perguntar("Título", True),
        "descricao": perguntar("Descrição (uma linha)"),
        "preco": perguntar("Preço anunciado (ex.: 98,73)", True),
        "preco_ref": perguntar("Preço de referência do original (ex.: 429,90)", True),
        "vendedor": perguntar("Vendedor / loja / domínio"),
        "idade_loja_meses": perguntar("Idade da loja ou domínio em meses"),
        "variacoes": perguntar("Cores anunciadas, separadas por ' | '"),
    }
    return Anuncio.de_dict(d)


def modo_anuncio(cfg, anuncios, novo: Anuncio):
    av = Avaliador(cfg, anuncios)
    base_sem = [a for a in anuncios if not (novo.id and a.id == novo.id)]
    r = av.avaliar(novo, base_sem + [novo])
    print(texto_resultado(r))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Avaliação do Índice de Suspeição (IS v1, IS v2 e só preço).")
    ap.add_argument("planilha", nargs="?",
                    help="planilha da base; se omitida, usa a Base_Dados_Anuncios_TCC*.xlsx mais recente "
                         "desta pasta ou da pasta acima")
    ap.add_argument("--anuncio", help="arquivo JSON com um anúncio a avaliar")
    ap.add_argument("--interativo", action="store_true", help="digitar os dados de um anúncio")
    ap.add_argument("--saida", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "saida"),
                    help="pasta dos arquivos gerados (padrão: ferramenta_is/saida)")
    ap.add_argument("--nao-abrir", action="store_true", help="não abrir o painel no navegador ao final")
    ap.add_argument("--usar-planilha", action="store_true",
                    help="usar os termos e pesos das abas da planilha em vez de criterios.py")
    args = ap.parse_args(argv)

    if not args.planilha:
        args.planilha = achar_planilha(os.path.dirname(os.path.abspath(__file__)))
        if not args.planilha:
            sys.exit("Nenhuma planilha encontrada. Informe o caminho: python avaliar.py Base_Dados_Anuncios_TCC.xlsx")
    if not os.path.exists(args.planilha):
        sys.exit(f"Planilha não encontrada: {args.planilha}")
    print(f"Planilha: {args.planilha}")

    cfg_codigo = config_padrao()
    cfg_planilha = ler_config_planilha(args.planilha)
    dif = comparar(cfg_codigo, cfg_planilha)
    if dif:
        print("Aviso: os critérios da planilha estão diferentes de criterios.py:")
        for d in dif:
            print("  - " + d)
        print()
    cfg = cfg_planilha if args.usar_planilha else cfg_codigo
    print(f"Critérios usados: {'planilha' if args.usar_planilha else 'criterios.py'}\n")
    anuncios, planilha = ler_anuncios(args.planilha)

    if args.anuncio:
        with open(args.anuncio, encoding="utf-8") as f:
            modo_anuncio(cfg, anuncios, Anuncio.de_dict(json.load(f)))
    elif args.interativo:
        modo_anuncio(cfg, anuncios, modo_interativo())
    else:
        modo_base(args, cfg, anuncios, planilha)


if __name__ == "__main__":
    main()
