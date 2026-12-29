"""Cria uma página própria para cada matéria e o mapa do site para os buscadores.

  python -m robo.paginas

Para cada item de site/dados.json, escreve:
  site/m/<código>/index.html   o mesmo site, já aberto na matéria, com título, resumo e imagem
                               dela: é isso que o WhatsApp, o Facebook e o Google leem
  site/m/<código>/capa.jpg     imagem 1200x630 da prévia do link
e, no fim, site/sitemap.xml. Nada disso vai para o repositório (.gitignore): os fluxos do GitHub
geram tudo de novo antes de cada publicação do site.
"""
import html
import json
import re
import shutil
import sys

from PIL import Image, ImageDraw

from . import config
from . import instagram as I

PASTA = config.PASTA_SITE / "m"
E = html.escape


def endereco(it) -> str:
    return f"{config.URL_SITE}/m/{I.codigo(it['id'])}/"


def _trocar(pagina: str, velho: str, novo: str) -> str:
    if pagina.count(velho) != 1:
        raise SystemExit(f"site/index.html mudou: esperava encontrar uma vez só: {velho[:90]}")
    return pagina.replace(velho, novo)


def _texto(t) -> str:
    """Intertítulos ("## ") e parágrafos, como a função textoMateria do site."""
    h = ""
    for bloco in re.split(r"\n(?=## )", str(t)):
        m = re.match(r"## (.+)\n?([\s\S]*)$", bloco)
        if m:
            h += f'<h3 class="intertitulo">{E(m[1].strip())}</h3>'
            bloco = m[2]
        if bloco.strip():
            h += f'<p class="plain">{E(bloco.strip())}</p>'
    return h


def corpo(it) -> str:
    """Versão simples da matéria, para quem lê sem JavaScript (buscadores). O site troca pela completa."""
    ia = it.get("ia") or {}
    h = f'<div class="meta"><span class="src">{E(I.NOME[it["fonte"]])}</span>'
    if it["fonte"] == "diario":
        h += f'<span class="mono">{I.data_br(it.get("data"))}</span><span class="mono">Ed. {E(str(it.get("edicao")))}</span>'
    h += f"</div><h3>{E(I.titulo(it))}</h3>"
    if ia.get("resumo"):
        h += _texto(ia["resumo"])
        if ia.get("pontos"):
            h += '<ul class="pontos">' + "".join(f"<li>{E(p['descricao'])}</li>" for p in ia["pontos"]) + "</ul>"
        if ia.get("merece_atencao") and ia.get("motivo_atencao"):
            h += f'<p class="atencao"><b>Atenção:</b> {E(ia["motivo_atencao"])}</p>'
    else:
        h += f'<p class="plain">{E(I.chamada(it))}</p>'
    return ('<a class="voltar" href="#publicacoes">← Todas as publicações</a>'
            f'<article class="item">{h}</article>')


def _dados_google(it, url) -> str:
    ia = it.get("ia") or {}
    d = {"@context": "https://schema.org", "@type": "Article", "headline": I.titulo(it)[:110],
         "description": I.chamada(it), "image": url + "capa.jpg", "mainEntityOfPage": url, "inLanguage": "pt-BR",
         "publisher": {"@type": "Organization", "name": "Olho de Caranguejo", "url": config.URL_SITE + "/"}}
    if _iso(it.get("data")):
        d["datePublished"] = _iso(it["data"])
    mudou = _iso(ia.get("ampliado_em")) or _iso(ia.get("corrigido_em"))
    if mudou:
        d["dateModified"] = mudou
    return json.dumps(d, ensure_ascii=False).replace("<", "\\u003c")


def _iso(d) -> str:
    return d[:10] if re.match(r"\d{4}-\d{2}-\d{2}", str(d or "")) else ""


def no_google(it) -> bool:
    """Edição do Diário ainda sem matéria só tem o título do documento: fica no site, fora das buscas."""
    return it["fonte"] != "diario" or bool((it.get("ia") or {}).get("resumo"))


