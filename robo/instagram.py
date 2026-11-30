"""Publica no Instagram as matérias novas do site.

Duas etapas, porque o Instagram só aceita imagem que já esteja num endereço público:

  python -m robo.instagram --preparar   desenha a imagem (site/insta/<código>.jpg) das matérias
                                        novas e põe na fila. Roda antes de o site ser publicado.
  python -m robo.instagram --publicar   publica a fila, depois que o site está no ar.

Precisa de INSTAGRAM_TOKEN (token da "API do Instagram com login do Instagram", da Meta).
Sem token, as duas etapas não fazem nada. Na primeira vez, tudo o que já existe no site é
marcado como visto: só matérias novas vão para o Instagram.
"""
import argparse
import json
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont

from . import config

# A Meta entrega dois tipos de chave: "IGAA..." (login do Instagram, fala com graph.instagram.com)
# e "EAA..." (login unificado/Facebook, fala com graph.facebook.com usando o número da conta).
TOKEN = config.INSTAGRAM_TOKEN.strip()
FACEBOOK = not TOKEN.startswith("IG")
API = "https://graph.facebook.com/v23.0" if FACEBOOK else "https://graph.instagram.com/v23.0"
CONTA = config.INSTAGRAM_USER_ID if FACEBOOK else "me"
ARQ = config.RAIZ / "dados" / "instagram.json"
PASTA = config.PASTA_SITE / "insta"
LETRAS = Path(__file__).parent / "letras"
POR_RODADA = 3          # no máximo 3 posts por rodada (12 por dia): não encher o feed de quem segue
DIAS_VALIDADE = 3       # matéria com mais de 3 dias não vai mais para o Instagram
NOME = {"diario": "Diário Oficial", "tcm": "TCM-BA", "emendas": "Emenda federal"}
TAGS = "#Canavieiras #OlhoDeCaranguejo"
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]


def _ler(arq, padrao):
    try:
        return json.loads(Path(arq).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return padrao


def _gravar(arq, dados):
    Path(arq).write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")


# ---------- textos (os mesmos do site, em site/index.html) ----------
def codigo(id_: str) -> str:
    h = 5381
    for ch in str(id_):
        h = ((h * 33) ^ ord(ch)) & 0xFFFFFFFF
    s, n = "", h
    while n:
        n, r = divmod(n, 36)
        s = "0123456789abcdefghijklmnopqrstuvwxyz"[r] + s
    return (s or "0").rjust(6, "0")[-6:]


def link(it) -> str:
    return f"olhodecaranguejo.com.br/?p={codigo(it['id'])}"


def data_br(iso) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" if iso and len(iso) >= 10 else ""


def brl(v) -> str:
    return "R$ " + f"{v or 0:,.0f}".replace(",", ".")


def primeira_linha(t) -> str:
    return re.sub(r"^[-–\s]+", "", str(t or "").split("\n")[0])


def primeira_frase(t, maximo=130) -> str:
    t = str(t or "").strip()
    f = re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ0-9“\"])", t)[0] if t else ""
    return re.sub(r"\s+\S*$", "", f[:maximo]) + "…" if len(f) > maximo else f


def titulo(it) -> str:
    if (it.get("ia") or {}).get("titulo"):
        return it["ia"]["titulo"]
    if it["fonte"] == "tcm":
        tipo = "anual" if it.get("tipo") == "Governo" else "mensal"
        return f"Prestação de contas {tipo} {it.get('competencia')}: {it.get('unidade', '').replace(' Municipal de CANAVIEIRAS', '')}"
    if it["fonte"] == "emendas":
        return f"Emenda de {it['parlamentar']} ({it.get('ano')})" if it.get("parlamentar") else primeira_linha(it.get("titulo_original"))
    t = primeira_linha(it.get("titulo_original"))
    return t[:137] + "…" if len(t) > 140 else (t or f"Edição {it.get('edicao')}")


