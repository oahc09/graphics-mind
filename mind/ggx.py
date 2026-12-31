"""Isotropic GGX, unit Fresnel and height-correlated Smith masking.

The local frame has N along +Z and the view in the XZ plane. This verifier
never runs or changes the historical LAB-001 implementation.
"""
from math import cos, hypot, log, pi, sin, sqrt


TOLERANCE = 0.001
LEGACY = {0.1: 0.491299, 0.5: 0.429725, 1.0: 0.301229}


def sample_ggx_vndf(nv, alpha, u, v):
    """Return local H, reflected L and its unconditional solid-angle density."""
    if not (0 < nv <= 1 and 0 < alpha <= 1 and 0 <= u < 1 and 0 <= v < 1):
        raise ValueError("要求 0 < N·V, alpha ≤ 1 且 0 ≤ u, v < 1")
    vx = sqrt(1 - nv * nv)
    length = hypot(alpha * vx, nv)
    x, z = alpha * vx / length, nv / length
    # Orthonormal disk basis (0,1,0), (-z,0,x) about the stretched view.
    radius, phi = sqrt(u), 2 * pi * v
    a, b = radius * cos(phi), radius * sin(phi)
    s = (1 + z) / 2
    b = (1 - s) * sqrt(max(0, 1 - a * a)) + s * b
    c = sqrt(max(0, 1 - a * a - b * b))
    hx, hy, hz = alpha * (c * x - b * z), alpha * a, max(0, b * x + c * z)
    norm = hypot(hx, hy, hz)
    hx, hy, hz = hx / norm, hy / norm, hz / norm
    twice = 2 * (vx * hx + nv * hz)
    light = (twice * hx - vx, twice * hy, twice * hz - nv)
    d = alpha**2 / (pi * (hx**2 + hy**2 + (alpha * hz)**2)**2)
    return (hx, hy, hz), light, d / (2 * (nv + length))


def estimate(roughness, nv, side=128):
    """White furnace directional albedo on a deterministic stratified disk."""
    alpha = roughness**2
    if not 0 < roughness <= 1 or side < 1:
        raise ValueError("粗糙度或网格大小无效")
    total = 0.0
    for i in range(side):
        for j in range(side):
            h, light, pdf = sample_ggx_vndf(nv, alpha, (i + 0.5) / side, (j + 0.5) / side)
            nl = light[2]
            if nl <= 0:
                continue
            d = alpha**2 / (pi * (1 + (alpha**2 - 1) * h[2]**2)**2)
            visibility = 0.5 / (nl * sqrt(alpha**2 + (1 - alpha**2) * nv**2)
                                + nv * sqrt(alpha**2 + (1 - alpha**2) * nl**2))
            total += d * visibility * nl / pdf
    return total / side**2


def reference(roughness, nv):
    """Independent midpoint quadrature, without sampling or PDF evaluation."""
    a2 = roughness**4
    total = 0.0
    if nv == 1:
        # Projected NDF change of variables resolves very narrow highlights.
        for i in range(80000):
            u = (i + 0.5) / 80000
            mu = 2 * (1 - u) / (1 + (a2 - 1) * u) - 1
            if mu > 0:
                total += 2 * mu / (mu + sqrt(mu**2 + a2 * (1 - mu**2)))
        return total / 80000
    # Direct hemisphere integration in (N·L, azimuth) for oblique controls.
    for i in range(256):
        nl = (i + 0.5) / 256
        smith = 2 / (sqrt(1 + a2 * (nv**-2 - 1)) + sqrt(1 + a2 * (nl**-2 - 1)))
        for j in range(512):
            vl = nv * nl + sqrt((1 - nv**2) * (1 - nl**2)) * cos(2 * pi * (j + 0.5) / 512)
            nh2 = (nv + nl)**2 / (2 + 2 * vl)
            total += smith * a2 / (2 * nv * (1 - nh2 + a2 * nh2)**2)
    return total / (256 * 512)


def verify():
    cases = []
    for roughness, nv in [(r, 1.0) for r in LEGACY] + [(0.5, 0.5), (1.0, 0.5)]:
        target = reference(roughness, nv)
        if roughness == nv == 1 and abs(target - (1 - log(2))) > 1e-8:
            raise ValueError("积分对照偏离解析解")
        value = estimate(roughness, nv)
        error = abs(value - target)
        if not error <= TOLERANCE:
            raise ValueError(f"GGX 超出容差 r={roughness}, N·V={nv}, error={error}")
        row = dict(roughness=roughness, ndotv=nv, estimate=value, reference=target, error=error)
        if nv == 1:
            old = LEGACY[roughness]
            if abs(old - target) <= TOLERANCE:
                raise ValueError("未识别 LAB-001 历史偏差")
            row.update(legacy=old, legacy_error=abs(old - target))
        cases.append(row)
    return dict(status="pass", tolerance=TOLERANCE, samples=128**2, cases=cases)
