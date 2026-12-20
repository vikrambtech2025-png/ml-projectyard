import time
from pathlib import Path

import cv2

MODEL_URL = ('https://storage.googleapis.com/mediapipe-models/hand_landmarker/'
             'hand_landmarker/float16/1/hand_landmarker.task')
MODEL_PATH = Path(__file__).resolve().parent.parent / 'models' / 'hand_landmarker.task'


def ensure_model(path=MODEL_PATH):
    path = Path(path)
    if path.exists():
        return str(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    print(f'Downloading hand landmarker model -> {path} ...')
    import urllib.request
    urllib.request.urlretrieve(MODEL_URL, path)
    return str(path)


class HandTracker:
    """Hand landmark detector.

    Prefers the modern MediaPipe Tasks API (mediapipe >= 1.0.0) and falls back
    to the legacy mp.solutions.hands API on older installs.
    """

    def __init__(self, max_hands=2, complexity=0, min_conf=0.5):
        self._impl = None
        self._ts = int(time.time() * 1000)

        try:
            import mediapipe as mp
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision

            model = ensure_model()
            options = vision.HandLandmarkerOptions(
                base_options=mp_python.BaseOptions(model_asset_path=model),
                running_mode=vision.RunningMode.VIDEO,
                num_hands=max_hands,
                min_hand_detection_confidence=min_conf,
                min_tracking_confidence=min_conf,
                min_hand_presence_confidence=min_conf)
            self._landmarker = vision.HandLandmarker.create_from_options(options)
            self._mp_image = mp.Image
            self._mp_image_format = mp.ImageFormat.SRGB
            self._impl = 'tasks'
        except Exception as exc:
            try:
                import mediapipe as mp
                self._hands = mp.solutions.hands.Hands(
                    static_image_mode=False,
                    max_num_hands=max_hands,
                    model_complexity=complexity,
                    min_detection_confidence=min_conf,
                    min_tracking_confidence=min_conf)
                self._impl = 'solutions'
            except Exception:
                raise RuntimeError(
                    'Could not initialise MediaPipe. Install it with: '
                    'pip install mediapipe') from exc

    def detect(self, frame):
        """Return a list of hands; each hand is 21 (x, y, z) landmarks."""
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        if self._impl == 'tasks':
            self._ts += 1
            mp_img = self._mp_image(image_format=self._mp_image_format,
                                    data=rgb)
            res = self._landmarker.detect_for_video(mp_img, self._ts)
            hands = []
            for hl in res.hand_landmarks:
                hands.append([(l.x, l.y, l.z) for l in hl])
            return hands

        rgb.flags.writeable = False
        res = self._hands.process(rgb)
        hands = []
        if res.multi_hand_landmarks:
            for lm in res.multi_hand_landmarks:
                hands.append([(l.x, l.y, l.z) for l in lm.landmark])
        return hands

    def close(self):
        if self._impl == 'tasks':
            self._landmarker.close()
        elif self._impl == 'solutions':
            self._hands.close()