def chamada(it) -> str:
    ia = it.get("ia") or {}
    if ia.get("chamada"):
        return ia["chamada"]
    if ia.get("resumo"):
        return primeira_frase(ia["resumo"])
    if it["fonte"] == "emendas":
        return f"{brl(it.get('valor'))} para Canavieiras. Situação no governo federal: {it.get('situacao') or 'não informada'}."
    if it["fonte"] == "tcm":
        fora = " Registrada como fora do prazo." if re.search(r"fora|não", it.get("status") or "", re.I) else ""
        return f"Enviada ao Tribunal de Contas dos Municípios em {it.get('data_envio')}.{fora}"
    return primeira_frase(primeira_linha(it.get("titulo_original")), 160)


def legenda(it) -> str:
    fim = f"\n\nMatéria completa no site (link na bio):\n{link(it)}\n\n{TAGS}"
    ia = it.get("ia") or {}
    if ia.get("post"):
        t = re.sub(r"\n*(👉[^\n]*|#Canavieiras[^\n]*)$", "", ia["post"], flags=re.I | re.M)
        return re.sub(r"\n*Fique de olho!?\s*$", "", t, flags=re.I).strip() + fim
    if it["fonte"] == "tcm":
        quem = "A Câmara de Vereadores de Canavieiras" if re.search("camara", it.get("unidade", ""), re.I) else "A Prefeitura de Canavieiras"
        c = it.get("competencia") or ""
        oque = (f"a prestação de contas anual de {c}" if it.get("tipo") == "Governo" else
                f"as contas de transição de {c}" if it.get("tipo") == "Transição" else
                f"a prestação de contas de {MESES[int(c[:2]) - 1]} de {c[3:]}" if re.fullmatch(r"\d{2}/\d{4}", c) else
                f"a prestação de contas de {c}")
        if re.search("fora do prazo", it.get("status") or "", re.I):
            corpo = f"{quem} mandou {oque} para o Tribunal de Contas dos Municípios em {it.get('data_envio')}. O próprio TCM marcou a entrega como fora do prazo."
        else:
            corpo = f"{quem} mandou {oque} para o Tribunal de Contas dos Municípios em {it.get('data_envio')}, e o TCM registrou a entrega como {(it.get('status') or '').lower()}."
        return corpo + fim
    if it["fonte"] == "emendas":
        dt = it.get("detalhes") or {}
        t = f"💰 {it.get('parlamentar')} indicou {brl(it.get('valor'))} em emenda Pix para Canavieiras em {it.get('ano')}."
        if dt.get("pagamentos"):
            t += f" O governo federal pagou o valor em {data_br(dt['pagamentos'][-1]['data'])}."
        elif re.search("impedido", it.get("situacao") or "", re.I):
            t += " O dinheiro ainda não saiu: a emenda está impedida no Transferegov."
        return t + "\n\nFonte: Transferegov." + fim
    return f"Saiu no Diário Oficial de Canavieiras de {data_br(it.get('data'))}, edição {it.get('edicao')}: {titulo(it)}." + fim


# ---------- imagem 1080x1350, igual à do botão Instagram do site ----------
def _fonte(arq, tam, peso):
    f = ImageFont.truetype(str(LETRAS / arq), tam)
    eixos = [a["name"] for a in f.get_variation_axes()]
    f.set_variation_by_axes([{b"Weight": peso, b"Optical size": min(96, max(12, tam)), b"Width": 100}[n] for n in eixos])
    return f


def _quebrar(d, texto, fonte, larg):
    linhas, linha = [], ""
    for p in str(texto).split():
        t = f"{linha} {p}" if linha else p
        if d.textlength(t, font=fonte) > larg and linha:
            linhas.append(linha)
            linha = p
        else:
            linha = t
    return linhas + ([linha] if linha else [])


