"""Colour maths for white balance (spec §5.2) and the look checks (spec §5.6): CAT16 chromatic adaptation, CIELAB,
Oklab, CIEDE2000, colour temperature and the CIE 1960 uv distance, and the Planckian locus with correlated colour
temperature and Duv (Plan 4: `cct_duv` is the one CCT definition for the white-point rule and Plan 4's reports).

All colours are linear Rec. 709 (the renderer's working space, D65 white) unless a name says otherwise. Every function
takes (..., 3) arrays; the ones documented as returning a float return a NumPy array for more than one colour.
"""
import numpy as np

# IEC 61966-2-1 (sRGB), linear Rec. 709 to CIE XYZ, D65. Its second row is the luminance weights.
REC709_TO_XYZ = np.array([[0.4124, 0.3576, 0.1805],
                          [0.2126, 0.7152, 0.0722],
                          [0.0193, 0.1192, 0.9505]])
# the exact inverse, not the standard's 4-digit one, so that the round trip is the identity to float precision (a CAT
# at D65 or at degree 0 must leave pixels unchanged)
XYZ_TO_REC709 = np.linalg.inv(REC709_TO_XYZ)
REC709_Y = REC709_TO_XYZ[1]
D65_XYZ = REC709_TO_XYZ @ np.ones(3)  # Rec. 709 (1, 1, 1) is D65: (0.9505, 1.0, 1.089)

# CAT16 (Li et al. 2017, CAM16), XYZ to its cone space; evidence file CW2
CAT16 = np.array([[0.401288, 0.650173, -0.051461],
                  [-0.250268, 1.204414, 0.045854],
                  [-0.002079, 0.048952, 0.953127]])
_RGB_TO_CONE = CAT16 @ REC709_TO_XYZ
_CONE_TO_RGB = np.linalg.inv(_RGB_TO_CONE)
_UNIT_Y_TOLERANCE = 1e-4

# X-Rite ColorChecker Classic, sRGB 8-bit values of its 24 patches in chart order (dark skin ... black 2), as X-Rite
# publishes them for the chart (also reproduced in Wikipedia's "ColorChecker" article). Row 19 is white 9.5.
COLORCHECKER_SRGB8 = np.array([
    [115, 82, 68], [194, 150, 130], [98, 122, 157], [87, 108, 67], [133, 128, 177], [103, 189, 170],
    [214, 126, 44], [80, 91, 166], [193, 90, 99], [94, 60, 108], [157, 188, 64], [224, 163, 46],
    [56, 61, 150], [70, 148, 73], [175, 54, 60], [231, 199, 31], [187, 86, 149], [8, 133, 161],
    [243, 243, 242], [200, 200, 200], [160, 160, 160], [122, 122, 121], [85, 85, 85], [52, 52, 52],
], dtype=np.uint8)


def adaptation_matrix(white: np.ndarray, degree: float) -> np.ndarray:
    """3 x 3 on linear Rec. 709 column vectors: von Kries in CAT16 cone space, adapting `white` (luminance 1) part way
    toward D65. The cone gains are g = degree * cone(D65) / cone(white) + (1 - degree), so the light `white` maps to
    degree * (1, 1, 1) + (1 - degree) * white, keeping (1 - degree) of its tint, and white balance does not move
    exposure. Degree 0, or white = D65, gives the identity."""
    white = np.asarray(white, dtype=np.float64)
    assert abs(REC709_Y @ white - 1) <= _UNIT_Y_TOLERANCE, f"the white point must have Y = 1, not {REC709_Y @ white}"
    gains = degree * (_RGB_TO_CONE @ np.ones(3)) / (_RGB_TO_CONE @ white) + (1 - degree)
    return _CONE_TO_RGB @ np.diag(gains) @ _RGB_TO_CONE


