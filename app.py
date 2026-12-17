import csv
import io
import os
from datetime import datetime
from flask import Flask, render_template, send_file
import pandas as pd
import yfinance as yf

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, template_folder=os.path.join(BASE_DIR, "templates"))

TICKERS_FILE = os.path.join(BASE_DIR, "nomi_ticker.csv")
BATCH_SIZE = 25

ultimo_aggiornamento = "Mai"
ultimo_stato = "Pronto"
ultimo_csv_bytes = None


def carica_listino(path=TICKERS_FILE):
  righe = []
  if not os.path.exists(path):
    return righe
  with open(path, mode="r", encoding="utf-8-sig", newline="") as f:
    reader = csv.DictReader(f, delimiter=";")
    for r in reader:
      nome = (r.get("Nome") or "").strip()
      ticker = (r.get("Ticker") or "").strip()
      if nome and ticker:
        righe.append({"nome": nome, "ticker": ticker})
  return righe


def _estrai_df_ticker(dati, simbolo, num_ticker):
  if dati is None or dati.empty:
    return None
  if num_ticker == 1:
    return dati.dropna(how="all")
  if isinstance(dati.columns, pd.MultiIndex):
    lvl0 = dati.columns.get_level_values(0)
    lvl1 = dati.columns.get_level_values(1)
    if simbolo in lvl0:
      return dati[simbolo].dropna(how="all")
    if simbolo in lvl1:
      return dati.xs(simbolo, axis=1, level=1).dropna(how="all")
    return None
  if simbolo in dati.columns:
    return dati[simbolo].dropna(how="all")
  return None


def _valore_float(serie_o_val, col):
  val = serie_o_val[col]
  if isinstance(val, pd.Series):
    val = val.iloc[0]
  return 0.0 if pd.isna(val) else round(float(val), 4)


def _valore_int(serie_o_val, col):
  val = serie_o_val[col]
  if isinstance(val, pd.Series):
    val = val.iloc[0]
  return 0 if pd.isna(val) else int(float(val))


def scarica_batch(sublist):
  codici = [x["ticker"] for x in sublist]
  nomi_map = {x["ticker"]: x["nome"] for x in sublist}
  risultati = []

  try:
    dati = yf.download(
        tickers=codici,
        period="5d",
        interval="1d",
        group_by="ticker",
        threads=False,
        progress=False,
    )
  except Exception as e:
    print(f"Errore yf.download: {e}")
    return risultati

  for simbolo in codici:
    try:
      df = _estrai_df_ticker(dati, simbolo, len(codici))
      if df is not None and not df.empty:
        ultima = df.iloc[-1]
        data_rif = pd.to_datetime(ultima.name).strftime("%Y-%m-%d")
        risultati.append({
            "Data": data_rif,
            "Ticker": simbolo,
            "Nome": nomi_map.get(simbolo, simbolo),
            "Open": _valore_float(ultima, "Open"),
            "High": _valore_float(ultima, "High"),
            "Low": _valore_float(ultima, "Low"),
            "Close": _valore_float(ultima, "Close"),
            "Volume": _valore_int(ultima, "Volume"),
        })
    except Exception as e:
      print(f"Salto {simbolo}: {e}")

  return risultati


def costruisci_csv_bytes(righe):
  buf_testo = io.StringIO()
  df_out = pd.DataFrame(righe)
  df_out.to_csv(buf_testo, index=False, sep=";")
  return buf_testo.getvalue().encode("utf-8-sig")


def aggiorna_csv_completo():
  global ultimo_aggiornamento, ultimo_stato, ultimo_csv_bytes
  listino = carica_listino()
  if not listino:
    ultimo_stato = "Errore: nomi_ticker.csv vuoto o non trovato"
    return 0

  tutte_le_righe = []
  for i in range(0, len(listino), BATCH_SIZE):
    blocco = listino[i : i + BATCH_SIZE]
    tutte_le_righe.extend(scarica_batch(blocco))

  if tutte_le_righe:
    ultimo_csv_bytes = costruisci_csv_bytes(tutte_le_righe)
    ultimo_aggiornamento = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    ultimo_stato = f"OK ({len(tutte_le_righe)}/{len(listino)} titoli)"
  else:
    ultimo_stato = "Nessun dato scaricato da Yahoo Finance"

  return len(tutte_le_righe)


@app.route("/")
def index():
  listino = carica_listino()
  return render_template(
      "index.html",
      numero_titoli=len(listino),
      aggiornamento=ultimo_aggiornamento,
      stato=ultimo_stato,
      csv_pronto=ultimo_csv_bytes is not None,
  )


@app.route("/aggiorna")
def aggiorna():
  aggiorna_csv_completo()
  listino = carica_listino()
  return render_template(
      "index.html",
      numero_titoli=len(listino),
      aggiornamento=ultimo_aggiornamento,
      stato=ultimo_stato,
      csv_pronto=ultimo_csv_bytes is not None,
  )


@app.route("/download")
def download():
  if ultimo_csv_bytes is None:
    aggiorna_csv_completo()

  if ultimo_csv_bytes is None:
    return (
        "Impossibile generare il CSV al momento: nessun dato ricevuto.",
        503,
    )

  return send_file(
      io.BytesIO(ultimo_csv_bytes),
      as_attachment=True,
      download_name="borsa_italiana_ohlcv.csv",
      mimetype="text/csv; charset=utf-8",
  )


if __name__ == "__main__":
  app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
  LISTINO_FALLBACK = [
    {"nome": "Intesa Sanpaolo", "ticker": "ISP.MI"},
    {"nome": "UniCredit", "ticker": "UCG.MI"},
    {"nome": "Enel", "ticker": "ENEL.MI"},
    {"nome": "Eni", "ticker": "ENI.MI"},
    {"nome": "Ferrari", "ticker": "RACE.MI"},
    {"nome": "Assicurazioni Generali", "ticker": "G.MI"},
    {"nome": "Leonardo", "ticker": "LDO.MI"},
    {"nome": "Prysmian", "ticker": "PRY.MI"},
    {"nome": "Stellantis", "ticker": "STLAM.MI"},
    {"nome": "STMicroelectronics", "ticker": "STMMI.MI"},
]


def carica_listino(path=TICKERS_FILE):
  righe = []
  if os.path.exists(path):
    with open(path, mode="r", encoding="utf-8-sig", newline="") as f:
      # Gestisce automaticamente ';' oppure ',' come separatore
      prima_riga = f.readline()
      f.seek(0)
      delimitatore = ";" if ";" in prima_riga else ","
      reader = csv.DictReader(f, delimiter=delimitatore)
      for r in reader:
        # Normalizza i nomi colonna (es. 'nome' / 'Nome', 'ticker' / 'Ticker')
        pulito = {
            (k or "").strip().lower(): (v or "").strip() for k, v in r.items()
        }
        nome = pulito.get("nome", "")
        ticker = pulito.get("ticker", "")
        if nome and ticker:
          righe.append({"nome": nome, "ticker": ticker})

  if righe:
    return righe

  print("Attenzione: nomi_ticker.csv non trovato o vuoto, uso LISTINO_FALLBACK.")
  return LISTINO_FALLBACK