TEMAS = {   # cada fonte tem sua cor: quem segue reconhece de longe o tipo de notícia
    "diario":  {"fundo": "#540612", "destaque": "#d23c18", "rotulo": "#f08b6c", "texto": "#fff8ec", "sub": "#ecd6c6", "claro": "#f8efdc", "escuro": "#3a040c"},
    "tcm":     {"fundo": "#0e3a4a", "destaque": "#e0a526", "rotulo": "#f2c65a", "texto": "#f4f8f8", "sub": "#cfe0e4", "claro": "#eef4f2", "escuro": "#0a2a36"},
    "emendas": {"fundo": "#12452f", "destaque": "#d9a21b", "rotulo": "#e9c45a", "texto": "#f7f5ec", "sub": "#d3e3d8", "claro": "#f3f1e4", "escuro": "#0b3322"},
}
MES_CURTO = ["JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ"]


def _selo(it):
    if it["fonte"] == "tcm" and re.search("fora do prazo", it.get("status") or "", re.I):
        return "FORA DO PRAZO"
    if (it.get("ia") or {}).get("merece_atencao"):
        return "MERECE ATENÇÃO"
    if it["fonte"] == "emendas" and re.search("impedid", it.get("situacao") or "", re.I):
        return "EMENDA IMPEDIDA"
    return ""


def _numero(it):
    """O número grande do layout 'faixa': valor da emenda, competência do TCM ou dia do Diário."""
    if it["fonte"] == "emendas" and it.get("valor"):
        v = it["valor"]
        return (f"R$ {v / 1e6:.1f} mi".replace(".0 ", " ").replace(".", ",") if v >= 1e6
                else f"R$ {v / 1e3:.0f} mil")
    if it["fonte"] == "tcm" and it.get("competencia"):
        return it["competencia"]
    d = it.get("data") or ""
    return f"{d[8:10]} {MES_CURTO[int(d[5:7]) - 1]}" if len(d) >= 10 else ""


def _caranguejo(tam):
    simb = config.PASTA_SITE / "img" / "simbolo.png"
    return Image.open(simb).convert("RGBA").resize((tam, tam)) if simb.exists() else None


def _titulo_ajustado(d, texto, larg, alt_max, maior=84, menor=48):
    tam = maior
    while True:
        ft = _fonte("Bricolage.ttf", tam, 800)
        linhas = _quebrar(d, texto, ft, larg)
        if len(linhas) * tam * 1.1 <= alt_max or tam <= menor:
            return ft, linhas, tam
        tam -= 4


def _pilula(d, x, y, texto, fundo, cor):
    f = _fonte("PublicSans.ttf", 28, 800)
    w = d.textlength(texto, font=f)
    d.rounded_rectangle([x, y, x + w + 40, y + 50], radius=25, fill=fundo)
    d.text((x + 20, y + 9), texto, font=f, fill=cor)
    return y + 70


