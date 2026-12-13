"""
Radar do Crédito: busca os dados do Banco Central, calcula os indicadores
e pede a uma IA (Gemini) um boletim curto em português.

Roda sozinho no GitHub Actions (veja .github/workflows/atualizar.yml) e
grava o resultado em data/radar.json, que a página index.html lê.

Só usa a biblioteca padrão do Python: nada para instalar.

Variáveis de ambiente (opcionais):
  GEMINI_API_KEY   chave gratuita do Google AI Studio. Sem ela, o boletim
                   é montado por regras simples, sem IA.
  GEMINI_MODEL     modelo a usar (padrão: gemini-2.5-flash)
"""
import json
import os
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
SAIDA = RAIZ / "data" / "radar.json"
BRT = timezone(timedelta(hours=-3))

# Séries do SGS (Sistema Gerenciador de Séries Temporais) do Banco Central
SERIES = {
    "selic_meta":            {"codigo": 432,   "nome": "Selic meta", "unidade": "% ao ano", "dias": 400},
    "dolar_ptax":            {"codigo": 1,     "nome": "Dólar PTAX venda", "unidade": "R$", "dias": 180},
    "ipca_mensal":           {"codigo": 433,   "nome": "IPCA do mês", "unidade": "% no mês", "dias": 800},
    "juros_consignado":      {"codigo": 20747, "nome": "Juros do consignado (total)", "unidade": "% ao ano", "dias": 800},
    "juros_consignado_inss": {"codigo": 20746, "nome": "Juros do consignado INSS", "unidade": "% ao ano", "dias": 800},
    "juros_nao_consignado":  {"codigo": 20742, "nome": "Juros do crédito pessoal não consignado", "unidade": "% ao ano", "dias": 800},
}


def baixar_serie(codigo, dias):
    # a API limita o "ultimos/N" a 20 pontos; por isso peço um intervalo de datas
    hoje = datetime.now(BRT)
    inicio = (hoje - timedelta(days=dias)).strftime("%d/%m/%Y")
    url = (f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"
           f"?formato=json&dataInicial={inicio}&dataFinal={hoje.strftime('%d/%m/%Y')}")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (radar-credito)",
                                               "Accept": "application/json"})
    # a API do BC às vezes responde 502/503: tento 4 vezes, esperando mais a cada vez
    for tentativa in range(4):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                dados = json.load(r)
            break
        except Exception as erro:
            if tentativa == 3:
                raise
            print(f"série {codigo}: {erro}; nova tentativa em {10 * (tentativa + 1)}s")
            time.sleep(10 * (tentativa + 1))
    pontos = []
    for p in dados:
        dia, mes, ano = p["data"].split("/")
        pontos.append({"data": f"{ano}-{mes}-{dia}", "valor": float(p["valor"])})
    # a Selic meta vem com a data de vigência futura; fica só o que já começou
    hoje = datetime.now(BRT).strftime("%Y-%m-%d")
    return [p for p in pontos if p["data"] <= hoje] or pontos


def ipca_12m(pontos):
    """Acumula os 12 últimos meses: (1 + a) x (1 + b) x ... - 1."""
    fator = 1.0
    for p in pontos[-12:]:
        fator *= 1 + p["valor"] / 100
    return round((fator - 1) * 100, 2)


def indicadores(series):
    ult = {k: v[-1] for k, v in series.items()}
    ant_dolar = series["dolar_ptax"][-2]
    dolar_30d = next((p for p in reversed(series["dolar_ptax"])
                      if p["data"] <= (datetime.fromisoformat(ult["dolar_ptax"]["data"]) - timedelta(days=30)).strftime("%Y-%m-%d")),
                     series["dolar_ptax"][0])
    cons = series["juros_consignado"]
    i12 = ipca_12m(series["ipca_mensal"])
    return {
        "selic": ult["selic_meta"]["valor"],
        "ipca_12m": i12,
        "juro_real": round(((1 + ult["selic_meta"]["valor"] / 100) / (1 + i12 / 100) - 1) * 100, 2),
        "dolar": ult["dolar_ptax"]["valor"],
        "dolar_data": ult["dolar_ptax"]["data"],
        "dolar_var_dia_pct": round((ult["dolar_ptax"]["valor"] / ant_dolar["valor"] - 1) * 100, 2),
        "dolar_var_30d_pct": round((ult["dolar_ptax"]["valor"] / dolar_30d["valor"] - 1) * 100, 2),
        "consignado": cons[-1]["valor"],
        "consignado_mes": cons[-1]["data"],
        "consignado_var_12m_pp": round(cons[-1]["valor"] - cons[-13]["valor"], 2) if len(cons) >= 13 else None,
        "consignado_inss": series["juros_consignado_inss"][-1]["valor"],
        "nao_consignado": series["juros_nao_consignado"][-1]["valor"],
        "spread_consignado_selic_pp": round(cons[-1]["valor"] - ult["selic_meta"]["valor"], 2),
    }