def adapt(rgb: np.ndarray, white: np.ndarray | None, degree: float) -> np.ndarray:
    """`rgb` (..., 3) white-balanced to `white` at `degree` (adaptation_matrix), negatives set to 0 (a saturated colour
    can leave the gamut). Returns `rgb` itself when there is no white point or the degree is 0."""
    if white is None or degree == 0:
        return rgb
    m = adaptation_matrix(white, degree).T.astype(rgb.dtype)
    return np.maximum(rgb @ m, 0)


def oklab(rgb_linear: np.ndarray) -> np.ndarray:
    """Oklab (L, a, b) of linear Rec. 709 colours (B. Ottosson, "A perceptual color space for image processing",
    2020); white is (1, 0, 0)."""
    rgb = np.asarray(rgb_linear, dtype=np.float64)
    lms = rgb @ np.array([[0.4122214708, 0.5363325363, 0.0514459929],
                          [0.2119034982, 0.6806995451, 0.1073969566],
                          [0.0883024619, 0.2817188376, 0.6299787005]]).T
    return np.cbrt(lms) @ np.array([[0.2104542553, 0.7936177850, -0.0040720468],
                                    [1.9779984951, -2.4285922050, 0.4505937099],
                                    [0.0259040371, 0.7827717662, -0.8086757660]]).T


def xyz_to_lab(xyz: np.ndarray) -> np.ndarray:
    """CIELAB (CIE 15) of XYZ, reference white D65 as Rec. 709 defines it (D65_XYZ), so linear (1, 1, 1) is
    (100, 0, 0)."""
    t = np.asarray(xyz, dtype=np.float64) / D65_XYZ
    delta = 6 / 29
    f = np.where(t > delta ** 3, np.cbrt(np.maximum(t, delta ** 3)), t / (3 * delta ** 2) + 4 / 29)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


def lab_from_rgb(rgb_linear: np.ndarray) -> np.ndarray:
    return xyz_to_lab(np.asarray(rgb_linear, dtype=np.float64) @ REC709_TO_XYZ.T)