def desenhar(it, destino: Path, estilo: int = 0):
    """Três layouts que se revezam (0 clássico, 1 caranguejo grande, 2 faixa) e uma cor por fonte."""
    W, H, M = 1080, 1350, 84
    t = TEMAS.get(it["fonte"], TEMAS["diario"])
    estilo %= 3
    img = Image.new("RGB", (W, H), t["claro"] if estilo == 2 else t["fundo"])
    d = ImageDraw.Draw(img)
    rot = NOME.get(it["fonte"], "") + (f" · {data_br(it.get('data'))}" if it["fonte"] == "diario" else "")
    selo = _selo(it)
    marca = _fonte("Bricolage.ttf", 38, 700)
    fr = _fonte("PublicSans.ttf", 32, 600)
    fc = _fonte("PublicSans.ttf", 40, 500)
    rodape = _fonte("PublicSans.ttf", 40, 700)

    if estilo == 0:      # clássico: caranguejo no canto, título grande
        d.rectangle([0, H - 150, W, H], fill=t["destaque"])
        c = _caranguejo(230)
        if c: img.paste(c, (W - M - 230, 70), c)
        d.text((M, 96), "Olho de Caranguejo", font=marca, fill=t["claro"])
        d.text((M, 150), rot.upper(), font=fr, fill=t["rotulo"])
        y = 340
        if selo: y = _pilula(d, M, 260, selo, t["destaque"], t["texto"]) + 10
        ft, linhas, tam = _titulo_ajustado(d, titulo(it), W - 2 * M, 560)
        cor_tit, cor_sub, lim = t["texto"], t["sub"], H - 260
    elif estilo == 1:    # caranguejo grande espiando no canto de baixo
        d.rectangle([0, 0, W, 14], fill=t["destaque"])
        c = _caranguejo(470)
        if c: img.paste(c, (W - 390, H - 150 - 330), c)
        d.rectangle([0, H - 150, W, H], fill=t["escuro"])
        d.text((M, 80), rot.upper(), font=fr, fill=t["rotulo"])
        y = 150
        if selo: y = _pilula(d, M, 140, selo, t["destaque"], t["texto"])
        ft, linhas, tam = _titulo_ajustado(d, titulo(it), W - 2 * M, 600, maior=88)
        cor_tit, cor_sub, lim = t["texto"], t["sub"], H - 520
    else:                # faixa: número grande no alto, texto escuro em fundo claro
        d.rectangle([0, 0, W, 400], fill=t["fundo"])
        d.rectangle([0, H - 150, W, H], fill=t["fundo"])
        c = _caranguejo(200)
        if c: img.paste(c, (W - M - 200, 60), c)
        d.text((M, 70), rot.upper(), font=fr, fill=t["rotulo"])
        num = _numero(it)
        if num: d.text((M, 140), num, font=_fonte("Bricolage.ttf", 150, 800), fill=t["texto"])
        y = 450
        if selo: y = _pilula(d, M, 440, selo, t["destaque"], t["texto"])
        ft, linhas, tam = _titulo_ajustado(d, titulo(it), W - 2 * M, 440, maior=72, menor=44)
        cor_tit, cor_sub, lim = t["escuro"], t["fundo"], H - 230

    for l in linhas:
        d.text((M, y), l, font=ft, fill=cor_tit)
        y += (tam + 4) * 1.08
    y += 30
    larg_sub = W - 2 * M - (300 if estilo == 1 else 0)
    for l in _quebrar(d, chamada(it), fc, larg_sub)[:5]:
        if y > lim:
            break
        d.text((M, y), l, font=fc, fill=cor_sub)
        y += 54
    d.text((M, H - 98), "Leia completo: olhodecaranguejo.com.br", font=rodape, fill=t["texto"])
    destino.parent.mkdir(parents=True, exist_ok=True)
    img.save(destino, "JPEG", quality=88, optimize=True)


# ---------- etapas ----------
def preparar() -> int:
    if not TOKEN:
        print("Instagram: sem INSTAGRAM_TOKEN, pulado.")
        return 0
    try:   # confere a chave logo no começo, para o erro aparecer claro no Actions
        eu = _get(CONTA, fields="username")
        print(f"Instagram: conectado como @{eu.get('username')}")
    except Exception as e:
        print(f"Instagram: a chave não funcionou ({len(TOKEN)} caracteres; a chave certa tem mais de 100): {e}")
        return 0
    itens = _ler(config.ARQ_ITENS, [])
    est = _ler(ARQ, None)
    if est is None:   # primeira vez: o que já está no site não vai para o Instagram
        _gravar(ARQ, {"vistos": sorted(i["id"] for i in itens), "fila": [], "postados": {}})
        print(f"Instagram: primeira vez, {len(itens)} matérias antigas marcadas como vistas.")
        return 0
    vistos, limite = set(est["vistos"]), (date.today() - timedelta(days=DIAS_VALIDADE)).isoformat()
    novos = [i for i in itens if i["id"] not in vistos]
    for i in novos:
        est["vistos"].append(i["id"])
        # Diário sem matéria da IA (só o título do ato) e itens velhos não vão para o feed
        if (i.get("data") or "") < limite or (i["fonte"] == "diario" and not i.get("ia")):
            continue
        desenhar(i, PASTA / f"{codigo(i['id'])}.jpg", estilo=len(est["postados"]) + len(est["fila"]))
        est["fila"].append(i["id"])
        est.setdefault("fila_fb", []).append(i["id"])
    # limpa imagens com mais de 30 dias
    for f in PASTA.glob("*.jpg") if PASTA.exists() else []:
        if time.time() - f.stat().st_mtime > 30 * 86400:
            f.unlink()
    _gravar(ARQ, est)
    print(f"Instagram: {len(est['fila'])} na fila.")
    return 0


