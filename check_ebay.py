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


# ==========================================
# PARÁMETROS PARA CALCULAR LA GANANCIA
# (actualizá DOLAR_ARS cuando cambie)
# ==========================================

DOLAR_ARS = 1655              # dólar oficial (venta)
COMISION_ML = 0.15            # 15% de comisión
IVA_SOBRE_COMISION = 0.21     # 21% sobre la comisión
COSTO_FIJO_ML_ARS = 7300      # costo fijo por venta
ENVIO_USD_POR_KG = 50         # envío desde EEUU


PRODUCTOS = [
    {
        "nombre": "Chromecast con Google TV 4K",
        "busqueda": "chromecast google tv 4k",

        "precio_min_usd": 50,
        "precio_max_usd": 85,

        # Con 0 no se calcula la ganancia en el mensaje.
        # Cuando quieras activarlo, poné tus números reales.
        "precio_venta_ars": 0,
        "peso_kg": 0,

        "debe_contener": [
            "chromecast",
            "4k"
        ],

        "excluir": [
            "ultra",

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
        "precio_max_usd": 80,

        "precio_venta_ars": 328000,
        "peso_kg": 0.2,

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


# ==========================================
# CÁLCULO DE GANANCIA
# ==========================================

def fmt_ars(valor):
    signo = "-" if valor < 0 else ""
    return f"{signo}${abs(valor):,.0f}".replace(",", ".")


def armar_texto_ganancia(producto, precio_ebay_usd):
    venta = producto["precio_venta_ars"]

    comision = venta * COMISION_ML
    iva_comision = comision * IVA_SOBRE_COMISION
    neto_ml = venta - comision - iva_comision - COSTO_FIJO_ML_ARS

    envio_usd = producto.get("peso_kg", 0) * ENVIO_USD_POR_KG
    costo_usd = precio_ebay_usd + envio_usd
    costo_ars = costo_usd * DOLAR_ARS

    ganancia_ars = neto_ml - costo_ars
    ganancia_usd = ganancia_ars / DOLAR_ARS

    return (
        f"\n\nPrecio de venta: {fmt_ars(venta)}\n"
        f"Ganancia: US${ganancia_usd:.2f}"
    )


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
        mostrados = 0

        for item in items:
            titulo = item.get("title", "")
            item_id = item.get("itemId")

            precio_info = item.get("price", {})
            precio = precio_info.get("value", "N/A")
            moneda = precio_info.get("currency", "USD")

            valido = titulo_valido(titulo, producto)

            if valido:
                total_validos += 1

            if mostrados < ITEMS_A_MOSTRAR_EN_LOG:
                estado = "OK" if valido else "NO"

                print(
                    f"[{estado}] {titulo} | "
                    f"{precio} {moneda}"
                )

                mostrados += 1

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

            try:
                precio_num = float(precio)
                precio_txt = f"US${precio_num:.2f}"
            except (TypeError, ValueError):
                precio_num = None
                precio_txt = f"{precio} {moneda}"

            mensaje = (
                f"🛒 {producto['nombre']}\n\n"
                f"{titulo}\n"
                f"Precio: {precio_txt}"
            )

            if precio_num is not None and producto.get("precio_venta_ars", 0) > 0:
                mensaje += armar_texto_ganancia(producto, precio_num)

            mensaje += f"\n\n{url}"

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
