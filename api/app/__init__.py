import os

# OpenCV reads this once, when first imported, so it is set here, ahead of every module that imports cv2.
os.environ.setdefault("OPENCV_IO_MAX_IMAGE_PIXELS", str(50_000_000))