def _post(caminho, **dados):
    r = requests.post(f"{API}/{caminho}", data=dados | {"access_token": TOKEN}, timeout=60)
    if r.status_code >= 400:
        raise RuntimeError(f"{caminho}: {r.status_code} {r.text[:300]}")
    return r.json()


def _get(caminho, **params):
    r = requests.get(f"{API}/{caminho}", params=params | {"access_token": TOKEN}, timeout=60)
    if r.status_code >= 400:
        raise RuntimeError(f"{caminho}: {r.status_code} {r.text[:300]}")
    return r.json()


def publicar_um(it, url_img) -> str:
    cont = _post(f"{CONTA}/media", image_url=url_img, caption=legenda(it)[:2200])["id"]
    for _ in range(30):   # o Instagram baixa e processa a imagem antes de liberar
        st = _get(cont, fields="status_code").get("status_code")
        if st == "FINISHED":
            break
        if st in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"imagem recusada pelo Instagram ({st})")
        time.sleep(4)
    return _post(f"{CONTA}/media_publish", creation_id=cont)["id"]


def _no_ar(url, tentativas=20) -> bool:
    for _ in range(tentativas):   # o GitHub Pages leva um ou dois minutos para publicar
        try:
            if requests.head(url, timeout=20).status_code == 200:
                return True
        except requests.RequestException:
            pass
        time.sleep(15)
    return False


# ---------- página do Facebook (mesma arte; lá o link é clicável) ----------
FB_TOKEN = config.FACEBOOK_TOKEN.strip()


def legenda_fb(it) -> str:
    t = legenda(it)
    return t.replace(f"Matéria completa no site (link na bio):\n{link(it)}",
                     f"Matéria completa: https://{link(it)}")


def _token_pagina():
    """Aceita a chave da própria página ou a chave longa do usuário (aí pede a da página à Meta)."""
    base = "https://graph.facebook.com/v23.0"
    eu = requests.get(f"{base}/me", params={"fields": "id", "access_token": FB_TOKEN}, timeout=30)
    if eu.status_code >= 400:
        raise RuntimeError(f"chave do Facebook não funcionou ({len(FB_TOKEN)} caracteres; a certa tem mais de 100): {eu.text[:200]}")
    if eu.json().get("id") == config.FACEBOOK_PAGE_ID:
        return FB_TOKEN
    pg = requests.get(f"{base}/{config.FACEBOOK_PAGE_ID}", params={"fields": "access_token", "access_token": FB_TOKEN}, timeout=30)
    if pg.status_code >= 400 or not pg.json().get("access_token"):
        raise RuntimeError(f"não consegui a chave da página: {pg.text[:200]}")
    return pg.json()["access_token"]