def pagina(modelo: str, it) -> str:
    url, tit, cham = endereco(it), I.titulo(it), I.chamada(it)
    p = _trocar(modelo, "<title>Olho de Caranguejo</title>", f"<title>{E(tit)} · Olho de Caranguejo</title>")
    novos = {'<meta name="description" content="': cham, '<meta property="og:title" content="': tit,
             '<meta property="og:description" content="': cham, '<meta property="og:type" content="': "article",
             '<meta property="og:image" content="': url + "capa.jpg", '<meta property="og:url" content="': url,
             '<link rel="canonical" href="': url}
    for inicio, valor in novos.items():
        achado = re.search(re.escape(inicio) + r'[^"]*">', p)
        if not achado:
            raise SystemExit(f"site/index.html mudou: não achei {inicio}")
        p = _trocar(p, achado[0], f'{inicio}{E(valor)}">')
    extra = ('<meta property="og:image:width" content="1200">\n<meta property="og:image:height" content="630">\n'
             f'<script type="application/ld+json">{_dados_google(it, url)}</script>\n')
    if not no_google(it):
        extra += '<meta name="robots" content="noindex">\n'
    p = _trocar(p, "</head>", extra + "</head>")
    p = _trocar(p, '<section data-vista="materia" hidden><div class="materia" id="materia"></div></section>',
                f'<section data-vista="materia"><div class="materia" id="materia">{corpo(it)}</div></section>')
    return _trocar(p, '<section data-vista="publicacoes">', '<section data-vista="publicacoes" hidden>')


def capa(it, destino):
    """Imagem deitada (1200x630), o formato da prévia de links, com as cores das artes das redes."""
    W, H, M = 1200, 630, 64
    t = I._cores(it)
    img = Image.new("RGB", (W, H), t["fundo"])
    d = ImageDraw.Draw(img)
    c = I._caranguejo(250)
    d.rectangle([0, H - 92, W, H], fill=t["escuro"])
    if c:
        img.paste(c, (W - 250 - 40, H - 92 - 215), c)
        d.rectangle([W - 330, H - 92, W, H], fill=t["escuro"])
    d.rectangle([0, 0, W, 12], fill=t["destaque"])
    rot = I.TEMAS_ASSUNTO[I.tema(it)][0] + " · " + I.NOME[it["fonte"]]
    if it["fonte"] == "diario":
        rot += f" · {I.data_br(it.get('data'))}"
    d.text((M, 50), rot.upper(), font=I._fonte("PublicSans.ttf", 28, 700), fill=t["rotulo"])
    larg = W - 2 * M - 190
    ft, linhas, tam = I._titulo_ajustado(d, re.sub(r"R\$\s+", "R$~", I.titulo(it)), larg, 390, maior=76, menor=40)
    y = 108
    for l in linhas:
        if y + tam > H - 100:
            break
        d.text((M, y), l.replace("R$~", "R$ "), font=ft, fill=t["texto"])   # não separa "R$" do número
        y += tam * 1.12
    d.text((M, H - 66), "Olho de Caranguejo", font=I._fonte("Bricolage.ttf", 34, 700), fill=I._sobre(t["escuro"], t))
    img.save(destino, "JPEG", quality=84, optimize=True)


def mapa(itens) -> str:
    linhas = [f"  <url><loc>{config.URL_SITE}/{p}</loc></url>" for p in ("", "sobre/")]
    for it in itens:
        ia = it.get("ia") or {}
        quando = max(_iso(it.get("data")), _iso(ia.get("corrigido_em")), _iso(ia.get("ampliado_em")))
        linhas.append(f"  <url><loc>{endereco(it)}</loc>" + (f"<lastmod>{quando}</lastmod>" if quando else "") + "</url>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "\n".join(linhas) + "\n</urlset>\n")


def main() -> int:
    itens = json.loads(config.ARQ_SITE.read_text(encoding="utf-8"))["itens"]
    modelo = (config.PASTA_SITE / "index.html").read_text(encoding="utf-8")
    if len({I.codigo(i["id"]) for i in itens}) != len(itens):
        print("  ! Dois itens com o mesmo código: um deles vai ficar sem página própria.")
    shutil.rmtree(PASTA, ignore_errors=True)
    padrao = config.PASTA_SITE / "img" / "compartilhar.jpg"
    for it in itens:
        pasta = PASTA / I.codigo(it["id"])
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / "index.html").write_text(pagina(modelo, it), encoding="utf-8")
        try:
            capa(it, pasta / "capa.jpg")
        except Exception as e:  # sem imagem própria, vale a imagem geral do site
            print(f"  ! Capa de {it['id']}: {e}")
            shutil.copy(padrao, pasta / "capa.jpg")
    (config.PASTA_SITE / "sitemap.xml").write_text(mapa([i for i in itens if no_google(i)]), encoding="utf-8")
    print(f"{len(itens)} páginas de matéria criadas em site/m/ e mapa do site atualizado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
