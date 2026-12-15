
import base64
import json
import os
import time
import requests


# ==========================================
# CONFIGURACIÓN
# ==========================================

EBAY_CLIENT_ID = os.getenv("EBAY_CLIENT_ID")
EBAY_CLIENT_SECRET = os.getenv("EBAY_CLIENT_SECRET")

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

STATE_FILE = "state.json"

MAX_ITEMS_EN_ESTADO = 500
ITEMS_A_MOSTRAR_EN_LOG = 15


PRODUCTOS = [
    {
        "nombre": "Chromecast con Google TV 4K",
        "busqueda": "chromecast google tv 4k",

        "precio_min_usd": 50,
        "precio_max_usd": 85,

        "debe_contener": [
            "chromecast",
            "4k"
        ],

        "excluir": [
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

            "android",
            "onn",
            "itv",
            "infomir",
            "gd2",
            "verizon",
            "technicolor"
        ]
    },
PRODUCTOS = [
    {
        "nombre": "Chromecast con Google TV 4K",
        "busqueda": "chromecast google tv 4k",

        "precio_min_usd": 50,
        "precio_max_usd": 85,

        "debe_contener": [
            "chromecast",
            "4k"
        ],

        "excluir": [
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

            "android",
            "onn",
            "itv",
            "infomir",
            "gd2",
            "verizon",
            "technicolor"
       ]
    },

    {
        "nombre": "Kindle 6\" 16GB Negro (2024)",
        "busqueda": "kindle 11th gen 16gb 2024 black",

        "precio_min_usd": 40,
        "precio_max_usd": 100,

        "debe_contener": [
            "kindle",
            "16gb"
        ],

        "excluir": [
            "2022",
            "paperwhite",
            "oasis",
            "scribe",
            "colorsoft",
            "kids",

            "case",
            "cover",
            "sleeve",
            "protector",
            "charger",
            "adapter",

            "for parts",
            "parts only",
            "broken",
            "damaged",
            "not working",
            "box only",
            "empty box"
        ]
    }
  ]
]


# ==========================================
# ESTADO: PUBLICACIONES YA AVISADAS
# ==========================================

def load_state():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)


# ==========================================
# TELEGRAM
# ==========================================

def send_telegram(text):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        print("Faltan las credenciales de Telegram.")
        return False

    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"

    data = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": text
    }

    for intento in range(1, 4):
        try:
            response = requests.post(
                url,
                data=data,
                timeout=30
            )

            response.raise_for_status()

            print("Notificación enviada correctamente.")
            return True

        except requests.exceptions.RequestException as e:
            print(
                f"Error enviando Telegram "
                f"(intento {intento}/3): {e}"
            )

            if intento < 3:
                time.sleep(5)

    print("No se pudo enviar la notificación.")
    return False


# ==========================================
# AUTENTICACIÓN EBAY
# ==========================================

def get_token():
    if not EBAY_CLIENT_ID or not EBAY_CLIENT_SECRET:
        raise ValueError("Faltan las credenciales de eBay.")

    credentials = f"{EBAY_CLIENT_ID}:{EBAY_CLIENT_SECRET}"

    encoded_credentials = base64.b64encode(
        credentials.encode()
    ).decode()

    url = "https://api.ebay.com/identity/v1/oauth2/token"

    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Authorization": f"Basic {encoded_credentials}"
    }

    data = {
        "grant_type": "client_credentials",
        "scope": "https://api.ebay.com/oauth/api_scope"
    }

    response = requests.post(
        url,
        headers=headers,
        data=data,
        timeout=30
    )

    if not response.ok:
        print("Error obteniendo token:", response.text)

    response.raise_for_status()

    return response.json()["access_token"]


# ==========================================
# BÚSQUEDA EN EBAY
# ==========================================

