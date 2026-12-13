# R-PLACEMENT

Un asistente personal que aprende a escribir y decidir como tú, para responder tus mensajes cuando estás ocupado.

**Versión 0.1, WhatsApp por "compartir y copiar".** Compartes un mensaje desde WhatsApp con la app, el agente propone la respuesta con tu estilo y tú la copias y la envías. No se conecta a tu cuenta de WhatsApp, así que tu número no corre riesgo de bloqueo. Nada se envía sin ti.

El diseño completo está en el documento de diseño del proyecto ("Diseño v1: agente que responde como el usuario").

## Qué hace la v0.1

- **Importa tus chats exportados de WhatsApp** (.txt) y arma pares *mensaje recibido → tu respuesta real*.
- **Mide tu huella de estilo**: largo de tus mensajes, mayúsculas, puntos finales, ¿ y ¡, emojis, risas, palabras propias, tuteo o usted y tiempo de respuesta, en general y por contacto.
- **Redacta 3 versiones** con Claude, usando tu huella, tus reglas y tus respuestas reales a mensajes parecidos.
- **Elige la más tuya** con un juez que mide la distancia entre cada versión y tu huella.
- **Lista roja** (dinero, salud, discusiones y temas personales): en esos casos solo propone un acuse neutro y te avisa.
- **Aprende de tus correcciones**: lo que envías se suma a tus ejemplos, y puede proponerte reglas nuevas a partir de tus cambios para que las confirmes.
- **Entrevista de criterio**: 48 preguntas en tres bloques (tu forma de ser y tus límites, situaciones concretas y tu voz con cada persona). Con tus respuestas genera un perfil de criterio y reglas que tú corriges y confirmas. Las situaciones respondidas también sirven de ejemplo al redactar.
- **Audios predeterminados**: grabas notas de voz con tu propia voz ("estoy manejando, te llamo al llegar") y les pones palabras que las activan. Cuando llega un mensaje que calza, la app te sugiere el audio para descargarlo o compartirlo a WhatsApp. Nunca sugiere audios en temas de la lista roja. Grabar desde la app funciona en el computador (`localhost`) o con HTTPS; en el celular por wifi local puedes subir un audio ya grabado.
- **Mide la aprobación por contacto**: qué porcentaje de borradores envías sin cambios.

## Modo sin API

Sin credencial de Claude, la app funciona igual en **modo sin API**: al pegar un mensaje te muestra lo que tú mismo respondiste antes a los mensajes más parecidos, para que copies o adaptes. La entrevista, la importación de chats, tu huella de estilo y los contactos también funcionan sin API. Solo redactar respuestas nuevas y generar el perfil de criterio la necesitan. Para forzar este modo aunque tengas credencial, pon `DRAFT_MODE=sin_api` en `.env`.

## Cómo usarla

Requisitos: Python 3.11 o superior y una credencial de la API de Claude.

```bash
pip install -r requirements.txt
cp .env.example .env    # completa APP_TOKEN y OWNER_NAME
ant auth login          # o define ANTHROPIC_API_KEY en .env
set -a; . ./.env; set +a
uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000
```

Abre `http://localhost:8000`, pega tu `APP_TOKEN` en **Ajustes** e importa tus chats en **Importar chats**. En WhatsApp: abre un chat → Más → Exportar chat → Sin archivos.

Para compartir mensajes directo desde WhatsApp en Android, la app debe estar publicada con HTTPS e instalada en el teléfono ("Agregar a la pantalla de inicio"). Después aparece en el menú Compartir de WhatsApp. En iPhone, por ahora se copia y pega el mensaje.

## Pruebas

```bash
pip install -r requirements-dev.txt
python -m pytest
```

## Privacidad

- Tus chats y borradores se guardan en una base SQLite local (`data/`), que está excluida del repositorio. Nunca subas chats exportados.
- Cada borrador se envía a la API de Claude para redactarse.
- La app usa una sola clave de acceso (`APP_TOKEN`). Publícala solo con HTTPS.
- En Chile aplica la Ley 21.719 de protección de datos personales. Antes de ofrecer la app a otras personas se necesitan una política de privacidad, consentimiento y revisión legal.

## Estructura

| Archivo | Función |
| --- | --- |
| `app/whatsapp_import.py` | Lee exportaciones de WhatsApp (Android y iPhone) y arma pares |
| `app/style.py` | Huella de estilo y distancia de un borrador a tu estilo |
| `app/redlist.py` | Detección de temas de la lista roja |
| `app/examples.py` | Busca tus respuestas reales a mensajes parecidos |
| `app/interview.py` | Preguntas de la entrevista de criterio |
| `app/audios.py` | Audios predeterminados y cuál sugerir |
| `app/drafter.py` | Redacción con Claude y elección de la mejor versión |
| `app/db.py` | Almacenamiento en SQLite |
| `app/main.py` | API y app web |
| `app/static/` | App web instalable (PWA) con destino para compartir |

## Próximos pasos

1. Prueba a ciegas: tus mensajes reales frente a los del agente, para medir si se notan.
2. Detector entrenado para el juez, en lugar de la distancia simple.
3. Más canales (Gmail, Telegram) y niveles de autonomía por contacto.
