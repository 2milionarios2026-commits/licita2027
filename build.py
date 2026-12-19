#!/usr/bin/env python3
"""Gera docs/index.html com as licitações abertas do PNCP para o ramo de um CNPJ.

Só usa a biblioteca padrão do Python. Rode: python build.py
"""
import html
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).parent
PNCP = "https://pncp.gov.br/api/consulta/v1/contratacoes/proposta"
BRASILAPI = "https://brasilapi.com.br/api/cnpj/v1/"
BRT = timezone(timedelta(hours=-3))
STOP = set("""de da do das dos e em para por com sem a o as os um uma ao aos na no nas nos
ou que se mais outros outras nao especificado especificados especificadas servicos servico
atividades atividade comercio varejista atacadista exceto produtos produto materiais material
geral gerais similares artigos""".split())


def norm(s):
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s.lower()).strip()


def get_json(url, tries=4, timeout=60):
    err = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"accept": "application/json", "user-agent": "licitacoes-site/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read().decode("utf-8")
                return json.loads(body) if body.strip() else None
        except urllib.error.HTTPError as e:
            if e.code in (204, 404):
                return None
            err = e
        except Exception as e:  # rede, timeout, JSON inválido
            err = e
        time.sleep(2 * (i + 1))
    raise RuntimeError(f"falha em {url}: {err}")


def empresa(cnpj):
    try:
        return get_json(BRASILAPI + cnpj, tries=2) or {}
    except Exception as e:
        print("aviso: não consegui consultar o CNPJ:", e, file=sys.stderr)
        return {}


def palavras_do_cnae(dados):
    textos = [dados.get("cnae_fiscal_descricao", "")]
    textos += [c.get("descricao", "") for c in dados.get("cnaes_secundarios", []) if isinstance(c, dict)]
    out = []
    for t in textos:
        for w in norm(t).split():
            w = re.sub(r"[^a-z0-9]", "", w)
            if len(w) >= 5 and w not in STOP and w not in out:
                out.append(w)
    return out[:40]


def buscar_abertas(modalidades, max_pag):
    hoje = datetime.now(BRT).strftime("%Y%m%d")
    achadas = {}
    for mod in modalidades:
        tam = 500
        for pag in range(1, max_pag + 1):
            q = urllib.parse.urlencode({"dataFinal": hoje, "codigoModalidadeContratacao": mod,
                                        "pagina": pag, "tamanhoPagina": tam})
            try:
                r = get_json(f"{PNCP}?{q}")
            except RuntimeError as e:
                if tam == 500:  # alguns ambientes limitam o tamanho da página
                    tam = 50
                    try:
                        q = urllib.parse.urlencode({"dataFinal": hoje, "codigoModalidadeContratacao": mod,
                                                    "pagina": pag, "tamanhoPagina": tam})
                        r = get_json(f"{PNCP}?{q}")
                    except RuntimeError as e2:
                        print("aviso:", e2, file=sys.stderr)
                        break
                else:
                    print("aviso:", e, file=sys.stderr)
                    break
            if not r or not r.get("data"):
                break
            for c in r["data"]:
                achadas[c.get("numeroControlePNCP")] = c
            if pag >= (r.get("totalPaginas") or 1):
                break
        print(f"modalidade {mod}: acumulado {len(achadas)}", file=sys.stderr)
    return list(achadas.values())


def filtrar(compras, cfg, palavras):
    excl = [norm(x) for x in cfg.get("excluir", [])]
    ufs = {u.upper() for u in cfg.get("ufs", [])}
    cidades = {norm(x) for x in cfg.get("cidades", [])}
    vmin, vmax = cfg.get("valor_min"), cfg.get("valor_max")
    agora = datetime.now(BRT).replace(tzinfo=None)
    saida = []
    for c in compras:
        enc = (c.get("dataEncerramentoProposta") or "")[:19]
        try:
            fim = datetime.fromisoformat(enc)
        except ValueError:
            continue
        if fim < agora:
            continue
        uf = ((c.get("unidadeOrgao") or {}).get("ufSigla") or "").upper()
        if ufs and uf not in ufs:
            continue
        mun = norm((c.get("unidadeOrgao") or {}).get("municipioNome") or "")
        if cidades and mun not in cidades:
            continue
        val = c.get("valorTotalEstimado") or 0
        if vmin is not None and val and val < vmin:
            continue
        if vmax is not None and val and val > vmax:
            continue
        txt = norm((c.get("objetoCompra") or "") + " " + (c.get("informacaoComplementar") or ""))
        if any(x and x in txt for x in excl):
            continue
        hits = [p for p in palavras if p in txt]
        if palavras and not hits:
            continue
        saida.append({"c": c, "fim": fim, "hits": hits, "uf": uf})
    saida.sort(key=lambda x: x["fim"])
    return saida


