import csv
import os
from datetime import datetime
from flask import Flask, render_template, send_file
import yfinance as yf
import pandas as pd

app = Flask(__name__)

TICKERS_FILE = "nomi_ticker.csv"
CSV_OUTPUT = "dati_borsa_italia.csv"
BATCH_SIZE = 50
ultimo_aggiornamento = "Mai"


def carica_listino(path=TICKERS_FILE):
  righe = []
  with open(path, mode="r", encoding="utf-8-sig", newline="") as f:
    reader = csv.DictReader(f, delimiter=";")
    for r in reader:
      nome = (r.get("Nome") or "").strip()
      ticker = (r.get("Ticker") or "").strip()
      if nome and ticker:
        righe.append({"nome": nome, "ticker": ticker})
  return righe


def scarica_batch(sublist):
  codici = [x["ticker"] for x in sublist]
  nomi_map = {x["ticker"]: x["nome"] for x in sublist}
  risultati = []

  dati = yf.download(
      tickers=codici,
      period="5d",
      interval="1d",
      group_by="ticker",
      threads=True,
      progress=False,
  )

  for simbolo in codici:
    try:
      if len(codici) == 1:
        df = dati.dropna(how="all")
      else:
        df = dati[simbolo].dropna(how="all")

      if df is not None and not df.empty:
        ultima = df.iloc[-1]
        data_rif = pd.to_datetime(ultima.name).strftime("%Y-%m-%d")
        risultati.append({
            "Data": data_rif,
            "Ticker": simbolo,
            "Nome": nomi_map.get(simbolo, simbolo),
            "Open": round(float(ultima["Open"]), 4),
            "High": round(float(ultima["High"]), 4),
            "Low": round(float(ultima["Low"]), 4),
            "Close": round(float(ultima["Close"]), 4),
            "Volume": (
                int(ultima["Volume"]) if pd.notna(ultima["Volume"]) else 0
            ),
        })
    except Exception as e:
      print(f"Errore su {simbolo}: {e}")

  return risultati


def aggiorna_csv_completo():
  global ultimo_aggiornamento
  listino = carica_listino()
  tutte_le_righe = []

  for i in range(0, len(listino), BATCH_SIZE):
    blocco = listino[i : i + BATCH_SIZE]
    tutte_le_righe.extend(scarica_batch(blocco))

  if tutte_le_righe:
    df_out = pd.DataFrame(tutte_le_righe)
    df_out.to_csv(CSV_OUTPUT, index=False, sep=";", encoding="utf-8-sig")
    ultimo_aggiornamento = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    print(f"[{ultimo_aggiornamento}] Salvate {len(tutte_le_righe)} righe.")
  return len(tutte_le_righe)


@app.route("/")
def index():
  listino = carica_listino()
  return render_template(
      "index.html",
      numero_titoli=len(listino),
      aggiornamento=ultimo_aggiornamento,
      csv_pronto=os.path.exists(CSV_OUTPUT),
  )


@app.route("/aggiorna")
def aggiorna():
  aggiorna_csv_completo()
  listino = carica_listino()
  return render_template(
      "index.html",
      numero_titoli=len(listino),
      aggiornamento=ultimo_aggiornamento,
      csv_pronto=os.path.exists(CSV_OUTPUT),
  )


@app.route("/download")
def download():
  if not os.path.exists(CSV_OUTPUT):
    aggiorna_csv_completo()
  return send_file(
      CSV_OUTPUT,
      as_attachment=True,
      download_name="borsa_italiana_ohlcv.csv",
      mimetype="text/csv; charset=utf-8",
  )


if __name__ == "__main__":
  app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))