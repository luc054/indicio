"""Navegador da coleta: abre o Google Chrome normal com um perfil próprio do coletor e se conecta\na ele (o login da Shopee feito nessa janela fica guardado)."""
from __future__ import annotations

import os
import sys

from .extratores import JS_POR_PLATAFORMA, JS_ROLAR, Coleta, montar, plataforma_da_url

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover
    sync_playwright = None


ARGS = ["--disable-blink-features=AutomationControlled", "--lang=pt-BR"]
PORTA = 9222


def achar_chrome() -> str | None:
    """Caminho do chrome.exe (ou msedge.exe) instalado no Windows; no Linux/Mac, o do PATH."""
    import shutil
    cands = []
    for base in (os.environ.get("PROGRAMFILES"), os.environ.get("PROGRAMFILES(X86)"), os.environ.get("LOCALAPPDATA")):
        if base:
            cands += [os.path.join(base, "Google", "Chrome", "Application", "chrome.exe"),
                      os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe")]
    for c in cands:
        if os.path.exists(c):
            return c
    for nome in ("google-chrome", "chrome", "chromium", "chromium-browser"):
        c = shutil.which(nome)
        if c:
            return c
    return os.environ.get("TCC_CHROME")


def _porta_aberta(porta: int) -> bool:
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{porta}/json/version", timeout=2) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


class Navegador:
    """Abre o Google Chrome de verdade (não o Chromium de teste), com um perfil próprio do
    coletor, e se conecta a ele. Como é um Chrome normal, a Shopee aceita o login: faça login
    uma vez nessa janela e ele fica guardado para as próximas coletas. A janela continua aberta
    depois da coleta e é reaproveitada na próxima vez."""

    def __init__(self, pasta_perfil: str):
        if sync_playwright is None:
            sys.exit("O Playwright não está instalado. No terminal do VS Code, rode:\n"
                     "    python -m pip install playwright")
        self.pasta_perfil = pasta_perfil
        self._pw = None
        self.ctx = None
        self._browser = None
        self._pagina = None

    def _abrir_chrome(self):
        import subprocess
        import time
        chrome = achar_chrome()
        if not chrome:
            return False
        args = [chrome, f"--remote-debugging-port={PORTA}", f"--user-data-dir={os.path.abspath(self.pasta_perfil)}",
                "--no-first-run", "--no-default-browser-check", "--lang=pt-BR"]
        if os.environ.get("TCC_HEADLESS") == "1":
            args += ["--headless=new"]
        if os.environ.get("TCC_NO_SANDBOX") == "1":      # só para testes em servidor Linux
            args += ["--no-sandbox"]
        subprocess.Popen(args + ["about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(40):
            if _porta_aberta(PORTA):
                return True
            time.sleep(0.5)
        return False

    def __enter__(self):
        os.makedirs(self.pasta_perfil, exist_ok=True)
        self._pw = sync_playwright().start()
        # 1) Chrome normal com porta de depuração (janela do coletor já aberta ou nova)
        if _porta_aberta(PORTA) or self._abrir_chrome():
            try:
                self._browser = self._pw.chromium.connect_over_cdp(f"http://127.0.0.1:{PORTA}")
                self.ctx = self._browser.contexts[0] if self._browser.contexts else self._browser.new_context()
                return self
            except Exception as e:  # noqa: BLE001
                print(f"Não consegui me conectar ao Chrome ({e}). Usando o navegador do Playwright.")
        # 2) reserva: navegador controlado pelo Playwright
        opcoes = dict(user_data_dir=self.pasta_perfil + "_playwright",
                      headless=os.environ.get("TCC_HEADLESS") == "1", args=ARGS,
                      ignore_default_args=["--enable-automation", "--no-sandbox"], chromium_sandbox=True,
                      viewport={"width": 1440, "height": 900}, locale="pt-BR")
        erro = None
        for canal in ("chrome", "msedge", None):
            try:
                self.ctx = self._pw.chromium.launch_persistent_context(
                    **opcoes, **({"channel": canal} if canal else {}))
                break
            except Exception as e:  # noqa: BLE001
                erro = e
        if self.ctx is None:
            raise SystemExit("Não consegui abrir o navegador. Instale o Google Chrome ou rode:\n"
                             "    python -m playwright install chromium\n"
                             f"Detalhe: {erro}")
        return self

    def __exit__(self, *exc):
        try:
            if self._browser is not None:
                # Chrome normal: fecha só a aba do coletor e deixa a janela aberta (com o login)
                if self._pagina is not None and not self._pagina.is_closed():
                    try:
                        self._pagina.close()
                    except Exception:  # noqa: BLE001
                        pass
            else:
                self.ctx.close()
        finally:
            self._pw.stop()

    @property
    def pagina(self):
        if self._pagina is None or self._pagina.is_closed():
            self._pagina = self.ctx.new_page()
            try:
                self._pagina.bring_to_front()
            except Exception:  # noqa: BLE001
                pass
        return self._pagina

    def _precisa_login(self, page) -> bool:
        u = page.url.lower()
        return any(x in u for x in ("/buyer/login", "/verify/", "captcha", "/login?"))

    def esperar_login(self, page, limite_s: int = 600) -> bool:
        """Espera o usuário fazer login/verificação na janela (sem precisar apertar Enter)."""
        print("\n>> O site pediu login ou verificação. Faça login na janela do navegador que o "
              "coletor abriu;\n   ele continua sozinho quando o login terminar (até 10 minutos).")
        for _ in range(limite_s // 2):
            page.wait_for_timeout(2000)
            if not self._precisa_login(page):
                page.wait_for_timeout(2000)
                return True
        return False

    def login_shopee(self):
        page = self.pagina
        page.goto("https://shopee.com.br/buyer/login", wait_until="domcontentloaded", timeout=90000)
        page.wait_for_timeout(2000)
        if not self._precisa_login(page):
            print("Você já está logado na Shopee neste navegador.")
            return True
        ok = self.esperar_login(page)
        print("Login salvo. As próximas coletas da Shopee usam essa sessão." if ok
              else "O login não foi concluído.")
        return ok

    def coletar(self, url: str) -> tuple[Coleta, object]:
        plataforma = plataforma_da_url(url)
        page = self.pagina
        page.goto(url, wait_until="domcontentloaded", timeout=90000)
        for tentativa in range(3):
            page.wait_for_timeout(2500)
            if self._precisa_login(page):
                if not self.esperar_login(page):
                    raise RuntimeError("login não concluído")
                page.goto(url, wait_until="domcontentloaded", timeout=90000)
                continue
            try:
                page.wait_for_selector("h1", timeout=15000)
            except Exception:  # noqa: BLE001
                pass
            page.evaluate(JS_ROLAR)
            dados = page.evaluate(JS_POR_PLATAFORMA[plataforma])
            if dados.get("erro"):
                if tentativa < 2:
                    input("\n>> Não encontrei o título do anúncio. Se aparecer login, captcha ou "
                          "aviso na janela, resolva e pressione Enter...")
                    page.goto(url, wait_until="domcontentloaded", timeout=90000)
                    continue
                raise RuntimeError("Página sem título de anúncio: " + (dados.get("amostra") or "")[:200])
            return montar(page.url if plataforma == "Site proprio" else url, plataforma, dados), page
        raise RuntimeError("Não foi possível ler o anúncio.")

    def baixar(self, url: str) -> bytes | None:
        """Baixa um arquivo usando os cookies do navegador (fotos)."""
        try:
            r = self.ctx.request.get(url, timeout=30000)
            if r.ok:
                return r.body()
        except Exception:  # noqa: BLE001
            return None
        return None