def brl(v):
    if not v:
        return "valor sigiloso ou não informado"
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def link_pncp(c):
    cnpj = (c.get("orgaoEntidade") or {}).get("cnpj")
    if cnpj and c.get("anoCompra") and c.get("sequencialCompra"):
        return f"https://pncp.gov.br/app/editais/{cnpj}/{c['anoCompra']}/{c['sequencialCompra']}"
    return ""


def render(itens, info, cfg, palavras, total_lidas):
    e = html.escape
    agora = datetime.now(BRT)
    nome = info.get("razao_social") or "sua empresa"
    cnpj = cfg["cnpj"]
    cnpj_fmt = f"{cnpj[:2]}.{cnpj[2:5]}.{cnpj[5:8]}/{cnpj[8:12]}-{cnpj[12:]}" if len(cnpj) == 14 else cnpj
    ramo = info.get("cnae_fiscal_descricao") or ""
    linhas = []
    for it in itens:
        c = it["c"]
        dias = (it["fim"].date() - agora.date()).days
        quando = "hoje" if dias == 0 else "amanhã" if dias == 1 else f"em {dias} dias"
        urg = " urgente" if dias <= 2 else ""
        org = c.get("orgaoEntidade") or {}
        un = c.get("unidadeOrgao") or {}
        l1 = link_pncp(c)
        l2 = c.get("linkSistemaOrigem") or ""
        links = ""
        if l1:
            links += f'<a href="{e(l1)}" target="_blank" rel="noopener">Ver no PNCP</a>'
        if l2.startswith("https://"):
            links += f'<a href="{e(l2)}" target="_blank" rel="noopener">Portal de origem</a>'
        hits = "".join(f"<span class=tag>{e(h)}</span>" for h in it["hits"][:6])
        busca = norm(f"{c.get('objetoCompra','')} {org.get('razaosocial','')} {un.get('municipioNome','')}")
        linhas.append(f"""<li class="item{urg}" data-uf="{e(it['uf'])}" data-q="{e(busca)}">
<div class="prazo"><b>{e(quando)}</b><small>{it['fim'].strftime('%d/%m %H:%M')}</small></div>
<div class="corpo"><p class="obj">{e((c.get('objetoCompra') or '')[:420])}</p>
<p class="meta">{e(org.get('razaosocial',''))} · {e(un.get('municipioNome',''))}/{e(it['uf'])} · {e(c.get('modalidadeNome',''))} · {e(brl(c.get('valorTotalEstimado')))}</p>
<div class="rod">{hits}<span class="links">{links}</span></div></div></li>""")
    ufs = sorted({it["uf"] for it in itens if it["uf"]})
    opts = "".join(f'<option value="{e(u)}">{e(u)}</option>' for u in ufs)
    vazio = "" if itens else "<p class=vazio>Nenhuma licitação aberta bate com o seu ramo agora. Ajuste as palavras em config.json.</p>"
    aviso = "" if palavras else "<p class=aviso>Sem palavras-chave: mostrando tudo. Preencha palavras_chave em config.json para filtrar pelo seu ramo.</p>"
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Licitações abertas · {e(nome)}</title>
<style>
:root{{--bg:#f5f6f8;--tx:#16222e;--mut:#5a6876;--ln:#d9dee4;--ac:#1d4e89;--wa:#b4570a;--sf:#fff}}
@media(prefers-color-scheme:dark){{:root{{--bg:#11171d;--tx:#e8edf2;--mut:#9aa8b6;--ln:#2a3541;--ac:#7fb0ea;--wa:#f0a15a;--sf:#18212a}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--tx);font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}}
main{{max-width:880px;margin:0 auto;padding:28px 16px 64px}}
h1{{font:600 28px/1.2 Georgia,"Times New Roman",serif;margin:0 0 4px}}
.sub{{color:var(--mut);margin:0 0 20px;font-size:14px}}
.barra{{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 16px}}
.barra input,.barra select{{font:inherit;padding:9px 11px;border:1px solid var(--ln);border-radius:6px;background:var(--sf);color:var(--tx)}}
.barra input{{flex:1;min-width:200px}}
.cont{{color:var(--mut);font-size:14px;margin:0 0 8px}}
ul{{list-style:none;margin:0;padding:0;border-top:1px solid var(--ln)}}
.item{{display:grid;grid-template-columns:92px 1fr;gap:16px;padding:16px 0;border-bottom:1px solid var(--ln)}}
.prazo b{{display:block;font-size:15px}}.prazo small{{color:var(--mut);font-variant-numeric:tabular-nums}}
.urgente .prazo b{{color:var(--wa)}}
.obj{{margin:0 0 4px;font-weight:500}}.meta{{margin:0 0 8px;color:var(--mut);font-size:14px}}
.rod{{display:flex;flex-wrap:wrap;gap:6px;align-items:center}}
.tag{{font-size:12px;padding:1px 8px;border:1px solid var(--ln);border-radius:99px;color:var(--mut)}}
.links{{margin-left:auto;display:flex;gap:14px;font-size:14px}}a{{color:var(--ac)}}a:focus-visible,input:focus-visible,select:focus-visible{{outline:2px solid var(--ac);outline-offset:2px}}
.vazio,.aviso{{padding:14px;border:1px solid var(--ln);border-radius:6px;background:var(--sf)}}
.fim{{margin-top:28px;color:var(--mut);font-size:13px}}
@media(max-width:560px){{.item{{grid-template-columns:1fr;gap:6px}}.prazo b,.prazo small{{display:inline;margin-right:8px}}}}
</style></head><body><main>
<h1>Licitações abertas para {e(nome)}</h1>
<p class="sub">CNPJ {e(cnpj_fmt)}{(' · ' + e(ramo)) if ramo else ''}<br>Atualizado em {agora.strftime('%d/%m/%Y às %H:%M')} (Brasília) · fonte: PNCP</p>
{aviso}
<div class="barra"><input id="q" type="search" placeholder="Buscar no objeto, órgão ou cidade" aria-label="Buscar"><select id="uf" aria-label="Estado"><option value="">Todos os estados</option>{opts}</select></div>
<p class="cont" id="cont">{len(itens)} licitações de {total_lidas} abertas lidas</p>
{vazio}<ul id="lista">{''.join(linhas)}</ul>
<p class="fim">Dados públicos do PNCP, ordenados pelo prazo mais próximo. Prefeituras que ainda não publicam no PNCP não aparecem. Confira sempre o edital antes de participar.</p>
</main><script>
const q=document.getElementById('q'),uf=document.getElementById('uf'),cont=document.getElementById('cont'),its=[...document.querySelectorAll('.item')];
function n(s){{return s.normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').toLowerCase()}}
function f(){{const t=n(q.value),u=uf.value;let k=0;for(const i of its){{const ok=(!u||i.dataset.uf===u)&&(!t||i.dataset.q.includes(t));i.hidden=!ok;if(ok)k++}}cont.textContent=k+' licitações exibidas'}}
q.addEventListener('input',f);uf.addEventListener('change',f);
</script></body></html>"""


def main():
    cfg = json.loads((BASE / "config.json").read_text(encoding="utf-8"))
    cfg["cnpj"] = re.sub(r"\D", "", cfg["cnpj"])
    info = empresa(cfg["cnpj"])
    palavras = [norm(p) for p in cfg.get("palavras_chave", [])]
    if cfg.get("usar_cnae_automatico", True) and not palavras:
        palavras = palavras_do_cnae(info)
    print("palavras:", palavras, file=sys.stderr)
    compras = buscar_abertas(cfg["modalidades"], cfg["max_paginas_por_modalidade"])
    if not compras:
        print("erro: PNCP não retornou nada; mantendo a página anterior.", file=sys.stderr)
        sys.exit(1)
    itens = filtrar(compras, cfg, palavras)
    out = BASE / "docs"
    out.mkdir(exist_ok=True)
    (out / "index.html").write_text(render(itens, info, cfg, palavras, len(compras)), encoding="utf-8")
    (out / "dados.json").write_text(json.dumps([i["c"] for i in itens], ensure_ascii=False), encoding="utf-8")
    print(f"ok: {len(itens)} de {len(compras)}", file=sys.stderr)


if __name__ == "__main__":
    main()
