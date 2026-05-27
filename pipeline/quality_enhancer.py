import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageOps


minimum_dimension = 800
sharpen_factor = 1.6
contrast_factor = 1.2
saturation_factor = 1.1
denoise_h = 10
denoise_template_window = 7
denoise_search_window = 21


def fix_exif_rotation(pil_image):
    try:
        exif_data = pil_image._getexif()
        if exif_data:
            orientation_tag = exif_data.get(274)
            rotation_map = {3: 180, 6: 270, 8: 90}
            if orientation_tag in rotation_map:
                pil_image = pil_image.rotate(rotation_map[orientation_tag], expand=True)
    except Exception:
        pass
    return pil_image


def upscale_if_small(pil_image):
    width, height = pil_image.size
    if width < minimum_dimension or height < minimum_dimension:
        scale = max(minimum_dimension / width, minimum_dimension / height)
        new_width = int(width * scale)
        new_height = int(height * scale)
        pil_image = pil_image.resize((new_width, new_height), Image.LANCZOS)
    return pil_image


def denoise(pil_image):
    try:
        import cv2
        cv_image = cv2.cvtColor(np.array(pil_image), cv2.COLOR_RGB2BGR)
        denoised = cv2.fastNlMeansDenoisingColored(
            cv_image, None, denoise_h, denoise_h, denoise_template_window, denoise_search_window
        )
        pil_image = Image.fromarray(cv2.cvtColor(denoised, cv2.COLOR_BGR2RGB))
    except Exception:
        pass
    return pil_image


def deskew(pil_image):
    try:
        import cv2
        gray = cv2.cvtColor(np.array(pil_image), cv2.COLOR_RGB2GRAY)
        coords = np.column_stack(np.where(gray < 200))
        if len(coords) > 10:
            angle = cv2.minAreaRect(coords)[-1]
            if angle < -45:
                angle = 90 + angle
            if abs(angle) > 0.5:
                h, w = gray.shape
                rotation_matrix = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
                fixed = cv2.warpAffine(
                    np.array(pil_image), rotation_matrix, (w, h),
                    flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
                )
                pil_image = Image.fromarray(fixed)
    except Exception:
        pass
    return pil_image


def sharpen(pil_image):
    pil_image = pil_image.filter(ImageFilter.SHARPEN)
    pil_image = ImageEnhance.Sharpness(pil_image).enhance(sharpen_factor)
    return pil_image


def boost_contrast(pil_image):
    pil_image = ImageEnhance.Contrast(pil_image).enhance(contrast_factor)
    return pil_image


def auto_contrast(pil_image):
    pil_image = ImageOps.autocontrast(pil_image, cutoff=1)
    return pil_image


def boost_saturation(pil_image):
    pil_image = ImageEnhance.Color(pil_image).enhance(saturation_factor)
    return pil_image


def measure_blur_score(pil_image):
    try:
        import cv2
        gray = cv2.cvtColor(np.array(pil_image), cv2.COLOR_RGB2GRAY)
        score = cv2.Laplacian(gray, cv2.CV_64F).var()
        return round(float(score), 2)
    except Exception:
        return 999.0


def enhance_image(pil_image, force=False, for_thumbnail=False):
    pil_image = pil_image.convert("RGB")
    pil_image = fix_exif_rotation(pil_image)
    pil_image = upscale_if_small(pil_image)

    blur_score = measure_blur_score(pil_image)
    is_blurry = blur_score < 100.0

    if is_blurry or force:
        pil_image = denoise(pil_image)

    pil_image = deskew(pil_image)
    pil_image = sharpen(pil_image)
    pil_image = boost_contrast(pil_image)
    pil_image = auto_contrast(pil_image)

    if for_thumbnail:
        pil_image = boost_saturation(pil_image)

    return pil_image


def enhance_from_path(image_path, force=False, for_thumbnail=False):
    pil_image = Image.open(image_path).convert("RGB")
    return enhance_image(pil_image, force=force, for_thumbnail=for_thumbnail)
