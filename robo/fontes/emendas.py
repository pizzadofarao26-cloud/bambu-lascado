"""Emendas e repasses federais para Canavieiras.

1. Transferegov - "Emendas Pix" (transferências especiais): API aberta, sem chave.
2. Portal da Transparência - convênios do município (precisa de chave grátis,
   variável PORTAL_TRANSPARENCIA_KEY). Se não houver chave, é pulado.
"""
from datetime import date

import requests

from .. import config


def _num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _api(tabela: str, filtro: str) -> list[dict]:
    r = requests.get(config.TRANSFEREGOV_API + tabela + "?" + filtro,
                     headers={"User-Agent": config.USER_AGENT}, timeout=60)
    r.raise_for_status()
    return r.json()


def _data(v):
    return (v or "")[:10] or None


def detalhes_emenda(id_plano: int) -> dict:
    """O que o Transferegov informa sobre a emenda: uso do dinheiro (executores e metas),
    plano de trabalho e análise, empenho, pagamentos (ordens bancárias) e relatórios de gestão."""
    det = {"executores": [], "plano_trabalho": None, "analise": None,
           "empenhado": 0.0, "pago": 0.0, "pagamentos": [], "relatorios": []}
    for e in _api("executor_especial", f"id_plano_acao=eq.{id_plano}"):
        metas = [{"nome": m.get("nome_meta"), "descricao": (m.get("desc_meta") or "").strip()[:300],
                  "valor": _num(m.get("vl_custeio_emenda_especial_meta")) + _num(m.get("vl_investimento_emenda_especial_meta"))}
                 for m in _api("meta_especial", f"id_executor=eq.{e['id_executor']}&order=sequencial_meta")]
        det["executores"].append({
            "nome": e.get("nome_executor"), "objeto": (e.get("objeto_executor") or "").strip()[:600],
            "custeio": _num(e.get("vl_custeio_executor")), "investimento": _num(e.get("vl_investimento_executor")),
            "metas": metas})
    for pt in _api("plano_trabalho_especial", f"id_plano_acao=eq.{id_plano}"):
        det["plano_trabalho"] = {"situacao": pt.get("situacao_plano_trabalho"),
                                 "inicio": _data(pt.get("data_inicio_execucao_plano_trabalho")),
                                 "fim": _data(pt.get("data_fim_execucao_plano_trabalho"))}
        an = sorted(_api("plano_trabalho_analise_especial", f"id_plano_trabalho=eq.{pt['id_plano_trabalho']}"),
                    key=lambda a: a.get("data_analise_pt") or "")
        if an:
            a = an[-1]
            det["analise"] = {"orgao": a.get("nome_orgao_analise_pt"), "situacao": a.get("situacao_analise_pt"),
                              "parecer": a.get("situacao_parecer_analise_pt"), "data": _data(a.get("data_analise_pt"))}
    for emp in _api("empenho_especial", f"id_plano_acao=eq.{id_plano}"):
        det["empenhado"] += _num(emp.get("valor_empenho"))
        det.setdefault("empenhos", []).append({"numero": emp.get("numero_empenho"), "valor": _num(emp.get("valor_empenho")),
                                               "data": _data(emp.get("data_emissao_empenho")),
                                               "situacao": emp.get("descricao_situacao_empenho")})
        if not emp.get("id_empenho"):
            continue
        for dh in _api("documento_habil_especial", f"id_empenho=eq.{emp['id_empenho']}"):
            for ob in _api("ordem_pagamento_ordem_bancaria_especial", f"id_dh=eq.{dh['id_dh']}"):
                if ob.get("data_emissao_ob"):
                    det["pagamentos"].append({"data": _data(ob["data_emissao_ob"]), "valor": _num(dh.get("valor_dh")),
                                              "ordem_bancaria": ob.get("numero_ordem_bancaria"),
                                              "situacao": ob.get("descricao_situacao_op")})
                    det["pago"] += _num(dh.get("valor_dh"))
                    break
    det["relatorios"] = [{"data": _data(r.get("data_e_hora_relatorio_gestao_novo")), "tipo": r.get("tipo_relatorio_gestao_novo"),
                          "executado": _num(r.get("valor_executado_relatorio_gestao_novo")),
                          "pendente": _num(r.get("valor_pendente_relatorio_gestao_novo")),
                          "situacao": r.get("situacao_relatorio_gestao_novo")}
                         for r in sorted(_api("relatorio_gestao_novo_especial", f"id_plano_acao=eq.{id_plano}"),
                                         key=lambda r: r.get("data_e_hora_relatorio_gestao_novo") or "")]
    det["pagamentos"].sort(key=lambda p: p["data"])
    return det