def publicar_facebook(est, por_id):
    if not FB_TOKEN:
        return
    try:
        token = _token_pagina()
    except Exception as e:
        print(f"Facebook: {e}")
        return
    fila = [i for i in est.get("fila_fb", []) if i in por_id]
    erros = 0
    for id_ in fila[:POR_RODADA]:
        url = f"{config.URL_SITE}/insta/{codigo(id_)}.jpg"
        if not _no_ar(url, tentativas=4):
            continue
        try:
            r = requests.post(f"https://graph.facebook.com/v23.0/{config.FACEBOOK_PAGE_ID}/photos",
                              data={"url": url, "message": legenda_fb(por_id[id_]), "access_token": token}, timeout=90)
            if r.status_code >= 400:
                raise RuntimeError(f"{r.status_code} {r.text[:300]}")
            est.setdefault("facebook", {})[id_] = {"post": r.json().get("post_id") or r.json().get("id"),
                                                   "quando": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            fila.remove(id_)
            print(f"Facebook: publicado {id_}")
        except Exception as e:
            erros += 1
            print(f"Facebook: falhou {id_}: {e}")
            if erros >= 2:
                break
    est["fila_fb"] = fila


def publicar() -> int:
    if FB_TOKEN:   # o Facebook roda mesmo com a fila do Instagram vazia
        est = _ler(ARQ, None)
        if est and est.get("fila_fb"):
            publicar_facebook(est, {i["id"]: i for i in _ler(config.ARQ_ITENS, [])})
            _gravar(ARQ, est)
    if not TOKEN:
        print("Instagram: sem INSTAGRAM_TOKEN, pulado.")
        return 0
    est = _ler(ARQ, None)
    if not est or not est["fila"]:
        print("Instagram: fila vazia.")
        return 0
    por_id = {i["id"]: i for i in _ler(config.ARQ_ITENS, [])}
    # destaques primeiro; o resto espera a próxima rodada
    fila = sorted([i for i in est["fila"] if i in por_id], key=lambda i: not por_id[i].get("destaque"))
    erros = 0
    for id_ in fila[:POR_RODADA]:
        it = por_id[id_]
        url = f"{config.URL_SITE}/insta/{codigo(id_)}.jpg"
        if not _no_ar(url):
            print(f"Instagram: imagem ainda não está no ar ({url}), fica para a próxima rodada.")
            break
        try:
            mid = publicar_um(it, url)
            est["postados"][id_] = {"media": mid, "quando": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            est["fila"].remove(id_)
            print(f"Instagram: publicado {id_} ({mid})")
        except Exception as e:
            erros += 1
            print(f"Instagram: falhou {id_}: {e}")
            if erros >= 2:
                break
    est["fila"] = [i for i in est["fila"] if i in por_id]
    _gravar(ARQ, est)
    renovar_token()
    return 0


def renovar_token():
    """O token vale 60 dias; cada renovação estende o prazo. Roda no máximo uma vez por semana."""
    if FACEBOOK:   # chave do login unificado: a renovação é pelo painel da Meta
        return
    est = _ler(ARQ, {})
    ult = est.get("token_renovado_em", "")
    if ult and datetime.fromisoformat(ult) > datetime.now(timezone.utc) - timedelta(days=7):
        return
    try:
        r = requests.get(f"{API.rsplit('/', 1)[0]}/refresh_access_token",
                         params={"grant_type": "ig_refresh_token", "access_token": TOKEN}, timeout=60)
        r.raise_for_status()
        novo = r.json().get("access_token", "")
        est["token_renovado_em"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        _gravar(ARQ, est)
        if novo and novo != TOKEN:
            print("Instagram: AVISO - a Meta devolveu um token diferente; atualize o segredo INSTAGRAM_TOKEN.")
        else:
            print("Instagram: token renovado por mais 60 dias.")
    except Exception as e:
        print(f"Instagram: não consegui renovar o token: {e}")


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--preparar", action="store_true")
    g.add_argument("--publicar", action="store_true")
    g.add_argument("--testar", metavar="ID", help="só desenha a imagem e mostra a legenda de um item")
    a = ap.parse_args()
    if a.testar:
        it = next(i for i in _ler(config.ARQ_ITENS, []) if i["id"] == a.testar)
        desenhar(it, Path(f"teste-insta-{codigo(it['id'])}.jpg"))
        print(legenda(it))
        return 0
    return preparar() if a.preparar else publicar()


if __name__ == "__main__":
    sys.exit(main())
