import cv2


def apply_clahe(img, clip_limit=2.0, tile_grid=8):
    clahe = cv2.createCLAHE(clipLimit=clip_limit,
                            tileGridSize=(tile_grid, tile_grid))
    return clahe.apply(img.copy())


def apply_median(img, ksize=5):
    if ksize % 2 == 0 or ksize < 3:
        raise ValueError("ksize는 3 이상의 홀수여야 합니다")
    return cv2.medianBlur(img.copy(), ksize)


def apply_otsu(img, blur=5):
    work = img.copy()
    if blur >= 3:
        if blur % 2 == 0:
            raise ValueError("blur는 0 또는 3 이상의 홀수여야 합니다")
        work = cv2.GaussianBlur(work, (blur, blur), 0)
    thresh, out = cv2.threshold(work, 0, 255,
                                cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return out, thresh