def emendas_pix() -> list[dict]:
    r = requests.get(
        config.TRANSFEREGOV_API + "plano_acao_especial",
        params={"cnpj_beneficiario_plano_acao": f"eq.{config.CNPJ_PREFEITURA}",
                "order": "ano_emenda_parlamentar_plano_acao.desc"},
        headers={"User-Agent": config.USER_AGENT}, timeout=60)
    r.raise_for_status()
    itens = []
    for e in r.json():
        valor = _num(e.get("valor_custeio_plano_acao")) + _num(e.get("valor_investimento_plano_acao"))
        itens.append({
            "id": f"emenda-pix-{e['id_plano_acao']}",
            "fonte": "emendas",
            "data": f"{e.get('ano_emenda_parlamentar_plano_acao') or e.get('ano_plano_acao')}-01-01",
            "ano": e.get("ano_emenda_parlamentar_plano_acao"),
            "parlamentar": e.get("nome_parlamentar_emenda_plano_acao"),
            "numero_emenda": e.get("numero_emenda_parlamentar_plano_acao"),
            "valor": valor,
            "situacao": e.get("situacao_plano_acao"),
            "areas": e.get("codigo_descricao_areas_politicas_publicas_plano_acao"),
            "motivo_impedimento": e.get("motivo_impedimento_plano_acao"),
            "titulo_original": (
                f"Emenda Pix {e.get('numero_emenda_parlamentar_plano_acao')} de "
                f"{e.get('nome_parlamentar_emenda_plano_acao')}: R$ {valor:,.2f} "
                f"({e.get('situacao_plano_acao')})"),
            "url_pagina": "https://especiais.transferegov.sistema.gov.br/transferencia-especial/plano-acao/detalhe/"
                          f"{e['id_plano_acao']}/dados-basicos",
        })
        try:   # se o detalhe falhar, a emenda sai sem ele (nunca derruba o robô)
            itens[-1]["detalhes"] = detalhes_emenda(e["id_plano_acao"])
        except Exception as erro:
            print(f"  detalhes da emenda {e['id_plano_acao']} falharam: {erro}")
    return itens


def convenios_portal() -> list[dict]:
    if not config.PORTAL_API_KEY:
        return []
    hoje = date.today()
    itens, pagina = [], 1
    while pagina <= 20:
        r = requests.get(
            config.PORTAL_API + "convenios",
            params={"codigoIBGE": config.CODIGO_IBGE,
                    "dataInicial": f"01/01/{hoje.year - 1}",
                    "dataFinal": hoje.strftime("%d/%m/%Y"),
                    "pagina": pagina},
            headers={"chave-api-dados": config.PORTAL_API_KEY, "User-Agent": config.USER_AGENT},
            timeout=60)
        r.raise_for_status()
        lote = r.json()
        if not lote:
            break
        for c in lote:
            objeto = (c.get("dimConvenio") or {}).get("objeto") or ""
            numero = (c.get("dimConvenio") or {}).get("numero") or c.get("id")
            itens.append({
                "id": f"convenio-{c.get('id')}",
                "fonte": "emendas",
                "data": (c.get("dataPublicacao") or c.get("dataInicioVigencia") or "")[:10],
                "valor": _num(c.get("valor")),
                "valor_liberado": _num(c.get("valorLiberado")),
                "situacao": c.get("situacao"),
                "orgao": ((c.get("orgao") or {}).get("nome")),
                "titulo_original": f"Convênio {numero}: {objeto}".strip(),
                "url_pagina": f"https://portaldatransparencia.gov.br/convenios/{c.get('id')}",
            })
        pagina += 1
    return itens


def coletar() -> list[dict]:
    return emendas_pix() + convenios_portal()
