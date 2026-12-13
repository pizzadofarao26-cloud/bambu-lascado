"""Publica no Instagram e no Facebook os posts feitos à mão no Olho do Admin (aba "Postar").

O painel grava o post na tabela public.posts do Supabase; este script lê a fila
(função posts_na_fila, sem senha) e publica com as chaves que já estão no GitHub.
O que já foi publicado fica em dados/posts_manuais.json, que o painel lê para mostrar
"Publicado" e os links. Roda a cada 10 minutos (.github/workflows/posts.yml).
"""
import json
import sys
from datetime import datetime, timezone

import requests

from . import config
from . import instagram as I

SUPABASE = "https://wuzrxxdvlksqjndkayym.supabase.co"
CHAVE_PUBLICA = "sb_publishable_mqcAQC7bGyIJ8WGT62sX7g_2qRj8Ygt"   # a mesma do site; só lê a fila
ARQ = config.RAIZ / "dados" / "posts_manuais.json"
TENTATIVAS = 3


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fila() -> list[dict]:
    r = requests.post(f"{SUPABASE}/rest/v1/rpc/posts_na_fila", json={},
                      headers={"apikey": CHAVE_PUBLICA, "Content-Type": "application/json"}, timeout=30)
    r.raise_for_status()
    return r.json()


def no_instagram(p, url_img) -> dict:
    leg = p["texto"] + ("\n\n🔗 Mais no link da bio" if p.get("link") else "")
    cont = I._post(f"{I.CONTA}/media", image_url=url_img, caption=leg[:2200])["id"]
    for _ in range(30):
        st = I._get(cont, fields="status_code").get("status_code")
        if st == "FINISHED":
            break
        if st in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"imagem recusada pelo Instagram ({st})")
        I.time.sleep(4)
    mid = I._post(f"{I.CONTA}/media_publish", creation_id=cont)["id"]
    try:
        link = I._get(mid, fields="permalink").get("permalink", "")
    except Exception:
        link = ""
    return {"id": mid, "link": link}


def no_facebook(p, url_img, token) -> str:
    leg = p["texto"] + (f"\n\n🔗 {p['link']}" if p.get("link") else "")
    r = requests.post(f"https://graph.facebook.com/v23.0/{config.FACEBOOK_PAGE_ID}/photos",
                      data={"url": url_img, "message": leg, "access_token": token}, timeout=90)
    if r.status_code >= 400:
        raise RuntimeError(f"{r.status_code} {r.text[:300]}")
    return r.json().get("post_id") or r.json().get("id")


def main() -> int:
    feitos = I._ler(ARQ, {})
    try:
        pendentes = fila()
    except Exception as e:
        print(f"Posts do admin: não consegui ler a fila: {e}")
        return 0
    token_fb = None
    mudou = False
    for p in pendentes:
        reg = feitos.setdefault(p["id"], {"criado_em": p["criado_em"], "tentativas": 0})
        if reg.get("status") == "publicado" or reg["tentativas"] >= TENTATIVAS:
            continue
        url_img = f"{SUPABASE}/storage/v1/object/public/posts/{p['imagem']}"
        erros = []
        if "instagram" in p["redes"] and not reg.get("instagram"):
            try:
                if not I.TOKEN:
                    raise RuntimeError("sem INSTAGRAM_TOKEN")
                reg["instagram"] = no_instagram(p, url_img)
                print(f"Posts do admin: Instagram OK {p['id']}")
            except Exception as e:
                erros.append(f"Instagram: {e}")
        if "facebook" in p["redes"] and not reg.get("facebook"):
            try:
                if not I.FB_TOKEN:
                    raise RuntimeError("sem FACEBOOK_TOKEN")
                token_fb = token_fb or I._token_pagina()
                reg["facebook"] = no_facebook(p, url_img, token_fb)
                print(f"Posts do admin: Facebook OK {p['id']}")
            except Exception as e:
                erros.append(f"Facebook: {e}")
        reg["tentativas"] += 1
        reg["quando"] = _agora()
        if erros:
            reg["status"], reg["erro"] = "erro", " · ".join(erros)[:500]
            print(f"Posts do admin: falhou {p['id']}: {reg['erro']}")
        else:
            reg["status"] = "publicado"
            reg.pop("erro", None)
        mudou = True
    if mudou:
        ARQ.write_text(json.dumps(feitos, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Posts do admin: {len(pendentes)} na fila.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
