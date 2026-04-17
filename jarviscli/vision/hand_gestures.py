import math
import os
import threading
import time
from collections import deque
from types import SimpleNamespace
from urllib.request import urlretrieve

import cv2
import mediapipe as mp
import pyautogui


class HandGestureController:
    """
    Real-time hand gesture controller for macOS browser shortcuts.

    Gestures:
    - Hand swipe left  -> previous open app/window (Command + Shift + Tab)
    - Hand swipe right -> next open app/window (Command + Tab)
    - Pinch            -> toggle fullscreen (Command + Control + F)
    """

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._started_event = threading.Event()
        self._startup_error = None

        self._x_history = deque(maxlen=12)
        self._y_history = deque(maxlen=12)
        self._last_hand_x = None
        self._swipe_accumulator = 0.0
        self._last_swipe_at = 0.0
        self._last_pinch_at = 0.0
        self._pinch_latched = False
        self._pinch_frame_count = 0

        self._swipe_threshold = 0.020
        self._swipe_decay = 0.90
        self._swipe_cooldown = 0.30
        self._horizontal_dominance_ratio = 1.3
        self._pinch_threshold = 0.034
        self._pinch_release_threshold = 0.070
        self._pinch_cooldown = 1.0
        self._pinch_required_frames = 3
        self._pinch_max_hand_motion = 0.035

    def start(self):
        if self.is_running():
            return False
        self._stop_event.clear()
        self._started_event.clear()
        self._startup_error = None
        self._thread = threading.Thread(
            target=self._run_capture_loop,
            name="jarvis-hand-gestures",
            daemon=True)
        self._thread.start()
        self._started_event.wait(timeout=3.0)
        time.sleep(0.2)
        return self.is_running() and self._startup_error is None

    def stop(self):
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        self._thread = None

    def is_running(self):
        return self._thread is not None and self._thread.is_alive()

    def get_startup_error(self):
        return self._startup_error

    def _run_capture_loop(self):
        capture = None
        hands = None
        try:
            # Low-latency defaults for macOS desktop camera usage.
            capture = cv2.VideoCapture(0, cv2.CAP_AVFOUNDATION)
            if not capture.isOpened():
                capture = cv2.VideoCapture(0)
            capture.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 360)
            capture.set(cv2.CAP_PROP_FPS, 30)
            capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)

            if not capture.isOpened():
                self._startup_error = "No se pudo abrir la cámara."
                self._started_event.set()
                return

            # Lower pyautogui overhead for faster hotkey dispatch.
            pyautogui.PAUSE = 0
            pyautogui.FAILSAFE = False

            hands = _create_hands_backend()
            self._started_event.set()

            while not self._stop_event.is_set():
                ok, frame = capture.read()
                if not ok:
                    time.sleep(0.01)
                    continue

                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                result = hands.process(rgb)
                if result.multi_hand_landmarks:
                    landmarks = _normalize_landmarks(result.multi_hand_landmarks[0])
                    if landmarks is None:
                        continue
                    self._handle_swipe(landmarks)
                    self._handle_pinch(landmarks)
                else:
                    self._x_history.clear()
                    self._y_history.clear()
                    self._last_hand_x = None
                    self._swipe_accumulator = 0.0
                    self._pinch_latched = False
                    self._pinch_frame_count = 0

                # Small sleep avoids busy-loop CPU spikes without adding visible lag.
                time.sleep(0.005)
        except Exception as exc:
            self._startup_error = str(exc)
            self._started_event.set()
        finally:
            if hands is not None:
                hands.close()
            if capture is not None:
                capture.release()

    def _handle_swipe(self, landmarks):
        wrist_x, wrist_y = _landmark_xy(landmarks[0])
        index_x, index_y = _landmark_xy(landmarks[8])
        if None in (wrist_x, wrist_y):
            return
        if None in (index_x, index_y):
            # Fallback for unstable index tip tracking.
            index_x, index_y = wrist_x, wrist_y

        # Combine wrist and index tip to get stable movement signals.
        hand_x = (wrist_x + index_x) / 2.0
        hand_y = (wrist_y + index_y) / 2.0
        self._x_history.append(hand_x)
        self._y_history.append(hand_y)
        if len(self._x_history) < 8:
            return

        now = time.monotonic()
        if now - self._last_swipe_at < self._swipe_cooldown:
            return

        # Displacement over a short window is more reliable than frame-to-frame delta.
        head = list(self._x_history)[:3]
        tail = list(self._x_history)[-3:]
        y_head = list(self._y_history)[:3]
        y_tail = list(self._y_history)[-3:]
        movement_x = (sum(tail) / len(tail)) - (sum(head) / len(head))
        movement_y = (sum(y_tail) / len(y_tail)) - (sum(y_head) / len(y_head))

        # Only treat it as swipe when horizontal motion clearly dominates.
        if abs(movement_x) < (abs(movement_y) * self._horizontal_dominance_ratio):
            self._swipe_accumulator *= 0.5
            return

        self._swipe_accumulator = (self._swipe_accumulator * self._swipe_decay) + movement_x

        if self._swipe_accumulator <= -self._swipe_threshold:
            _safe_hotkey("command", "shift", "tab")
            self._last_swipe_at = now
            self._x_history.clear()
            self._y_history.clear()
            self._swipe_accumulator = 0.0
        elif self._swipe_accumulator >= self._swipe_threshold:
            _safe_hotkey("command", "tab")
            self._last_swipe_at = now
            self._x_history.clear()
            self._y_history.clear()
            self._swipe_accumulator = 0.0

    def _handle_pinch(self, landmarks):
        thumb_tip = landmarks[4]
        index_tip = landmarks[8]
        thumb_x, thumb_y = _landmark_xy(thumb_tip)
        index_x, index_y = _landmark_xy(index_tip)
        if None in (thumb_x, thumb_y, index_x, index_y):
            return
        distance = math.hypot(thumb_x - index_x, thumb_y - index_y)
        now = time.monotonic()

        # Ignore pinch when the whole hand is moving too much (reduces accidental triggers).
        hand_motion = 0.0
        if len(self._x_history) >= 2:
            hand_motion = math.hypot(
                self._x_history[-1] - self._x_history[-2],
                self._y_history[-1] - self._y_history[-2],
            )

        if distance < self._pinch_threshold:
            if hand_motion <= self._pinch_max_hand_motion:
                self._pinch_frame_count += 1
            else:
                self._pinch_frame_count = 0
            if (
                not self._pinch_latched
                and self._pinch_frame_count >= self._pinch_required_frames
                and (now - self._last_pinch_at) >= self._pinch_cooldown
            ):
                _safe_hotkey("command", "ctrl", "f")
                self._last_pinch_at = now
                self._pinch_latched = True
                self._pinch_frame_count = 0
        elif distance > self._pinch_release_threshold:
            self._pinch_latched = False
            self._pinch_frame_count = 0


