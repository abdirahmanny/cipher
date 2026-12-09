import cv2
import numpy as np


def _estimate_skew_angle(gray: np.ndarray) -> float:
    """Estimate small skew angle in degrees using foreground pixel bounding box."""
    # Invert so text is foreground (>0)
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    coords = np.column_stack(np.where(thresh > 0))
    if len(coords) < 200:
        return 0.0
    # Subsample for speed on high-DPI pages
    if len(coords) > 20000:
        step = len(coords) // 20000
        coords = coords[::step]
    rect = cv2.minAreaRect(coords[:, ::-1].astype(np.float32))
    angle = float(rect[-1])
    if angle < -45.0:
        angle = 90.0 + angle
    elif angle > 45.0:
        angle = angle - 90.0
    return angle


def _rotate_image(image: np.ndarray, angle: float) -> np.ndarray:
    h, w = image.shape[:2]
    center = (w / 2.0, h / 2.0)
    matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
    return cv2.warpAffine(
        image,
        matrix,
        (w, h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )


def preprocess_for_ocr(image: np.ndarray) -> tuple[np.ndarray, list[str]]:
    """Apply selective OpenCV preprocessing without degrading clean digital/scanned pages.

    Steps:
    1. Grayscale conversion.
    2. Selective deskewing only when skew magnitude is between 0.5 and 15 degrees.
    3. Selective denoising only when Laplacian noise variance is high.
    4. Selective adaptive thresholding only when contrast is low or illumination is uneven.
    """
    notes: list[str] = []

    if image.ndim == 3:
        if image.shape[2] == 4:
            gray = cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY)
        else:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    else:
        gray = image.copy()

    angle = _estimate_skew_angle(gray)
    if 0.5 < abs(angle) < 15.0:
        gray = _rotate_image(gray, angle)
        notes.append(f"deskewed:{angle:.2f}deg")

    # Estimate local illumination unevenness across coarse 4x4 grid
    h, w = gray.shape
    cell_means = []
    for r in range(4):
        for c in range(4):
            patch = gray[r * h // 4 : (r + 1) * h // 4, c * w // 4 : (c + 1) * w // 4]
            if patch.size > 0:
                cell_means.append(float(np.mean(patch)))

    bg_spread = (max(cell_means) - min(cell_means)) if cell_means else 0.0
    p5, p95 = float(np.percentile(gray, 5)), float(np.percentile(gray, 95))
    dynamic_range = p95 - p5

    # Apply mild denoising if image appears noisy (high median residual)
    blurred = cv2.medianBlur(gray, 3)
    noise_residual = float(np.mean(np.abs(gray.astype(np.float32) - blurred.astype(np.float32))))
    if noise_residual > 4.5:
        gray = cv2.bilateralFilter(gray, d=5, sigmaColor=40, sigmaSpace=40)
        notes.append("denoised:bilateral")

    # Only binarize when illumination is uneven or foreground/background dynamic range is narrow;
    # crisp black-on-white pages with sparse text stay clean grayscale.
    if bg_spread > 35.0 or dynamic_range < 80.0:
        gray = cv2.adaptiveThreshold(
            gray,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            31,
            11,
        )
        notes.append("threshold:adaptive")

    return gray, notes
