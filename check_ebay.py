
import base64
import json
import os
import time
import requests

# -----------------------------------------------------------------
# CONFIGURACIÓN DE PRODUCTOS
# Precio de venta sin envío: USD 50 a USD 85.
# -----------------------------------------------------------------

PRODUCTOS = [
    {
        "nombre": "Chromecast con Google TV 4K",
        "busqueda": "chromecast google tv 4k",
        "precio_min_usd": 50,
        "precio_max_usd": 85,

        "debe_contener": [
            "chromecast",
            "4k",
        ],

        "excluir": [
            # Accesorios y repuestos
            "remote only",
            "remote control only",
            "replacement remote",
            "case for",
            "cover for",
            "silicone",
            "protective",
            "holder",
            "bracket",
            "wall mount",
            "for chromecast",
            "compatible",
            "for parts",
            "parts only",
            "broken",
            "damaged",
            "not working",
            "box only",
            "empty box",

            # Marcas y dispositivos no deseados
            "android",
            "onn",
            "itv",
            "infomir",
            "gd2",
            "verizon",
            "technicolor",
        ],
    },
]

STATE_FILE = "state.json"
MAX_ITEMS_EN_ESTADO = 500
ITEMS_A_MOSTRAR_EN_LOG = 15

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
        return False

    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"

    for intento in range(3):
        try:
            resp = requests.post(
                url,
                data={
                    "chat_id": TELEGRAM_CHAT_ID,
                    "text": text
                },
                timeout=30,
            )

            resp.raise_for_status()
            print("Mensaje enviado correctamente a Telegram.")
            return True

        except requests.exceptions.RequestException as error:
            print(
                f"Error enviando a Telegram "
                f"(intento {intento + 1}/3): {error}"
            )

            if intento < 2:
                time.sleep(5)

    print("No se pudo enviar el mensaje después de 3 intentos.")
    return False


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
        "price:[%s..%s],priceCurrency:USD,conditions:{NEW},"
        "buyingOptions:{FIXED_PRICE},deliveryCountry:US"
    ) % (
        producto["precio_min_usd"],
        producto["precio_max_usd"]
    )

    resp = requests.get(
        "https://api.ebay.com/buy/browse/v1/item_summary/search",
        headers={
            "Authorization": f"Bearer {token}",
            "X-EBAY-C-MARKETPLACE-ID": "EBAY_US",
            "X-EBAY-C-ENDUSERCTX": "contextualLocation=country%3DUS",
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


def titulo_valido(titulo, producto):
    t = titulo.lower()

    # Debe contener todos los términos obligatorios
    if not all(
        palabra in t
        for palabra in producto["debe_contener"]
    ):
        return False

    # Excluir accesorios, repuestos y marcas no deseadas
    if any(
        palabra in t
        for palabra in producto["excluir"]
    ):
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

        print(
            f"--- Primeros resultados de "
            f"'{producto['busqueda']}' ---"
        )

        for i, item in enumerate(items):
            titulo = item.get("title", "")
            precio = float(item["price"]["value"])
            ok = titulo_valido(titulo, producto)

            if i < ITEMS_A_MOSTRAR_EN_LOG:
                marca = "OK " if ok else "NO "
                print(f"{marca} US${precio:.2f} | {titulo[:90]}")

            if not ok:
                continue

            validos += 1
            item_id = item["itemId"]

            if item_id in avisados:
                continue

            nuevos += 1

            enviado = send_telegram(
                f"🛒 {producto['nombre']}\n\n"
                f"{titulo}\n"
                f"Precio: US${precio:.2f}\n\n"
                f"{item.get('itemWebUrl', '')}"
            )

            if enviado:
                avisados[item_id] = precio
            else:
                print(
                    f"Producto no marcado como avisado: {titulo}"
                )

        print(
            f"{producto['nombre']}: "
            f"resultados={len(items)} "
            f"validos={validos} "
            f"avisos_nuevos={nuevos}"
        )

    if len(avisados) > MAX_ITEMS_EN_ESTADO:
        avisados = dict(
            list(avisados.items())[-MAX_ITEMS_EN_ESTADO:]
        )

    state["avisados"] = avisados
    save_state(state)


if __name__ == "__main__":
    main()