def br(x, casas=2, sinal=False):
    """Número no formato brasileiro: 13,75 / +3,24."""
    texto = f"{x:+.{casas}f}" if sinal else f"{x:.{casas}f}"
    return texto.replace(".", ",")


def boletim_sem_ia(ind):
    var = ind["consignado_var_12m_pp"] or 0
    return (
        f"A Selic está em {br(ind['selic'])}% ao ano e a inflação de 12 meses em {br(ind['ipca_12m'])}%, "
        f"o que deixa o juro real perto de {br(ind['juro_real'])}%. "
        f"O consignado custa em média {br(ind['consignado'])}% ao ano, {br(abs(var))} ponto(s) "
        f"{'acima' if var > 0 else 'abaixo'} de um ano antes, contra {br(ind['nao_consignado'])}% do crédito pessoal sem consignação. "
        f"O dólar PTAX fechou em R$ {br(ind['dolar'], 4)}, {br(ind['dolar_var_30d_pct'], sinal=True)}% em 30 dias."
    )


def boletim_com_ia(ind):
    chave = os.getenv("GEMINI_API_KEY")
    if not chave:
        return None, "regras"
    modelo = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    prompt = (
        "Você é analista de crédito em um banco brasileiro. Com os indicadores abaixo, escreva um boletim "
        "em português do Brasil com no máximo 90 palavras, em 3 frases curtas: o cenário de juros, o que isso "
        "significa para quem toma consignado e um ponto de atenção. Use só os números fornecidos, sem inventar "
        "dados, sem recomendar investimento e sem markdown.\n\n" + json.dumps(ind, ensure_ascii=False)
    )
    corpo = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode()
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent",
        data=corpo, headers={"Content-Type": "application/json", "x-goog-api-key": chave})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            resp = json.load(r)
        texto = resp["candidates"][0]["content"]["parts"][0]["text"].strip()
        return texto, f"IA ({modelo})"
    except Exception as erro:  # sem IA, o radar continua funcionando
        print("Gemini indisponível, usando boletim por regras:", erro)
        return None, "regras"


def main():
    # se o BC estiver fora do ar, aproveito a última versão salva daquela série
    anterior = {}
    if SAIDA.exists():
        anterior = json.loads(SAIDA.read_text(encoding="utf-8")).get("series", {})
    series, falhas = {}, []
    for chave, s in SERIES.items():
        try:
            series[chave] = baixar_serie(s["codigo"], s["dias"])
        except Exception as erro:
            if chave not in anterior:
                raise
            print(f"{s['nome']}: API indisponível ({erro}); mantendo os dados anteriores")
            series[chave] = anterior[chave]["pontos"]
            falhas.append(chave)
        print(f"{s['nome']:<42} {len(series[chave]):>4} pontos, último {series[chave][-1]}")
    if len(falhas) == len(SERIES):
        print("Banco Central fora do ar em todas as séries: radar mantido como estava.")
        return
    ind = indicadores(series)
    texto, origem = boletim_com_ia(ind)
    if not texto:
        texto = boletim_sem_ia(ind)
    saida = {
        "atualizado_em": datetime.now(BRT).strftime("%Y-%m-%dT%H:%M"),
        "boletim": {"texto": texto, "origem": origem},
        "indicadores": ind,
        "series": {k: {"nome": SERIES[k]["nome"], "unidade": SERIES[k]["unidade"],
                       "codigo_sgs": SERIES[k]["codigo"], "pontos": v} for k, v in series.items()},
    }
    SAIDA.parent.mkdir(exist_ok=True)
    SAIDA.write_text(json.dumps(saida, ensure_ascii=False, indent=1), encoding="utf-8")
    print("boletim:", origem, "|", texto)


if __name__ == "__main__":
    main()
