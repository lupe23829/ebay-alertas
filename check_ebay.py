import base64
import json
import os
import requests

# -----------------------------------------------------------------
# CONFIGURACIÓN: agregá acá los productos que quieras vigilar.
# precio_max_usd = tope del TOTAL (producto + envío a Argentina)
# -----------------------------------------------------------------
PRODUCTOS = [
    {
        "nombre": "Chromecast con Google TV 4K",
        "busqueda": "chromecast google tv 4k",
        "precio_max_usd": 85,
        "debe_contener": ["chromecast", "4k"],
        "excluir": [
            "remote", "control", "case", "cover", "funda", "stand",
            "mount", "cable", "adapter", "box only", "for parts",
            "parts", "broken", "damaged", "read description",
        ],
    },
]

STATE_FILE = "state.json"
MAX_ITEMS_EN_ESTADO = 500

EBAY_CLIENT_ID = os.environ.get("EBAY_CLIENT_ID")
EBAY_CLIENT_SECRET = os.environ.get("EBAY_CLIENT_SECRET")
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")


def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def send_telegram(text):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        print("Faltan secrets de Telegram")
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    resp = requests.post(
        url,
        data={"chat_id": TELEGRAM_CHAT_ID, "text": text},
        timeout=20,
    )
    if not resp.ok:
        print("Error enviando a Telegram:", resp.status_code, resp.text)


def get_token():
    cred = base64.b64encode(
        f"{EBAY_CLIENT_ID}:{EBAY_CLIENT_SECRET}".encode()
    ).decode()
    resp = requests.post(
        "https://api.ebay.com/identity/v1/oauth2/token",
        headers={
            "Authorization": f"Basic {cred}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        data={
            "grant_type": "client_credentials",
            "scope": "https://api.ebay.com/oauth/api_scope",
        },
        timeout=30,
    )
    if not resp.ok:
        print("Error pidiendo token a eBay:", resp.status_code, resp.text)
        resp.raise_for_status()
    return resp.json()["access_token"]


def buscar(token, producto):
    filtro = (
        "price:[..%s],priceCurrency:USD,conditions:{NEW},"
        "buyingOptions:{FIXED_PRICE},deliveryCountry:AR"
    ) % producto["precio_max_usd"]
    resp = requests.get(
        "https://api.ebay.com/buy/browse/v1/item_summary/search",
        headers={
            "Authorization": f"Bearer {token}",
            "X-EBAY-C-MARKETPLACE-ID": "EBAY_US",
            "X-EBAY-C-ENDUSERCTX": "contextualLocation=country%3DAR",
        },
        params={
            "q": producto["busqueda"],
            "filter": filtro,
            "sort": "price",
            "limit": "50",
        },
        timeout=30,
    )
    if not resp.ok:
        print("Error en la búsqueda:", resp.status_code, resp.text)
        resp.raise_for_status()
    return resp.json().get("itemSummaries", [])


def costo_envio(item):
    costos = []
    for opcion in item.get("shippingOptions") or []:
        c = opcion.get("shippingCost")
        if c and c.get("currency") == "USD":
            costos.append(float(c["value"]))
    return min(costos) if costos else None


def titulo_valido(titulo, producto):
    t = titulo.lower()
    if not all(p in t for p in producto["debe_contener"]):
        return False
    if any(x in t for x in producto["excluir"]):
        return False
    return True


def main():
    state = load_state()
    avisados = state.get("avisados", {})
    token = get_token()

    for producto in PRODUCTOS:
        items = buscar(token, producto)
        validos = 0
        nuevos = 0

        for item in items:
            titulo = item.get("title", "")
            if not titulo_valido(titulo, producto):
                continue

            precio = float(item["price"]["value"])
            envio = costo_envio(item)
            total = precio + (envio or 0)
            if total > producto["precio_max_usd"]:
                continue

            validos += 1
            item_id = item["itemId"]
            if item_id in avisados:
                continue

            nuevos += 1
            if envio is None:
                detalle = f"US${precio:.2f} + envío a confirmar"
            else:
                detalle = f"US${precio:.2f} + envío US${envio:.2f} = US${total:.2f}"

            send_telegram(
                f"🛒 {producto['nombre']}\n\n"
                f"{titulo}\n"
                f"{detalle}\n\n"
                f"{item.get('itemWebUrl', '')}"
            )
            avisados[item_id] = total

        print(
            f"{producto['nombre']}: resultados={len(items)} "
            f"validos={validos} avisos_nuevos={nuevos}"
        )

    # Limitamos el tamaño del estado
    if len(avisados) > MAX_ITEMS_EN_ESTADO:
        avisados = dict(list(avisados.items())[-MAX_ITEMS_EN_ESTADO:])

    state["avisados"] = avisados
    save_state(state)


if __name__ == "__main__":
    main()
