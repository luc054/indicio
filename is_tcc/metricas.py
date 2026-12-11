"""Matriz de confusão e métricas, separadas por conjunto e por nível de evidência."""
from __future__ import annotations

from dataclasses import dataclass

from .indice import Resultado

METODOS = {
    "IS v1": lambda r: None if not r.classe_v1 else r.classe_v1 in ("Alta", "Moderada"),
    "IS v2": lambda r: None if not r.classe_v2 else r.classe_v2 in ("Alta", "Moderada"),
    "Só preço": lambda r: r.suspeito_so_preco,
}


def rotulo(r: Resultado) -> str:
    """Rótulo de referência, distinguindo confirmados de casos por indícios."""
    a = r.anuncio
    c = a.classificacao_manual.casefold()
    if c.startswith("falsific"):
        return "Falsificado (confirmado)" if a.nivel_evidencia.casefold().startswith("confirm") else "Suspeito (por indícios)"
    if c.startswith("original") or c.startswith("legít") or c.startswith("legit"):
        return "Legítimo"
    return "Sem rótulo"


def positivo(r: Resultado) -> bool | None:
    rot = rotulo(r)
    if rot == "Legítimo":
        return False
    if rot == "Sem rótulo":
        return None
    return True


@dataclass
class Metricas:
    vp: int = 0
    fp: int = 0
    fn: int = 0
    vn: int = 0

    @staticmethod
    def _div(a, b):
        return a / b if b else None

    @property
    def n(self):
        return self.vp + self.fp + self.fn + self.vn

    @property
    def precisao(self):
        return self._div(self.vp, self.vp + self.fp)

    @property
    def revocacao(self):
        return self._div(self.vp, self.vp + self.fn)

    @property
    def especificidade(self):
        return self._div(self.vn, self.vn + self.fp)

    @property
    def f1(self):
        p, r = self.precisao, self.revocacao
        if p is None or r is None or (p + r) == 0:
            return None
        return 2 * p * r / (p + r)

    @property
    def acuracia(self):
        return self._div(self.vp + self.vn, self.n)


ESCOPOS = {
    "Todos os rótulos": lambda r: rotulo(r) != "Sem rótulo",
    "Só confirmados + legítimos": lambda r: rotulo(r) in ("Falsificado (confirmado)", "Legítimo"),
}


def calcular(resultados: list[Resultado]) -> list[dict]:
    """Uma linha por (conjunto, escopo, método)."""
    conjuntos = sorted({r.anuncio.conjunto or "Sem conjunto" for r in resultados})
    linhas = []
    for conj in conjuntos + ["Total"]:
        for escopo, filtro in ESCOPOS.items():
            sel = [r for r in resultados
                   if filtro(r) and (conj == "Total" or (r.anuncio.conjunto or "Sem conjunto") == conj)]
            if not sel:
                continue
            for metodo, prever in METODOS.items():
                m = Metricas()
                for r in sel:
                    y, p = positivo(r), prever(r)
                    if y is None or p is None:
                        continue
                    if y and p: m.vp += 1
                    elif y and not p: m.fn += 1
                    elif not y and p: m.fp += 1
                    else: m.vn += 1
                linhas.append({"conjunto": conj, "escopo": escopo, "metodo": metodo, "m": m})
    return linhas
