# lambda_function.py
import os, json, uuid, datetime
import boto3
from boto3.dynamodb.conditions import Key

DDB = boto3.resource("dynamodb").Table(os.getenv("TABLE_NAME", "datapath-vinculacion_fondo-investments"))

def _close(intent_name, text):
    # Lex V2 Close response
    return {
        "sessionState": {
            "dialogAction": {"type": "Close"},
            "intent": {"name": intent_name, "state": "Fulfilled"},
        },
        "messages": [{"contentType": "PlainText", "content": text}],
    }

def _get_slot(event, name):
    slots = event["sessionState"]["intent"].get("slots") or {}
    v = slots.get(name)
    return v and v.get("value", {}).get("interpretedValue")


def classify_risk(intent_name, event):
    slots = event["sessionState"]["intent"].get("slots", {})
    sess  = event["sessionState"].get("sessionAttributes", {})
    # ... calcula perfil = "conservador" | "moderado" | "agresivo"

    if event.get("invocationSource",{}) == "FulfillmentCodeHook":
        perfil = "moderado"
        sess["PerfilRiesgo"] = perfil

        return {
            "sessionState": {
                "sessionAttributes": sess,
                "dialogAction": {
                    "type": "Close"  # podría ser ElicitSlot, Delegate, etc.
                },
                "intent": {
                    "name": event["sessionState"]["intent"]["name"],
                    "state": "Fulfilled"
                }
            },
            "messages": [
                {
                    "contentType": "PlainText",
                    "content": f"Tu perfil de riesgo es {perfil}. Ahora escribe 'ver productos' para continuar. "
                }
            ]
        }
    else:
        return {
            "sessionState": {
                "dialogAction": {"type": "Delegate"},
                "intent": {
                    "name": intent_name,
                    "state": "InProgress",
                    "slots": slots
                },
                "sessionAttributes": sess
            }
        }
  
   

def confirm_investment(intent_name, event):
    return _close(intent_name, f"Excelente, has sido vinculado a nuestro producto: ???.")

def ofertar_productos(intent_name, event):

    print( f">>> Evento ofertar_productos: {event}")

    sess = event.get("sessionState", {}).get("sessionAttributes", {}) or {}
    intent = event["sessionState"]["intent"]
    slots = intent.get("slots", {})

    #si termino su cumplimiento
    if event.get("invocationSource",{}) == "FulfillmentCodeHook":
         # Recupera (o crea) el diccionario de sessionAttributes
        session_attrs = event.get("sessionState", {}).get("sessionAttributes", {}) or {}
        session_attrs["Producto"] = _get_slot(event, "Producto")
        return {
            "sessionState": {
                "sessionAttributes": session_attrs,
                "dialogAction": {
                    "type": "Close"  # podría ser ElicitSlot, Delegate, etc.
                },
                "intent": {
                    "name": event["sessionState"]["intent"]["name"],
                    "state": "Fulfilled",
                    "slots": slots
                }
            },
            "messages": [
                {
                    "contentType": "PlainText",
                    "content": f"Producto almacenado con exito, escribe 'ingresar datos' para continuar"
                }
            ]
        }



    # Si el slot PerfilRiesgo está vacío...
    if not slots.get("PerfilRiesgo") or not slots["PerfilRiesgo"].get("value"):
        perfil_guardado = sess.get("PerfilRiesgo")
        if perfil_guardado:
            # Prefija el slot con el valor del sessionAttribute
            slots["PerfilRiesgo"] = {
                "value": {"originalValue": perfil_guardado, "interpretedValue": perfil_guardado}
            }


             # Continua flujo normal si ya tienes el PerfilRiesgo

            ofertas_por_perfil = {
                "conservador": [
                    ("CDT", "CDT"),
                    ("Caja de Ahorro Juvenil", "CajaAhorroJuvenil")
                ],
                "moderado": [
                    ("Fondo Nivel Superior", "FondoNivelSuperior"),
                    ("CDT", "CDT")
                ],
                "agresivo": [
                    ("Fondo Nivel Superior", "FondoNivelSuperior")
                ]
            }
            botones = [{"text": t, "value": v} for t, v in ofertas_por_perfil.get(perfil_guardado, [("CDT","CDT")])]

            return {
                "sessionState": {
                    "sessionAttributes": sess,
                    "intent": { "name": intent["name"], "state": "InProgress", "slots": slots },
                    "dialogAction": { "type": "ElicitSlot", "slotToElicit": "Producto" }
                },
                "messages": [
                    {
                        "contentType": "PlainText",
                        "content": f"Según tu perfil {perfil_guardado}, estas son tus opciones. Elige una:"
                    },
                    {
                        "contentType": "ImageResponseCard",
                        "imageResponseCard": {
                            "title": "Productos disponibles",
                            "subtitle": "Selecciona una opción",
                            "buttons": botones
                        }
                    }
                ]
            }


        else:
            # Redirige al intent ClasificarRiesgo
            return {
                "sessionState": {
                    "dialogAction": {"type": "ElicitIntent"},
                    "sessionAttributes": sess,
                    "intent": intent
                },
                "messages": [{
                    "contentType": "PlainText",
                    "content": "Necesito conocer tu perfil de riesgo antes de continuar. Vamos a evaluarlo."
                }]
            }

        
    # Continua flujo normal si ya tienes el PerfilRiesgo
    return {
        "sessionState": {
            "dialogAction": {"type": "Delegate"},
            "sessionAttributes": sess,
            "intent": intent
        }
    }

def create_investment(intent_name, event):

    print( f">>> Evento create_investment: {event}")


    # ... crea la vinculación

    appt_id = "A-" + uuid.uuid4().hex[:8].upper()

    Nombres = _get_slot(event, "Nombres")
    NumeroIdentificacion = _get_slot(event, "NumeroIdentificacion")
    Telefono = _get_slot(event, "Telefono")
    Email = _get_slot(event, "Email")

    session_attrs = event.get("sessionState", {}).get("sessionAttributes", {})
    PerfilRiesgo = session_attrs["PerfilRiesgo"] or ""
    
    Producto = session_attrs["Producto"] or ""
  
    

    # Escribir dos items: por SHOP y por CUSTOMER
    DDB.put_item(Item={
        "pk": appt_id, 
        "Nombres": Nombres,
        "NumeroIdentificacion": NumeroIdentificacion,
        "Telefono": Telefono,
        "Email": Email,
        "PerfilRiesgo": PerfilRiesgo,
        "Producto": Producto

    })

    msg = f"{Nombres} ha sido vinculado al producto {Producto} con el ID {appt_id}. Pronto redibirá un correo con los detalles de su vinculación. "
    return _close(intent_name, msg)

def lambda_handler(event, context):
    intent = event["sessionState"]["intent"]["name"]
  

    if intent == "ClasificarRiesgo":
        return classify_risk(intent, event)
    if intent == "ConfirmarVinculacion":
        return confirm_investment(intent, event)
    if intent == "OfertarProductos":
        return ofertar_productos(intent, event)
    if intent == "CapturarDatosPersonales":
        return create_investment(intent, event)

    return _close(intent, "Lo siento puedo darte información sobre nuestros productos y ayudarte a vincular al que tu quieras.")
