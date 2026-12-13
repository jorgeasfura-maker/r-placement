import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

ANDROID_CHAT = """13/12/26, 10:00 - Los mensajes y las llamadas están cifrados de extremo a extremo.
13/12/26, 10:01 - Pedro: hola jorge
13/12/26, 10:01 - Pedro: vamos a la pega mañana?
13/12/26, 10:05 - Jorge: wena pedro
13/12/26, 10:05 - Jorge: sii vamos jaja 👍
13/12/26, 11:00 - Pedro: <Multimedia omitido>
13/12/26, 11:30 - Pedro: y me pasai la plata del asado
13/12/26, 12:00 - Jorge: dale te transfiero en la tarde
segunda línea
"""

IOS_CHAT = """[13/12/26, 9:15:02 p. m.] Ana: ¿Nos vemos el lunes?
[13/12/26, 9:20:10 p. m.] Jorge: Sí, a las 10 te parece?
"""
