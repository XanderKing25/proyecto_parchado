import heapq
import random
import os
from flask import Flask, request
from twilio.twiml.messaging_response import MessagingResponse
from twilio.rest import Client
from flask_socketio import SocketIO

app = Flask(__name__)
socketio = SocketIO(app, cors_allowed_origins="*")

# --- CREDENCIALES DEL SISTEMA ---
# INSTRUCCIÓN CRÍTICA: Reemplace estos valores con los de su consola de Twilio
TWILIO_ACCOUNT_SID = os.environ.get(
    "TWILIO_ACCOUNT_SID", "AC_REEMPLACE_ESTO_CON_SU_SID_REAL"
)
TWILIO_AUTH_TOKEN = os.environ.get(
    "TWILIO_AUTH_TOKEN", "REEMPLACE_ESTO_CON_SU_TOKEN_REAL"
)
TWILIO_PHONE_NUMBER = os.environ.get("TWILIO_PHONE_NUMBER", "whatsapp:+14155238886")

# URL base de su túnel actual (solo para logs o futuros webhooks)
NGROK_URL = os.environ.get("NGROK_URL", "https://TU_URL_NGROK_AQUI.ngrok-free.app")
twilio_client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)

# --- BASE DE DATOS VISUAL (GITHUB RAW) ---
CARTAS_URLS = {
    "king_of_hearts2": "https://raw.githubusercontent.com/XanderKing25/proyecto_parchado/main/img/Playing%20Cards/Playing%20Cards/PNG-cards-1.3/king_of_hearts2.png",
    "queen_of_diamonds2": "https://raw.githubusercontent.com/XanderKing25/proyecto_parchado/main/img/Playing%20Cards/Playing%20Cards/PNG-cards-1.3/queen_of_diamonds2.png",
    "ace_of_spades2": "https://raw.githubusercontent.com/XanderKing25/proyecto_parchado/main/img/Playing%20Cards/Playing%20Cards/PNG-cards-1.3/ace_of_spades2.png",
    "ace_of_hearts": "https://raw.githubusercontent.com/XanderKing25/proyecto_parchado/main/img/Playing%20Cards/Playing%20Cards/PNG-cards-1.3/ace_of_hearts.png",
    "ace_of_diamonds": "https://raw.githubusercontent.com/XanderKing25/proyecto_parchado/main/img/Playing%20Cards/Playing%20Cards/PNG-cards-1.3/ace_of_diamonds.png",
    "ace_of_clubs": "https://raw.githubusercontent.com/XanderKing25/proyecto_parchado/main/img/Playing%20Cards/Playing%20Cards/PNG-cards-1.3/ace_of_clubs.png",
    "red_joker": "https://raw.githubusercontent.com/XanderKing25/proyecto_parchado/main/img/Playing%20Cards/Playing%20Cards/PNG-cards-1.3/red_joker.png",
    "black_joker": "https://raw.githubusercontent.com/XanderKing25/proyecto_parchado/main/img/Playing%20Cards/Playing%20Cards/PNG-cards-1.3/black_joker.png",
}

IDENTIDADES_POSIBLES = list(CARTAS_URLS.keys())

# --- BASE DE DATOS EN MEMORIA ---
jugadores = {}
salas = {}


# --- FUNCIONES DE SOPORTE ---
def notificar_privado(numero, mensaje, url_imagen=None):
    """Transmisión cifrada a terminales. Con redundancia anticaídas."""
    try:
        if url_imagen:
            try:
                twilio_client.messages.create(
                    body=mensaje,
                    from_=TWILIO_PHONE_NUMBER,
                    to=numero,
                    media_url=[url_imagen],
                )
            except Exception as e:
                print(f"Falla visual interceptada: {e}")
                twilio_client.messages.create(
                    body=mensaje
                    + f"\n\n[Fallo visual de red. Enlace crudo: {url_imagen}]",
                    from_=TWILIO_PHONE_NUMBER,
                    to=numero,
                )
        else:
            twilio_client.messages.create(
                body=mensaje, from_=TWILIO_PHONE_NUMBER, to=numero
            )
    except Exception as e:
        print(f"Falla crítica de transmisión a {numero}: {e}")


