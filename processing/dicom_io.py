import pydicom
import numpy as np


def load_dicom_as_uint8(path):
    ds = pydicom.dcmread(path)
    img = ds.pixel_array.astype(np.float32)
    if ds.PhotometricInterpretation == "MONOCHROME1":
        img = img.max() - img
    lo, hi = img.min(), img.max()
    if hi > lo:
        img = (img - lo) / (hi - lo) * 255
    else:
        img = np.zeros_like(img)
    return img.astype(np.uint8)