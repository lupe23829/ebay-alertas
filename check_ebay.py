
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
# PARÁMETROS DE COSTOS Y GANANCIA
# ==========================================

DOLAR_ARS = 1650
COMISION_ML = 0.15
COSTO_FIJO_ML_ARS = 7300
ENVIO_USD_POR_KG = 50

TAX_EEUU = 0.07
TAX_INCLUYE_ENVIO = False
AVISAR_SIN_ENVIO = True


PRODUCTOS = [
    {
        "nombre": "Chromecast con Google TV 4K",
        "busqueda": "chromecast google tv 4k",

        "precio_min_usd": 50,
        "precio_max_usd": 95,

        "precio_max_total_usd": 95,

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
    },

    {
        "nombre": "DJI Mic Mini 2 TX + 1 Mobile RX USB-C",
        "busqueda": "dji mic mini wireless microphone 2 tx 1 mobile rx usb-c",

        "precio_min_usd": 15,
        "precio_max_usd": 40,

        "precio_max_total_usd": 40,

        "precio_venta_ars": 0,
        "peso_kg": 0,

        "debe_contener": [
            "dji",
            "mic mini"
        ],

        "excluir": [
            "1tx",
            "1 tx",
            "single",
            "lightning",
            "for dji",
            "windscreen",
            "wind screen",
            "windshield",
            "windproof",
            "wind muff",
            "windmuff",
            "dead cat",
            "deadcat",
            "furry",
            "fur ",
            "foam",
            "sponge",
            "case for",
            "cover for",
            "carrying case",
            "storage",
            "pouch",
            "bag",
            "silicone",
            "protective",
            "skin",
            "sticker",
            "clip",
            "magnet",
            "mount",
            "holder",
            "stand",
            "tripod",
            "cage",
            "adapter",
            "cable",
            "extension",
            "lavalier",
            "replacement",
            "receiver only",
            "transmitter only",
            "rx only",
            "tx only",
            "case only",
            "compatible",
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
# CÁLCULOS
# ==========================================

def fmt_ars(valor):
    signo = "-" if valor < 0 else ""
    return f"{signo}${abs(valor):,.0f}".replace(",", ".")


def costo_envio_ebay(item):
    """Envío de la publicación (USD). None si eBay no lo informa."""

    costos = []

    for opcion in item.get("shippingOptions") or []:
        costo = opcion.get("shippingCost") or {}

        if costo.get("currency", "USD") != "USD":
            continue

        try:
            costos.append(float(costo["value"]))
        except (KeyError, TypeError, ValueError):
            continue

    return min(costos) if costos else None


def total_ebay_usd(precio, envio):
    """Producto + envío + tax de EEUU."""

    envio = envio or 0

    if TAX_INCLUYE_ENVIO:
        return (precio + envio) * (1 + TAX_EEUU)

    return precio * (1 + TAX_EEUU) + envio


def calcular_ganancia_usd(producto, precio_ebay_usd):
    """
    (venta - 15% - 7300 - costo x 1,07 x dólar - peso x 50 x dólar) / dólar
    """

    venta = producto["precio_venta_ars"]
    peso = producto.get("peso_kg", 0)

    costo_ars = precio_ebay_usd * (1 + TAX_EEUU) * DOLAR_ARS
    envio_ars = peso * ENVIO_USD_POR_KG * DOLAR_ARS

    neto_ars = (
        venta * (1 - COMISION_ML)
        - COSTO_FIJO_ML_ARS
        - costo_ars
        - envio_ars
    )

    return neto_ars / DOLAR_ARS


def armar_texto_ganancia(producto, precio_ebay_usd):

    venta = producto["precio_venta_ars"]
    ganancia_usd = calcular_ganancia_usd(producto, precio_ebay_usd)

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
        "buyingOptions:{FIXED_PRICE|BEST_OFFER},"
        "deliveryCountry:US,"
        "itemLocationCountry:US"
    )

    headers = {
        "Authorization": f"Bearer {token}",
        "X-EBAY-C-MARKETPLACE-ID": "EBAY_US",
        "X-EBAY-C-ENDUSERCTX": "contextualLocation=country=US"
    }

    resultados = []
    limite_por_pagina = 50
    max_resultados = 200

    for offset in range(0, max_resultados, limite_por_pagina):

        params = {
            "q": producto["busqueda"],
            "filter": filtros,
            "sort": "price",
            "limit": limite_por_pagina,
            "offset": offset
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

        pagina = response.json().get("itemSummaries", [])
        resultados.extend(pagina)

        print(
            f"Página de eBay: {offset // limite_por_pagina + 1} "
            f"| resultados acumulados: {len(resultados)}"
        )

        if len(pagina) < limite_por_pagina:
            break

    return resultados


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
        limite_total = producto.get("precio_max_total_usd")

        for item in items:

            titulo = item.get("title", "")
            item_id = item.get("itemId")

            precio_info = item.get("price", {})
            precio = precio_info.get("value", "N/A")
            moneda = precio_info.get("currency", "USD")

            try:
                precio_num = float(precio)
            except (TypeError, ValueError):
                precio_num = None

            envio = costo_envio_ebay(item)
            total = None

            # Identificar modalidad de compra.
            opciones_compra = set(item.get("buyingOptions") or [])

            acepta_ofertas = "BEST_OFFER" in opciones_compra

            # Excluir publicaciones que sean subastas.
            formato_compra_valido = (
                "AUCTION" not in opciones_compra
                and bool(
                    {"FIXED_PRICE", "BEST_OFFER"} & opciones_compra
                )
            )

            valido = (
                titulo_valido(titulo, producto)
                and formato_compra_valido
            )

            # Mantener el mismo tope total para ambas modalidades.
            if valido and limite_total:

                if precio_num is None:
                    valido = False

                elif envio is None and not AVISAR_SIN_ENVIO:
                    valido = False

                else:
                    total = total_ebay_usd(precio_num, envio)

                    if total > limite_total:
                        valido = False

            if valido:
                total_validos += 1

            if mostrados < ITEMS_A_MOSTRAR_EN_LOG:

                estado = "OK" if valido else "NO"

                envio_log = (
                    f"{envio:.2f}" if envio is not None else "?"
                )

                total_log = (
                    f" | total: {total:.2f}"
                    if total is not None else ""
                )

                print(
                    f"[{estado}] {titulo} | "
                    f"{precio} {moneda} | envío: {envio_log}{total_log}"
                )

                mostrados += 1

            if not valido or not item_id:
                continue

            if item_id in avisados:
                continue

            nuevos.append({
                "item": item,
                "precio": precio_num,
                "envio": envio,
                "total": total,
                "acepta_ofertas": acepta_ofertas
            })

        print("Publicaciones nuevas válidas:", len(nuevos))

        for nuevo in nuevos:

            item = nuevo["item"]
            precio_num = nuevo["precio"]
            envio = nuevo["envio"]
            total = nuevo["total"]
            acepta_ofertas = nuevo["acepta_ofertas"]

            titulo = item.get("title", "")
            item_id = item.get("itemId")
            url = item.get("itemWebUrl", "")

            if precio_num is not None:
                precio_txt = f"US${precio_num:.2f}"
            else:
                precio_txt = "N/A"

            tipo_publicacion = (
                "ACEPTA OFERTAS"
                if acepta_ofertas
                else "PRECIO FIJO"
            )

            mensaje = (
                f"🛒 {producto['nombre']}\n"
                f"Modalidad: {tipo_publicacion}\n\n"
                f"{titulo}\n"
                f"Precio: {precio_txt}"
            )

            # Mostrar envío y total cuando corresponda.
            if limite_total and total is not None:

                if envio is not None:

                    mensaje += (
                        f"\nEnvío: US${envio:.2f}"
                        f"\nTotal con envío y tax: US${total:.2f}"
                    )

                else:

                    mensaje += (
                        f"\nEnvío: a confirmar"
                        f"\nTotal con tax (sin envío): US${total:.2f}"
                    )

            if (
                precio_num is not None
                and producto.get("precio_venta_ars", 0) > 0
            ):
                mensaje += armar_texto_ganancia(
                    producto,
                    precio_num
                )

            mensaje += f"\n\n{url}"

            enviado = send_telegram(mensaje)

            if enviado:
                avisados.append(item_id)
                total_nuevos += 1

        print("Chequeo terminado para:", producto["nombre"])

    # Conservar solamente los últimos 500 IDs.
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