def avanzar_turno(nombre_sala):
    """Desplaza el marcador de acción en la lista circular."""
    sala = salas[nombre_sala]
    sala["turnos_jugados"] += 1

    if sala["turnos_jugados"] >= len(sala["lista_circular"]):
        sala["estado"] = "ESPERA_VEREDICTO"
        return "Rueda completada. La economía se congela. Esperando reto físico y comando !finalizar del Anfitrión."
    else:
        sala["puntero_turno"] = (sala["puntero_turno"] + 1) % len(
            sala["lista_circular"]
        )
        nuevo_turno = sala["lista_circular"][sala["puntero_turno"]]
        jugadores[nuevo_turno]["ha_atacado"] = False

        socketio.start_background_task(
            notificar_privado,
            nuevo_turno,
            f"⚠️ ES TU TURNO ⚠️\nSuerte Confidencial: {jugadores[nuevo_turno]['suerte']}\nIdentidad: {jugadores[nuevo_turno]['identidad']}\nAcción requerida.",
        )
        return f"Turno transferido a Sujeto: {jugadores[nuevo_turno]['nombre']}."


def aislar_top_3(nombre_sala):
    """Genera el Top 3 Fantasma."""
    sala = salas[nombre_sala]
    saldos = [jugadores[n]["suerte"] for n in sala["lista_circular"]]
    return heapq.nlargest(3, saldos)


