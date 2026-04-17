# Jarvis en macOS - instalacion e inicio

Esta guia explica:
- que descargar
- como instalar dependencias
- como inicializar Jarvis
- como activar voz + modo vision (gestos)

## 1) Archivos a descargar

Descarga el proyecto completo de una de estas dos formas:

```bash
git clone https://github.com/sukeesh/Jarvis.git
cd Jarvis
```

o descargando el ZIP del repositorio y descomprimiendolo.

## 2) Requisitos del sistema (macOS)

Instala herramientas base:

```bash
xcode-select --install
brew install python@3.11 portaudio
```

## 3) Instalacion principal de Jarvis

Desde la carpeta del proyecto:

```bash
./setup.sh
```

Este paso crea `env/` e instala dependencias de `installer/requirements.txt`.

## 4) Dependencias opcionales para TU caso (voz + vision)

Activa el entorno virtual:

```bash
source env/bin/activate
```

Instala paquetes para reconocimiento de voz:

```bash
pip install SpeechRecognition pyaudio pocketsphinx
```

Instala paquetes para control por gestos (camara):

```bash
PYTHONIOENCODING=utf-8 LC_ALL=en_US.UTF-8 LANG=en_US.UTF-8 \
pip install --no-compile opencv-python mediapipe pyautogui
```

Nota: si tu build de `mediapipe` no incluye `mp.solutions`, Jarvis usa automaticamente
la API `mediapipe.tasks` y descarga el modelo de manos la primera vez.

Si `mediapipe` falla con error de `invalid character` durante instalacion, usa:

```bash
python -m pip install --force-reinstall "setuptools<81"
PYTHONIOENCODING=utf-8 LC_ALL=en_US.UTF-8 LANG=en_US.UTF-8 \
python -m pip install --no-compile mediapipe
```

## 5) Comando para inicializar Jarvis

Si instalaste `jarvis` en PATH durante setup:

```bash
jarvis
```

Si no lo instalaste en PATH:

```bash
./jarvis
```

## 6) Comandos de uso dentro de Jarvis

### Activar voz
```text
enable sound
```

### Modo Ironman (aplauso + Spotify + voz)
```text
ironman mode
```

Se ejecuta en segundo plano, asi que puedes activar vision al mismo tiempo.
Para detenerlo:
```text
stop ironman mode
```

### Activar control por gestos (vision)
```text
activar modo vision
```
o
```text
iniciar control por gestos
```

### Detener control por gestos
```text
desactivar modo vision
```

## 7) Ajuste de voz tipo Jarvis (macOS)

En tu terminal (antes de abrir Jarvis):

```bash
export JARVIS_MAC_VOICE="Daniel"
export JARVIS_MAC_RATE="190"
```

### Usar la voz de ElevenLabs (recomendado para estilo Jarvis)

```bash
export JARVIS_ELEVENLABS_API_KEY="TU_API_KEY"
export JARVIS_ELEVENLABS_VOICE_ID="YXpFCvM1S3JbWEJhoskW"
export JARVIS_ELEVENLABS_MODEL_ID="eleven_turbo_v2_5"
```

Con esas variables, Jarvis usa ElevenLabs automaticamente en macOS.

Para ver voces disponibles en macOS:

```bash
say -v "?"
```

## 8) Flujo recomendado de arranque diario

```bash
cd /ruta/a/Jarvis
source env/bin/activate
./jarvis
```

Dentro de Jarvis:
1. `enable sound`
2. `ironman mode` (si quieres modo aplauso + voz)
3. `activar modo vision` (si quieres gestos en paralelo)
