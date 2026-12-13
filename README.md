# Radar do Crédito

**[Abrir o radar](https://ofabiosilvaa.github.io/radar-credito/)**

Painel de juros do consignado, Selic, inflação e dólar que **se atualiza sozinho**. Um robô no GitHub Actions busca os dados no Banco Central de hora em hora, calcula os indicadores e pede a uma IA (Gemini) um boletim curto do dia. O dólar comercial na página é atualizado ao vivo, a cada 30 segundos. Tudo gratuito, sem servidor.

![Radar do Crédito](docs/radar.png)

## Como funciona

```
GitHub Actions (de hora em hora, dias úteis)
   └─► scripts/atualizar.py
         ├─ busca 6 séries na API do Banco Central (SGS)
         ├─ calcula Selic, IPCA 12 meses, juro real, spread do consignado, variação do dólar
         ├─ manda só os indicadores para o Gemini escrever o boletim
         └─ grava data/radar.json e faz commit
GitHub Pages
   └─► index.html lê data/radar.json e desenha a página
Navegador
   └─► consulta o dólar comercial ao vivo a cada 30 segundos
```

| Indicador | Série SGS | Frequência |
|---|---|---|
| Selic meta | 432 | diária |
| Dólar PTAX venda | 1 | diária |
| IPCA do mês | 433 | mensal |
| Juros do consignado total | 20747 | mensal |
| Juros do consignado INSS | 20746 | mensal |
| Juros do crédito pessoal não consignado | 20742 | mensal |

## Decisões

- **GitHub Actions em vez de servidor:** agendamento gratuito em repositório público, sem nada para manter ligado.
- **JSON no repositório em vez de banco de dados:** são poucos kilobytes por dia; o histórico de commits já guarda cada versão.
- **A IA só recebe números já calculados:** ela escreve o texto, mas não calcula nem busca dados. Assim o boletim não inventa valores. O prompt também proíbe recomendação de investimento.
- **Funciona sem IA:** se a chave não existir ou a API falhar, o script monta o boletim por regras e o radar continua no ar.
- **Só biblioteca padrão do Python:** nenhuma dependência para instalar no robô.

## Como ligar a IA

1. Crie uma chave gratuita no [Google AI Studio](https://aistudio.google.com/apikey).
2. No repositório, vá em **Settings > Secrets and variables > Actions > New repository secret**, com o nome `GEMINI_API_KEY` e a chave como valor.
3. Em **Actions > Atualizar radar > Run workflow**, rode uma vez para ver o boletim com IA.

## Rodar no seu computador

```bash
python scripts/atualizar.py            # sem IA
GEMINI_API_KEY=sua_chave python scripts/atualizar.py   # com IA
python -m http.server                  # e abra http://localhost:8000
```

## Fonte dos dados

Banco Central do Brasil, Sistema Gerenciador de Séries Temporais (SGS). Dólar ao vivo: AwesomeAPI. O boletim é gerado automaticamente e não é recomendação de investimento.

---

Feito por **Fábio Silva** · [LinkedIn](https://www.linkedin.com/in/f%C3%A1bio-andre-silva/) · [Portfólio](https://fabio-silva-portfolio.vercel.app)
