import cv2
import numpy as np
import os
from PIL import Image


minimum_brightness = 25
maximum_brightness = 248
minimum_width_pixels = 100
minimum_height_pixels = 100
minimum_content_ratio = 0.005
blur_threshold = 80.0


def measure_blur(grayscale_image):
    laplacian = cv2.Laplacian(grayscale_image, cv2.CV_64F)
    return laplacian.var()


def check_image(image_path):
    if not os.path.exists(image_path):
        print("file does not exist:", image_path)
        return False, "file not found"

    grayscale_image = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
    if grayscale_image is None:
        try:
            grayscale_image = np.array(Image.open(image_path).convert("L"))
        except Exception:
            grayscale_image = None
    if grayscale_image is None:
        print("file is corrupted or not a valid image:", image_path)
        return False, "corrupted file"

    height, width = grayscale_image.shape
    if height < minimum_height_pixels or width < minimum_width_pixels:
        print("image too small height:", height, "width:", width)
        return False, "image too small"

    average_brightness = np.mean(grayscale_image)

    if average_brightness < minimum_brightness:
        print("image too dark:", os.path.basename(image_path))
        return False, "too dark"

    if average_brightness > maximum_brightness:
        print("image overexposed:", os.path.basename(image_path))
        return False, "overexposed"

    total_pixels = height * width
    nonzero_pixels = np.count_nonzero(grayscale_image)
    content_ratio = nonzero_pixels / total_pixels

    if content_ratio < minimum_content_ratio:
        print("image has almost no content:", os.path.basename(image_path))
        return False, "blank image"

    blur_score = measure_blur(grayscale_image)

    if blur_score < blur_threshold:
        print("image too blurry file:", os.path.basename(image_path))
        return False, "too blurry"

    return True, "passed"


def check_query_pil(pil_image):
    try:
        grayscale_array = np.array(pil_image.convert("L"))
    except Exception as e:
        print("check_query_pil convert error:", e)
        return True, "passed", False

    height, width = grayscale_array.shape

    if height < minimum_height_pixels or width < minimum_width_pixels:
        print("query image too small height:", height, "width:", width)
        return False, "image too small", False

    average_brightness = np.mean(grayscale_array)

    if average_brightness < minimum_brightness:
        print("query image too dark")
        return False, "too dark", True

    if average_brightness > maximum_brightness:
        print("query image overexposed")
        return False, "overexposed", True

    total_pixels = height * width
    nonzero_pixels = np.count_nonzero(grayscale_array)
    content_ratio = nonzero_pixels / total_pixels

    if content_ratio < minimum_content_ratio:
        print("query image blank")
        return False, "blank image", False

    blur_score = measure_blur(grayscale_array)

    needs_enhancement = blur_score < blur_threshold

    return True, "passed", needs_enhancement


def check_query_image(image_path):
    passed, reason = check_image.__wrapped__(image_path) if hasattr(check_image, "__wrapped__") else _check_image_no_blur_reject(image_path)
    if not passed:
        blur_score = 0
        try:
            grayscale_image = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
            if grayscale_image is not None:
                blur_score = measure_blur(grayscale_image)
        except Exception:
            pass
        needs_enhancement = reason in ["too dark", "overexposed"] or blur_score < blur_threshold
        return False, reason, needs_enhancement

    grayscale_image = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
    if grayscale_image is None:
        try:
            grayscale_image = np.array(Image.open(image_path).convert("L"))
        except Exception:
            grayscale_image = None
    blur_score = measure_blur(grayscale_image) if grayscale_image is not None else 999
    needs_enhancement = blur_score < blur_threshold

    if needs_enhancement:
        print("image passed but is blurry will enhance")

    return True, "passed", needs_enhancement


def _check_image_no_blur_reject(image_path):
    if not os.path.exists(image_path):
        return False, "file not found"
    grayscale_image = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
    if grayscale_image is None:
        try:
            grayscale_image = np.array(Image.open(image_path).convert("L"))
        except Exception:
            grayscale_image = None
    if grayscale_image is None:
        return False, "corrupted file"
    height, width = grayscale_image.shape
    if height < minimum_height_pixels or width < minimum_width_pixels:
        return False, "image too small"
    average_brightness = np.mean(grayscale_image)
    if average_brightness < minimum_brightness:
        return False, "too dark"
    if average_brightness > maximum_brightness:
        return False, "overexposed"
    total_pixels = height * width
    nonzero_pixels = np.count_nonzero(grayscale_image)
    content_ratio = nonzero_pixels / total_pixels
    if content_ratio < minimum_content_ratio:
        return False, "blank image"
    return True, "passed"