_controller = None
_controller_lock = threading.Lock()


def start_hand_gesture_control():
    global _controller
    with _controller_lock:
        if _controller is None:
            _controller = HandGestureController()
        return _controller.start()


def stop_hand_gesture_control():
    global _controller
    with _controller_lock:
        if _controller is None:
            return False
        _controller.stop()
        _controller = None
        return True


def is_hand_gesture_control_running():
    with _controller_lock:
        return _controller is not None and _controller.is_running()


def get_hand_gesture_control_error():
    with _controller_lock:
        if _controller is None:
            return None
        return _controller.get_startup_error()


def _create_hands_backend():
    if hasattr(mp, "solutions") and hasattr(mp.solutions, "hands"):
        return mp.solutions.hands.Hands(
            model_complexity=0,
            max_num_hands=1,
            min_detection_confidence=0.6,
            min_tracking_confidence=0.55)
    return _TasksHandsWrapper()


def _normalize_landmarks(hand_landmark_obj):
    if hasattr(hand_landmark_obj, "landmark"):
        return hand_landmark_obj.landmark
    if isinstance(hand_landmark_obj, (list, tuple)):
        return hand_landmark_obj
    return None


def _landmark_xy(point):
    if hasattr(point, "x") and hasattr(point, "y"):
        return point.x, point.y
    if isinstance(point, dict) and "x" in point and "y" in point:
        return point["x"], point["y"]
    return None, None


def _safe_hotkey(*keys):
    try:
        pyautogui.hotkey(*keys)
    except Exception as exc:
        print(f"Gesture hotkey failed ({'+'.join(keys)}): {exc}")


class _TasksHandsWrapper:
    """
    MediaPipe Tasks fallback for distributions that expose only `mediapipe.tasks`.
    """
    MODEL_URL = (
        "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
        "hand_landmarker/float16/1/hand_landmarker.task"
    )

    def __init__(self):
        from mediapipe.tasks import python
        from mediapipe.tasks.python import vision

        model_path = self._ensure_model_file()
        options = vision.HandLandmarkerOptions(
            base_options=python.BaseOptions(model_asset_path=model_path),
            running_mode=vision.RunningMode.IMAGE,
            num_hands=1,
            min_hand_detection_confidence=0.6,
            min_hand_presence_confidence=0.55,
            min_tracking_confidence=0.55,
        )
        self._landmarker = vision.HandLandmarker.create_from_options(options)

    def process(self, rgb_frame):
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
        result = self._landmarker.detect(mp_image)
        if result.hand_landmarks:
            return SimpleNamespace(multi_hand_landmarks=result.hand_landmarks)
        return SimpleNamespace(multi_hand_landmarks=None)

    def close(self):
        self._landmarker.close()

    def _ensure_model_file(self):
        model_dir = os.path.expanduser("~/.jarvis/models")
        os.makedirs(model_dir, exist_ok=True)
        model_path = os.path.join(model_dir, "hand_landmarker.task")
        if not os.path.exists(model_path):
            urlretrieve(self.MODEL_URL, model_path)
        return model_path
