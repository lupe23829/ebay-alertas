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
            if precio > producto["precio_max_usd"]:
                continue

            validos += 1
            item_id = item["itemId"]
            if item_id in avisados:
                continue

            nuevos += 1
            send_telegram(
                f"🛒 {producto['nombre']}\n\n"
                f"{titulo}\n"
                f"Precio: US${precio:.2f}\n\n"
                f"{item.get('itemWebUrl', '')}"
            )
            avisados[item_id] = precio

        print(
            f"{producto['nombre']}: resultados={len(items)} "
            f"validos={validos} avisos_nuevos={nuevos}"
        )

    if len(avisados) > MAX_ITEMS_EN_ESTADO:
        avisados = dict(list(avisados.items())[-MAX_ITEMS_EN_ESTADO:])

    state["avisados"] = avisados
    save_state(state)