def chroma_hue(lab: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """CIELAB chroma C*ab and hue angle h in degrees, 0 to 360."""
    lab = np.asarray(lab, dtype=np.float64)
    return np.hypot(lab[..., 1], lab[..., 2]), np.degrees(np.arctan2(lab[..., 2], lab[..., 1])) % 360


def delta_e2000(lab1: np.ndarray, lab2: np.ndarray) -> np.ndarray:
    """CIEDE2000 colour difference (CIE 142-2001, k_L = k_C = k_H = 1), as Sharma, Wu and Dalal (2005) implement it."""
    l1, a1, b1 = np.moveaxis(np.asarray(lab1, dtype=np.float64), -1, 0)
    l2, a2, b2 = np.moveaxis(np.asarray(lab2, dtype=np.float64), -1, 0)
    c_bar = (np.hypot(a1, b1) + np.hypot(a2, b2)) / 2
    g = 0.5 * (1 - np.sqrt(c_bar ** 7 / (c_bar ** 7 + 25.0 ** 7)))
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = np.hypot(a1p, b1), np.hypot(a2p, b2)
    h1p = np.where((a1p == 0) & (b1 == 0), 0, np.degrees(np.arctan2(b1, a1p)) % 360)
    h2p = np.where((a2p == 0) & (b2 == 0), 0, np.degrees(np.arctan2(b2, a2p)) % 360)
    dl, dc = l2 - l1, c2p - c1p
    dh = h2p - h1p
    dh = np.where(dh > 180, dh - 360, np.where(dh < -180, dh + 360, dh))
    dh = np.where(c1p * c2p == 0, 0, dh)
    d_big_h = 2 * np.sqrt(c1p * c2p) * np.sin(np.radians(dh) / 2)
    l_bar, cp_bar = (l1 + l2) / 2, (c1p + c2p) / 2
    h_sum = h1p + h2p
    h_bar = np.where(c1p * c2p == 0, h_sum,
                     np.where(np.abs(h1p - h2p) <= 180, h_sum / 2,
                              np.where(h_sum < 360, (h_sum + 360) / 2, (h_sum - 360) / 2)))
    t = (1 - 0.17 * np.cos(np.radians(h_bar - 30)) + 0.24 * np.cos(np.radians(2 * h_bar))
         + 0.32 * np.cos(np.radians(3 * h_bar + 6)) - 0.20 * np.cos(np.radians(4 * h_bar - 63)))
    d_theta = 30 * np.exp(-(((h_bar - 275) / 25) ** 2))
    r_c = 2 * np.sqrt(cp_bar ** 7 / (cp_bar ** 7 + 25.0 ** 7))
    s_l = 1 + 0.015 * (l_bar - 50) ** 2 / np.sqrt(20 + (l_bar - 50) ** 2)
    s_c = 1 + 0.045 * cp_bar
    s_h = 1 + 0.015 * cp_bar * t
    r_t = -np.sin(np.radians(2 * d_theta)) * r_c
    result = np.sqrt((dl / s_l) ** 2 + (dc / s_c) ** 2 + (d_big_h / s_h) ** 2 + r_t * (dc / s_c) * (d_big_h / s_h))
    return float(result) if result.ndim == 0 else result


def _xyz(rgb_linear):
    return np.asarray(rgb_linear, dtype=np.float64) @ REC709_TO_XYZ.T


def cct(rgb_linear: np.ndarray) -> float:
    """Correlated colour temperature in kelvin of a linear Rec. 709 colour, by McCamy's cubic (1992) in CIE xy."""
    xyz = _xyz(rgb_linear)
    total = xyz.sum(axis=-1)
    x, y = xyz[..., 0] / total, xyz[..., 1] / total
    n = (x - 0.3320) / (0.1858 - y)
    result = 449 * n ** 3 + 3525 * n ** 2 + 6823.3 * n + 5520.33
    return float(result) if np.ndim(result) == 0 else result


def _uv(rgb_linear):
    xyz = _xyz(rgb_linear)
    denominator = xyz[..., 0] + 15 * xyz[..., 1] + 3 * xyz[..., 2]
    return 4 * xyz[..., 0] / denominator, 6 * xyz[..., 1] / denominator


def delta_uv(rgb_a: np.ndarray, rgb_b: np.ndarray) -> float:
    """Distance between two colours' chromaticities in the CIE 1960 uv diagram (luminance plays no part)."""
    ua, va = _uv(rgb_a)
    ub, vb = _uv(rgb_b)
    result = np.hypot(ua - ub, va - vb)
    return float(result) if np.ndim(result) == 0 else result


# Range of Krystek's (1985) fit of the Planckian locus, kelvin; the CCT of `cct_duv` is clamped to it
CCT_RANGE_K = (1000.0, 15000.0)
_KRYSTEK_U = ((0.860117757, 1.54118254e-4, 1.28641212e-7), (1, 8.42420235e-4, 7.08145163e-7))
_KRYSTEK_V = ((0.317398726, 4.22806245e-5, 4.20481691e-8), (1, -2.89741816e-5, 1.61456053e-7))
_MIRED_TOLERANCE = 1e-3  # the golden section stops when its bracket is this narrow, in micro reciprocal kelvin
_MIRED_GRID = 64  # coarse samples that bracket the nearest point, so a point far off the locus cannot mislead the search
_GOLDEN = (np.sqrt(5) - 1) / 2


def _krystek(coefficients, t):
    """Value and derivative in T of one Krystek rational polynomial."""
    (n0, n1, n2), (d0, d1, d2) = coefficients
    numerator, denominator = n0 + n1 * t + n2 * t * t, d0 + d1 * t + d2 * t * t
    slope = ((n1 + 2 * n2 * t) * denominator - numerator * (d1 + 2 * d2 * t)) / denominator ** 2
    return numerator / denominator, slope


def planck_uv(cct_K: float | np.ndarray) -> np.ndarray:
    """CIE 1960 (u, v) of the Planckian radiator at `cct_K` kelvin, shape (..., 2), by Krystek, "An algorithm to
    calculate correlated colour temperature", Color Res. Appl. 10 (1985); valid for CCT_RANGE_K."""
    t = np.asarray(cct_K, dtype=np.float64)
    return np.stack([_krystek(_KRYSTEK_U, t)[0], _krystek(_KRYSTEK_V, t)[0]], axis=-1)


def _locus_normal(cct_K: float) -> np.ndarray:
    """Unit normal to the locus at `cct_K` in uv, on the side of increasing v (above the locus, the greenish side).
    u falls as T rises all along CCT_RANGE_K, so (dv, -du) always points up."""
    du, dv = _krystek(_KRYSTEK_U, cct_K)[1], _krystek(_KRYSTEK_V, cct_K)[1]
    normal = np.array([dv, -du])
    return normal / np.hypot(*normal)


def _nearest_mired(uv: np.ndarray) -> float:
    """Mired (1e6 / T) of the locus point nearest `uv` within CCT_RANGE_K: the best of a coarse grid refined by golden
    section to _MIRED_TOLERANCE, and of the two ends, which a golden section never evaluates (so a clamp is exact)."""
    low, high = 1e6 / CCT_RANGE_K[1], 1e6 / CCT_RANGE_K[0]

    def squared_distance(mired):
        return float(np.sum((planck_uv(1e6 / mired) - uv) ** 2))

    grid = np.linspace(low, high, _MIRED_GRID)
    best = int(np.argmin([squared_distance(m) for m in grid]))
    a, b = grid[max(best - 1, 0)], grid[min(best + 1, _MIRED_GRID - 1)]
    c, d = b - _GOLDEN * (b - a), a + _GOLDEN * (b - a)
    fc, fd = squared_distance(c), squared_distance(d)
    while b - a > _MIRED_TOLERANCE:
        if fc < fd:
            b, d, fd = d, c, fc
            c = b - _GOLDEN * (b - a)
            fc = squared_distance(c)
        else:
            a, c, fc = c, d, fd
            d = a + _GOLDEN * (b - a)
            fd = squared_distance(d)
    return min((low, (a + b) / 2, high), key=squared_distance)


def cct_duv(rgb_linear: np.ndarray) -> tuple[float, float]:
    """Correlated colour temperature (kelvin) and Duv of one linear Rec. 709 colour. The CCT is that of the Planckian
    locus point nearest the colour in CIE 1960 uv (Krystek's fit, searched in mireds to 1e-3 mired), clamped to
    CCT_RANGE_K. Duv is the signed distance to that point, positive above the locus (greenish), negative below it
    (pinkish). This is Plan 4's one CCT definition; `cct` (McCamy) is older and differs by tens of kelvin."""
    uv = np.array(_uv(rgb_linear))
    temperature = 1e6 / _nearest_mired(uv)
    offset = uv - planck_uv(temperature)
    side = 1.0 if offset @ _locus_normal(temperature) >= 0 else -1.0
    return float(temperature), float(side * np.hypot(*offset))


def white_at(cct_K: float, duv: float) -> np.ndarray:
    """The linear Rec. 709 colour with luminance 1 at `duv` from the Planckian locus point of `cct_K`, along the
    locus's normal in uv (positive above, greenish), the inverse of `cct_duv` within CCT_RANGE_K. Goes through CIE xy
    and XYZ."""
    u, v = planck_uv(cct_K) + duv * _locus_normal(cct_K)
    scale = 2 * u - 8 * v + 4
    x, y = 3 * u / scale, 2 * v / scale
    return XYZ_TO_REC709 @ np.array([x / y, 1.0, (1 - x - y) / y])
