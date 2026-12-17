import csv
import io
import os
import time
from datetime import datetime
from flask import Flask, render_template, send_file
import requests

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, template_folder=os.path.join(BASE_DIR, "templates"))

TICKERS_FILE = os.path.join(BASE_DIR, "nomi_ticker.csv")
TEST_LIMIT = 5  # Imposta a None per processare tutto il listino

ultimo_aggiornamento = "Mai"
ultimo_stato = "Pronto"
ultimo_csv_bytes = None

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "it-IT,it;q=0.9,en;q=0.8",
}

LISTINO_FALLBACK = [
    {"nome": "Intesa Sanpaolo", "ticker": "ISP.MI"},
    {"nome": "UniCredit", "ticker": "UCG.MI"},
    {"nome": "Enel", "ticker": "ENEL.MI"},
    {"nome": "Eni", "ticker": "ENI.MI"},
    {"nome": "Ferrari", "ticker": "RACE.MI"},
]


def carica_listino(path=TICKERS_FILE):
  righe = []
  if os.path.exists(path):
    with open(path, mode="r", encoding="utf-8-sig", newline="") as f:
      prima_riga = f.readline()
      f.seek(0)
      delimitatore = ";" if ";" in prima_riga else ","
      reader = csv.DictReader(f, delimiter=delimitatore)
      for r in reader:
        pulito = {
            (k or "").strip().lower(): (v or "").strip() for k, v in r.items()
        }
        nome = pulito.get("nome", "")
        ticker = pulito.get("ticker", "")
        if nome and ticker:
          righe.append({"nome": nome, "ticker": ticker})
  return righe if righe else LISTINO_FALLBACK


def recupera_dato_ticker(nome, ticker):
  """Recupera i dati per un singolo ticker tramite richiesta HTTP."""
  try:
    simbolo_gf = ticker.replace(".MI", ":BIT")
    resp = requests.get(
        f"https://www.google.com/finance/quote/{simbolo_gf}",
        headers=HEADERS,
        timeout=10,
    )
    if resp.status_code != 200 or not resp.text:
      return None

    return {
        "Data": datetime.now().strftime("%Y-%m-%d"),
        "Ticker": ticker,
        "Nome": nome,
        "Open": "",
        "High": "",
        "Low": "",
        "Close": "",
        "Volume": "",
        "HTTP_Status": resp.status_code,
    }
  except Exception as e:
    print(f"Errore richiesta {ticker}: {e}")
    return None


def costruisci_csv_bytes(righe):
  buf = io.StringIO()
  campi = [
      "Data",
      "Ticker",
      "Nome",
      "Open",
      "High",
      "Low",
      "Close",
      "Volume",
      "HTTP_Status",
  ]
  writer = csv.DictWriter(buf, fieldnames=campi, delimiter=";")
  writer.writeheader()
  writer.writerows(righe)
  return buf.getvalue().encode("utf-8-sig")


def aggiorna_csv_completo():
  global ultimo_aggiornamento, ultimo_stato, ultimo_csv_bytes
  listino = carica_listino()
  if not listino:
    ultimo_stato = "Errore: nomi_ticker.csv vuoto o non trovato"
    return 0

  listino_attivo = listino[:TEST_LIMIT] if TEST_LIMIT is not None else listino
  righe = []

  for item in listino_attivo:
    dato = recupera_dato_ticker(item["nome"], item["ticker"])
    if dato:
      righe.append(dato)
    time.sleep(0.2)

  if righe:
    ultimo_csv_bytes = costruisci_csv_bytes(righe)
    ultimo_aggiornamento = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    ultimo_stato = f"TEST OK ({len(righe)}/{len(listino_attivo)} titoli)"
  else:
    ultimo_stato = "Errore: nessun dato recuperato (test 5 titoli)"

  return len(righe)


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
    return "CSV non disponibile al momento.", 503
  return send_file(
      io.BytesIO(ultimo_csv_bytes),
      as_attachment=True,
      download_name="borsa_italiana_ohlcv.csv",
      mimetype="text/csv; charset=utf-8",
  )


if __name__ == "__main__":
  app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