# --- NÚCLEO WEBHOOK (TWILIO) ---
@app.route("/bot", methods=["POST"])
def bot():
    mensaje_entrante = request.values.get("Body", "").lower().strip()
    remitente = request.values.get("From", "")
    respuesta = MessagingResponse()
    msg = respuesta.message()

    partes = mensaje_entrante.split(" ", 1)
    comando = partes[0]
    argumentos = partes[1].split(" ") if len(partes) > 1 else []
    arg_completo = partes[1] if len(partes) > 1 else ""

    # 1. ACCESO Y LOBBY
    if comando == "!unirme":
        if not arg_completo:
            msg.body("❌ Uso: !unirme [Nombre]")
        elif remitente not in jugadores:
            jugadores[remitente] = {
                "nombre": arg_completo,
                "suerte": 100,
                "identidad": None,
                "estado_vital": "Activo",
                "ha_atacado": False,
                "sala": None,
            }
            msg.body(f"Sujeto {arg_completo} registrado en la base de datos.")
        else:
            msg.body("Su terminal ya posee una firma vital activa.")

    elif remitente not in jugadores:
        msg.body("Acceso denegado. Requiere inscripción: !unirme [Nombre].")

    elif comando == "!crearsala":
        if jugadores[remitente]["sala"] is not None:
            msg.body(
                "❌ Infracción. Su firma vital ya está vinculada a una sala activa."
            )
        elif arg_completo and arg_completo not in salas:
            salas[arg_completo] = {
                "lista_circular": [],
                "puntero_turno": 0,
                "turnos_jugados": 0,
                "pozo_acumulado": 0,
                "apuesta_maxima": 0,
                "estado": "LOBBY",
                "candidato": None,
                "votantes": {},
                "duelo_activo": None,
            }
            jugadores[remitente]["sala"] = arg_completo
            salas[arg_completo]["lista_circular"].append(remitente)
            msg.body(
                f"Sala '{arg_completo}' inicializada.\nAsignación automática: T-0 (Anfitrión).\nComando de ingreso para terceros: !unirsala {arg_completo}"
            )
        else:
            msg.body("Fallo de inicialización. Identificador de sala no disponible.")

    elif comando == "!unirsala":
        if jugadores[remitente]["sala"] is not None:
            msg.body("❌ Infracción. Usted ya ocupa un asiento en otra sala.")
        elif arg_completo in salas:
            jugadores[remitente]["sala"] = arg_completo
            salas[arg_completo]["lista_circular"].append(remitente)
            pos = len(salas[arg_completo]["lista_circular"]) - 1
            msg.body(f"Inyección exitosa. Posición asignada en la rueda: T-{pos}.")
        else:
            msg.body("Sala inexistente.")

    # 2. INICIO Y REPARTO
    elif comando == "!repartir":
        mi_sala = jugadores[remitente]["sala"]
        if mi_sala and salas[mi_sala]["estado"] == "LOBBY":
            sala = salas[mi_sala]
            sala["estado"] = "APUESTAS"

            if len(sala["lista_circular"]) == 2:
                roles = ["red_joker", "black_joker"]
            else:
                roles = IDENTIDADES_POSIBLES[:]
            random.shuffle(roles)

            for j in sala["lista_circular"]:
                jugadores[j]["suerte"] = 1000
                jugadores[j]["identidad"] = roles.pop() if roles else "default"

                ident_nombre = jugadores[j]["identidad"]
                url_img = CARTAS_URLS[
                    ident_nombre
                ]  # Extracción directa desde GitHub Raw
                texto_carta = f"🃏 IDENTIDAD ASIGNADA 🃏\nSuerte inicial: 1000\nVariable: {ident_nombre}.\nProteja su pantalla."

                if j == remitente:
                    # Inyección Síncrona Directa para el Anfitrión
                    texto_host = f"Niebla de Guerra desplegada.\n\n{texto_carta}\n\n⚠️ ES TU TURNO (T-0) ⚠️\nOpciones de riesgo: !apostar [monto], !igualar, !retirarse"
                    msg.body(texto_host)
                    msg.media(url_img)
                else:
                    # Transmisión paralela a los demás sujetos
                    socketio.start_background_task(
                        notificar_privado, j, texto_carta, url_img
                    )

        else:
            msg.body(
                "Comando denegado. La mesa no está preparada o no se encuentra en LOBBY."
            )

    # 3. MOTOR ECONÓMICO (APUESTAS)
    elif comando in ["!apostar", "!igualar", "!retirarse"]:
        mi_sala = jugadores[remitente]["sala"]
        if not mi_sala:
            return str(respuesta)
        sala = salas[mi_sala]

        if sala["estado"] != "APUESTAS":
            msg.body("Operación económica bloqueada en el estado actual.")
            return str(respuesta)

        turno_actual = sala["lista_circular"][sala["puntero_turno"]]
        if remitente != turno_actual:
            msg.body("Infracción de secuencia. Silencio en la sala.")
            return str(respuesta)

        if comando == "!retirarse":
            multa = int(jugadores[remitente]["suerte"] * 0.5)
            jugadores[remitente]["suerte"] -= multa
            jugadores[remitente]["estado_vital"] = "Retirado"
            status = avanzar_turno(mi_sala)
            msg.body(
                f"Cobardía registrada. Multa del 50% aplicada (-{multa} suerte).\n{status}"
            )

        else:
            monto = 0
            if comando == "!apostar":
                try:
                    monto = int(argumentos[0])
                except:
                    msg.body("Sintaxis requerida: !apostar [cantidad]")
                    return str(respuesta)

                if monto < sala["apuesta_maxima"]:
                    msg.body(
                        f"Apuesta denegada. La apuesta actual es de {sala['apuesta_maxima']}. Debes usar !igualar o !retirarse."
                    )
                    return str(respuesta)
            else:  # !igualar
                monto = sala["apuesta_maxima"]

            if monto > jugadores[remitente]["suerte"]:
                monto = jugadores[remitente]["suerte"]
                jugadores[remitente]["estado_vital"] = "Muerte_Subita"
                socketio.start_background_task(
                    notificar_privado,
                    remitente,
                    "Has entrado en Muerte Súbita. Suerte drenada por completo, pero te mantienes en la ronda.",
                )

            jugadores[remitente]["suerte"] -= monto
            sala["pozo_acumulado"] += monto
            if monto > sala["apuesta_maxima"]:
                sala["apuesta_maxima"] = monto

            jugadores[remitente]["ha_atacado"] = True
            status = avanzar_turno(mi_sala)
            msg.body(f"Transacción confirmada. Pozo encriptado.\n{status}")

    # 4. SISTEMA DE COMBATE (DUELO Y CONTRAATAQUE)
    elif comando == "!duelo":
        mi_sala = jugadores[remitente]["sala"]
        if not mi_sala:
            return str(respuesta)
        sala = salas[mi_sala]

        # RESTRICCIÓN DE POBLACIÓN
        if len(sala["lista_circular"]) <= 2:
            msg.body(
                "Protocolo ofensivo bloqueado. En escenarios 1vs1 el robo de identidad está deshabilitado. Solo la asfixia económica decidirá al ganador."
            )
        elif remitente != sala["lista_circular"][sala["puntero_turno"]]:
            msg.body("Acción ofensiva denegada. Espere su turno.")
        elif jugadores[remitente]["ha_atacado"]:
            msg.body("Munición agotada para este ciclo.")
        elif len(argumentos) < 2:
            msg.body("Sintaxis: !duelo [nombre_objetivo] [nombre_carta]")
        # ... (el resto del bloque !duelo continúa igual a partir del else)
        else:
            obj_nom = argumentos[0]
            carta_adiv = argumentos[1]
            obj_id = next(
                (
                    n
                    for n in sala["lista_circular"]
                    if jugadores[n]["nombre"].lower() == obj_nom
                ),
                None,
            )

            if not obj_id:
                msg.body("Objetivo no detectado en el radar.")
            elif "joker" in carta_adiv:
                jugadores[remitente]["ha_atacado"] = True
                sala["estado"] = "CONTRAATAQUE"
                sala["duelo_activo"] = {"retador": remitente, "defensor": obj_id}
                msg.body(
                    f"⚠️ ERROR SISTÉMICO. Entidad JOKER inmune. Ataque anulado.\nSujeto {jugadores[obj_id]['nombre']}, envíe !contraataque [carta] para ejecutar represalia."
                )
            elif jugadores[obj_id]["identidad"].lower() == carta_adiv:
                robo = int(jugadores[obj_id]["suerte"] * 0.5)
                jugadores[obj_id]["suerte"] -= robo
                jugadores[remitente]["suerte"] += robo
                jugadores[remitente]["ha_atacado"] = True
                msg.body(
                    f"💀 EXTRACCIÓN EXITOSA. {robo} de suerte transferidos de {obj_nom}."
                )
            else:
                jugadores[remitente]["ha_atacado"] = True
                sala["estado"] = "CONTRAATAQUE"
                sala["duelo_activo"] = {"retador": remitente, "defensor": obj_id}
                msg.body(
                    f"Fallo balístico. Objetivo {obj_nom} autorizado para ejecución inversa.\nEnvíe !contraataque [carta]."
                )

    elif comando == "!contraataque":
        mi_sala = jugadores[remitente]["sala"]
        sala = salas[mi_sala]

        if (
            sala["estado"] != "CONTRAATAQUE"
            or remitente != sala["duelo_activo"]["defensor"]
        ):
            msg.body("Acción denegada por el sistema.")
        else:
            retador = sala["duelo_activo"]["retador"]
            carta_adiv = arg_completo

            if (
                "joker" in carta_adiv
                or jugadores[retador]["identidad"].lower() != carta_adiv
            ):
                msg.body(
                    "Contraataque fallido. Ambos sujetos sobreviven al enfrentamiento."
                )
            else:
                robo = int(jugadores[retador]["suerte"] * 0.5)
                jugadores[retador]["suerte"] -= robo
                jugadores[remitente]["suerte"] += robo
                msg.body(
                    f"💥 REPRESALIA LETAL CONFIRMADA. {robo} de suerte arrebatados al retador original."
                )

            sala["estado"] = "APUESTAS"
            sala["duelo_activo"] = None

    # 5. TRIBUNAL DE PURGA
    elif comando == "!acusar":
        mi_sala = jugadores[remitente]["sala"]
        if not mi_sala:
            return str(respuesta)
        sala = salas[mi_sala]

        # RESTRICCIÓN DE POBLACIÓN (1vs1)
        if len(sala["lista_circular"]) <= 2:
            msg.body(
                "Tribunal denegado. La purga requiere un mínimo de 3 firmas vitales para formar quórum. En un 1vs1, no hay jurado posible."
            )
        else:
            obj_id = next(
                (
                    n
                    for n in sala["lista_circular"]
                    if jugadores[n]["nombre"].lower() == arg_completo
                ),
                None,
            )

            if obj_id:
                sala["estado"] = "JUICIO"
                sala["candidato"] = obj_id
                sala["votantes"] = {}
                msg.body(
                    f"⚖️ TRIBUNAL CONVOCADO contra {jugadores[obj_id]['nombre']}.\nLa mesa debe dictar sentencia obligatoria: !votar si / !votar no."
                )
            else:
                msg.body("Objetivo no detectado en el radar de la sala.")

    elif (
        comando == "!votar"
        and salas[jugadores[remitente]["sala"]]["estado"] == "JUICIO"
    ):
        mi_sala = jugadores[remitente]["sala"]
        sala = salas[mi_sala]
        sala["votantes"][remitente] = arg_completo

        faltan = len(sala["lista_circular"]) - len(sala["votantes"])
        if faltan > 0:
            msg.body(f"Voto registrado. Faltan {faltan} firmas para proceder.")
        else:
            votos_si = sum(1 for v in sala["votantes"].values() if v == "si")
            acusado = sala["candidato"]

            if votos_si <= len(sala["lista_circular"]) / 2:
                msg.body(
                    "Quórum insuficiente. Tribunal disuelto sin derramamiento de suerte."
                )
            else:
                if "joker" in jugadores[acusado]["identidad"]:
                    robo = int(jugadores[acusado]["suerte"] * 0.5)
                    jugadores[acusado]["suerte"] -= robo

                    viejas_cartas = [
                        jugadores[j]["identidad"] for j in sala["lista_circular"]
                    ]
                    disponibles = [
                        c for c in IDENTIDADES_POSIBLES if c not in viejas_cartas
                    ]
                    jugadores[acusado]["identidad"] = (
                        random.choice(disponibles) if disponibles else "default"
                    )

                    regulares = [
                        j
                        for j in sala["lista_circular"]
                        if "joker" not in jugadores[j]["identidad"]
                    ]
                    if regulares:
                        nuevo_parasito = random.choice(regulares)
                        jugadores[nuevo_parasito]["identidad"] = "black_joker"
                        socketio.start_background_task(
                            notificar_privado,
                            nuevo_parasito,
                            "🦠 HAS SIDO INFECTADO. Eres el nuevo Joker.",
                        )

                    msg.body(
                        f"🔥 PARÁSITO EXPUESTO. Se extirpó el 50% de su suerte. El Joker se ha reasignado en las sombras."
                    )
                else:
                    msg.body(
                        "⚠️ ERROR DE PURGA. Inocente condenado.\nImpuesto del 10% aplicado a todos los sujetos que votaron a favor."
                    )
                    for v_id, voto in sala["votantes"].items():
                        if voto == "si":
                            jugadores[v_id]["suerte"] -= int(
                                jugadores[v_id]["suerte"] * 0.1
                            )

            # Restauramos la economía una vez dictada la sentencia
            sala["estado"] = "APUESTAS"
            sala["votantes"] = {}
            sala["candidato"] = None

    # 6. CIERRE Y VEREDICTO DE SOMBRAS
    elif comando == "!finalizar":
        mi_sala = jugadores[remitente]["sala"]
        salas[mi_sala]["estado"] = "VEREDICTO"
        salas[mi_sala]["votantes"] = {}
        msg.body(
            "Fase de reto físico concluida. Todos los terminales deben reportar: !ganador [Nombre]."
        )

    elif (
        comando == "!ganador"
        and salas[jugadores[remitente]["sala"]]["estado"] == "VEREDICTO"
    ):
        mi_sala = jugadores[remitente]["sala"]
        sala = salas[mi_sala]
        sala["votantes"][remitente] = arg_completo

        if len(sala["votantes"]) >= len(sala["lista_circular"]):
            jokers = [
                j
                for j in sala["lista_circular"]
                if "joker" in jugadores[j]["identidad"]
            ]
            votos_joker = [sala["votantes"].get(j) for j in jokers]

            if (
                len(votos_joker) == 2
                and votos_joker[0] == votos_joker[1]
                and votos_joker[0] is not None
            ):
                ganador_nom = votos_joker[0]
                ganador_id = next(
                    (
                        n
                        for n in sala["lista_circular"]
                        if jugadores[n]["nombre"].lower() == ganador_nom
                    ),
                    None,
                )

                pozo = sala["pozo_acumulado"]

                # Si solo hay 2 jugadores (1vs1), no hay impuesto para Jokers porque todos son Jokers.
                # El ganador se lleva todo el pozo intacto.
                if len(sala["lista_circular"]) <= 2:
                    impuesto = 0
                    neto = pozo
                    if ganador_id:
                        jugadores[ganador_id]["suerte"] += neto
                        msg.body(
                            f"✅ CONSENSO ALCANZADO (1vs1). {ganador_nom} demuestra superioridad y se lleva el pozo de {pozo}. Ronda terminada."
                        )
                else:
                    impuesto = int(pozo * 0.20)
                    neto = pozo - impuesto

                    if ganador_id:
                        jugadores[ganador_id]["suerte"] += neto
                    for j in jokers:
                        jugadores[j]["suerte"] += int(impuesto / len(jokers))

                    msg.body(
                        f"✅ CONSENSO ALCANZADO. {ganador_nom} recibe el pozo. Parásitos alimentados. Ronda terminada."
                    )
            else:
                for j in jokers:
                    jugadores[j]["suerte"] = 0
                msg.body(
                    "❌ DISIDENCIA DETECTADA. Mediación fallida. El pozo se evapora y los Jokers caen a CERO ABSOLUTO."
                )

            # Reset de mesa para siguiente ciclo
            sala["pozo_acumulado"] = 0
            sala["turnos_jugados"] = 0
            sala["apuesta_maxima"] = 0
            sala["estado"] = "LOBBY"

            # --- PROTOCOLO DE EXTERMINIO (Garbage Collector) ---
            eliminados = []
            sobrevivientes = []

            for j in sala["lista_circular"]:
                if jugadores[j]["suerte"] <= 0:
                    jugadores[j]["estado_vital"] = "Eliminado"
                    jugadores[j]["sala"] = None  # Se le expulsa físicamente de la mesa
                    eliminados.append(j)
                else:
                    sobrevivientes.append(j)

            # Actualizamos la mesa solo con los que siguen vivos
            sala["lista_circular"] = sobrevivientes

            # 1. Notificar a los cadáveres
            for e in eliminados:
                socketio.start_background_task(
                    notificar_privado,
                    e,
                    "💀 PROTOCOLO DE EXTERMINIO EJECUTADO.\nSignos vitales (Suerte): 0.\nHas sido purgado del sistema y expulsado de la sala permanentemente.",
                )

            # 2. Notificar a los sobrevivientes sobre las bajas
            if eliminados and sobrevivientes:
                for s in sobrevivientes:
                    socketio.start_background_task(
                        notificar_privado,
                        s,
                        f"⚠️ REPORTE DE BAJAS: {len(eliminados)} sujeto(s) han perdido toda su suerte y fueron erradicados de la mesa.",
                    )

    # 7. UTILERÍA
    elif comando in ["!salas", "!mesas"]:
        if not salas:
            msg.body(
                "📡 Radar vacío. No hay salas operativas en el servidor.\nInicie una con: !crearsala [Nombre]"
            )
        else:
            listado = "📋 DIRECTORIO DE SALAS 📋\n\n"
            for nombre, datos in salas.items():
                cantidad = len(datos["lista_circular"])
                estado = datos["estado"]

                # Indicador visual según el estado
                if estado == "LOBBY":
                    listado += f"🟢 {nombre} | Sujetos: {cantidad} | {estado}\n"
                else:
                    listado += (
                        f"🔴 {nombre} | Sujetos: {cantidad} | {estado} (Cerrada)\n"
                    )

            listado += "\nPara entrar: !unirsala [Nombre]"
            msg.body(listado)

    elif comando == "!jugadores":
        mi_sala = jugadores[remitente]["sala"]
        if not mi_sala:
            msg.body("No te encuentras en ninguna sala.")
        else:
            sala = salas[mi_sala]
            nombres = [jugadores[j]["nombre"] for j in sala["lista_circular"]]
            msg.body(
                f"Sujetos en la sala '{mi_sala}':\n"
                + "\n".join(f"- {n}" for n in nombres)
            )

    elif comando == "!mispuntos":
        msg.body(f"Suerte confidencial: {jugadores[remitente]['suerte']} unidades.")

    elif comando == "!top":
        top = aislar_top_3(jugadores[remitente]["sala"])
        msg.body(
            f"Top 3 Fantasma:\n1. {top[0] if len(top) > 0 else 0}\n2. {top[1] if len(top) > 1 else 0}\n3. {top[2] if len(top) > 2 else 0}"
        )

    # 8. MÓDULO DE ASISTENCIA (MENÚ)
    elif comando in ["!ayuda", "!menu"]:
        menu_supervivencia = (
            "⚙️ PROTOCOLO: SUERTE CIEGA ⚙️\n\n"
            "[SISTEMA BASE]\n"
            "• !unirme [Nombre] -> Registrar firma vital.\n"
            "• !crearsala [Nombre] -> Inicializar mesa.\n"
            "• !unirsala [Nombre] -> Ocupar asiento.\n"
            "• !salas -> Ver salas.\n"
            "• !jugadores -> Ver sujetos en la sala.\n\n"
            "[ECONOMÍA DE GUERRA]\n"
            "• !apostar [Cifra] -> Arriesgar suerte.\n"
            "• !igualar -> Pagar cuota máxima.\n"
            "• !retirarse -> Huir (Multa 50% de suerte).\n"
            "• !mispuntos -> Consultar saldo secreto.\n"
            "• !top -> Ver Top 3 anónimo.\n\n"
            "[EXTRACCIÓN Y PURGA]\n"
            "• !duelo [Nombre] [Carta] -> Intentar robar 50%.\n"
            "• !contraataque [Carta] -> Represalia.\n"
            "• !acusar [Nombre] -> Convocar tribunal.\n"
            "• !votar [si/no] -> Emitir sentencia.\n\n"
            "[CONTROL DE ANFITRIÓN]\n"
            "• !repartir -> Iniciar ronda y asignar cartas.\n"
            "• !finalizar -> Cerrar apuestas (Ir a Veredicto).\n"
            "• !ganador [Nombre] -> Resolución de Jokers."
        )
        msg.body(menu_supervivencia)

    # 9. FALLBACK (COMANDO INVÁLIDO)
    else:
        msg.body(
            "Sintaxis no reconocida por el sistema. Ingrese !ayuda para leer el manual de supervivencia."
        )

    return str(respuesta)


if __name__ == "__main__":
    socketio.run(app, port=5000, debug=True)