def buscar(token, producto):
    url = (
        "https://api.ebay.com/buy/browse/v1/"
        "item_summary/search"
    )

    precio_min = producto["precio_min_usd"]
    precio_max = producto["precio_max_usd"]

    filtros = (
        f"price:[{precio_min}..{precio_max}],"
        "priceCurrency:USD,"
        "conditions:{NEW},"
        "buyingOptions:{FIXED_PRICE},"
        "deliveryCountry:US,"
        "itemLocationCountry:US"
    )

    headers = {
        "Authorization": f"Bearer {token}",
        "X-EBAY-C-MARKETPLACE-ID": "EBAY_US",
        "X-EBAY-C-ENDUSERCTX": "contextualLocation=country=US"
    }

    params = {
        "q": producto["busqueda"],
        "filter": filtros,
        "sort": "price",
        "limit": 50
    }

    response = requests.get(
        url,
        headers=headers,
        params=params,
        timeout=30
    )

    if not response.ok:
        print("Error buscando en eBay:", response.text)

    response.raise_for_status()

    return response.json().get("itemSummaries", [])


# ==========================================
# VALIDACIÓN DE TÍTULOS
# ==========================================

def titulo_valido(titulo, producto):
    titulo = titulo.lower()

    for palabra in producto["debe_contener"]:
        if palabra.lower() not in titulo:
            return False

    for palabra in producto["excluir"]:
        if palabra.lower() in titulo:
            return False

    return True


# ==========================================
# PROGRAMA PRINCIPAL
# ==========================================

def main():
    print("Iniciando chequeo de eBay...")

    state = load_state()

    avisados = state.get("avisados", [])

    token = get_token()

    total_encontrados = 0
    total_validos = 0
    total_nuevos = 0

    for producto in PRODUCTOS:
        print("\n--------------------------------")
        print("Producto:", producto["nombre"])
        print("--------------------------------")

        items = buscar(token, producto)

        total_encontrados += len(items)

        print("Publicaciones encontradas:", len(items))

        nuevos = []

        for item in items:
            titulo = item.get("title", "")
            item_id = item.get("itemId")

            precio_info = item.get("price", {})
            precio = precio_info.get("value", "N/A")
            moneda = precio_info.get("currency", "USD")

            valido = titulo_valido(titulo, producto)

            if valido:
                total_validos += 1

            if len(nuevos) < ITEMS_A_MOSTRAR_EN_LOG:
                estado = "OK" if valido else "NO"

                print(
                    f"[{estado}] {titulo} | "
                    f"{precio} {moneda}"
                )

            if not valido or not item_id:
                continue

            if item_id in avisados:
                continue

            nuevos.append(item)

        print("Publicaciones nuevas válidas:", len(nuevos))

        for item in nuevos:
            titulo = item.get("title", "")
            item_id = item.get("itemId")

            precio_info = item.get("price", {})
            precio = precio_info.get("value", "N/A")
            moneda = precio_info.get("currency", "USD")

            url = item.get("itemWebUrl", "")

            mensaje = (
                f"🔥 NUEVA PUBLICACIÓN\n\n"
                f"{producto['nombre']}\n\n"
                f"{titulo}\n\n"
                f"Precio: {precio} {moneda}\n\n"
                f"{url}"
            )

            enviado = send_telegram(mensaje)

            if enviado:
                avisados.append(item_id)
                total_nuevos += 1

        print("Chequeo terminado para:", producto["nombre"])

    # Conservar solamente los últimos 500 IDs
    avisados = avisados[-MAX_ITEMS_EN_ESTADO:]

    state["avisados"] = avisados

    save_state(state)

    print("\n================================")
    print("RESUMEN DEL CHEQUEO")
    print("================================")
    print("Publicaciones encontradas:", total_encontrados)
    print("Publicaciones válidas:", total_validos)
    print("Nuevas alertas enviadas:", total_nuevos)
    print("IDs guardados:", len(avisados))
    print("================================")


if __name__ == "__main__":
    main()
