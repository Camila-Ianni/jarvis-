from plugin import MACOS, alias, plugin, require

vision_stack_available = True
try:
    from vision.hand_gestures import (
        get_hand_gesture_control_error,
        is_hand_gesture_control_running,
        start_hand_gesture_control,
        stop_hand_gesture_control)
except ImportError:
    vision_stack_available = False

if vision_stack_available:
    requirements = []
else:
    requirements = [
        "vision_requirements (install opencv-python mediapipe pyautogui and re-run setup.sh)"
    ]


@require(platform=[MACOS], native=requirements)
@alias("activar modo visión", "iniciar control por gestos")
@plugin("activar modo vision")
def enable_vision_mode(jarvis, s):
    """Activa control por gestos con cámara en segundo plano."""
    if is_hand_gesture_control_running():
        jarvis.say("El modo visión ya está activo.")
        return

    started = start_hand_gesture_control()
    if not started:
        error = get_hand_gesture_control_error()
        if error:
            jarvis.say(f"No pude iniciar el control por gestos: {error}")
        else:
            jarvis.say("No pude iniciar el control por gestos.")
        return

    jarvis.say("Modo visión activado.")
    jarvis.say("Gestos: izquierda/derecha para ventanas abiertas, pinza para pantalla completa.")


@require(platform=[MACOS], native=requirements)
@alias("detener modo visión", "detener modo vision", "detener control por gestos")
@plugin("desactivar modo vision")
def disable_vision_mode(jarvis, s):
    """Detiene control por gestos y libera cámara."""
    if not is_hand_gesture_control_running():
        jarvis.say("El modo visión no está activo.")
        return

    stop_hand_gesture_control()
    jarvis.say("Modo visión desactivado.")
