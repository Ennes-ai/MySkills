"""Named voice graphs. Each returns the files it wrote plus the numbers behind it.

1. Ses Barkodu     (barcode)      2D bars: loudness per word, pitch per word.
2. Ses Yörüngesi   (trajectory)   R³ curve γ(t) = (t, ΔL, ΔP), one point per word.
3. Ses Dağları     (mountains)    spectrogram surface S(t, f) and its level curves.
4. Ses Parmak İzi  (fingerprint)  density ρ(ΔL, ΔP) of voiced frames, level curves,
                                  principal axes.
5. Ses Uçuşu R⁴    (flight)       frames in (ΔL, ΔP, brightness) with time as colour
                                  and as animation: a curve in R³ × time.

ΔL: loudness vs the speaker's baseline (dB). ΔP: pitch vs baseline (semitones).
Static PNGs always; interactive HTML (plotly.js embedded, works offline) for 2-5.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .analysis import Analysis
from .pitch import semitones

LABEL_COLORS = {"whisper": "#9e9e9e", "quiet": "#90caf9", "normal": "#2f80ed",
                "emphasis": "#e2b100", "loud": "#f2994a", "shout": "#eb5757"}
LABEL_TR = {"whisper": "fısıltı", "quiet": "kısık", "normal": "normal", "emphasis": "vurgu",
            "loud": "yüksek", "shout": "BAĞIRMA"}
# Regions measured on the skill author's voice (two tests); a tendency, not a rule.
JOY_PITCH_ST = 8.0
ANGER_DB, ANGER_MAX_PITCH_ST = 12.0, 7.0

NAMES = {
    "barcode": "01_ses_barkodu",
    "trajectory": "02_ses_yorungesi",
    "mountains": "03_ses_daglari",
    "fingerprint": "04_ses_parmak_izi",
    "flight": "05_ses_ucusu_r4",
}


def _mpl():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    return plt


def _write_html(fig, path: Path) -> Path:
    fig.write_html(path, include_plotlyjs=True, full_html=True)  # offline, self-contained
    return path


# ---------------------------------------------------------------- frame data

def voiced_frames(a: Analysis, y: np.ndarray | None = None, sr: int | None = None) -> dict:
    """Frame-level (10 ms) features for voiced speech frames.

    Returns arrays t, dl (ΔL dB), dp (ΔP st), and, if audio is given,
    bright (spectral centroid, kHz), plus the word each frame belongs to.
    """
    c = a.curves
    pt, f0 = c["pitch_times"], c["f0"]
    db = np.interp(pt, c["times"], c["db"])
    ok = np.isfinite(f0)
    ref = a.baseline.pitch_hz or float(np.nanmedian(f0))
    out = {"t": pt[ok], "dl": db[ok] - a.baseline.level_db, "dp": semitones(f0[ok], ref)}
    if y is not None:
        import librosa
        hop = int(round(0.010 * sr))
        cent = librosa.feature.spectral_centroid(y=y, sr=sr, n_fft=1024, hop_length=hop)[0]
        ct = librosa.frames_to_time(np.arange(cent.size), sr=sr, hop_length=hop)
        # 50 ms moving average: the centroid jumps with every consonant.
        k = 5
        cent = np.convolve(cent, np.ones(k) / k, mode="same")
        out["bright"] = np.interp(out["t"], ct, cent) / 1000.0
    words = np.full(out["t"].shape, "", dtype=object)
    for u in a.units:
        words[(out["t"] >= u.start) & (out["t"] <= u.end)] = u.text.strip(".,?!")
    out["word"] = words
    return out


# ---------------------------------------------------------------- 1. barcode

def barcode(a: Analysis, out_dir: Path) -> dict:
    plt = _mpl()
    units = a.units
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(16, 8), sharex=True,
                                   gridspec_kw={"height_ratios": [3, 2]})
    for u in units:
        w = u.end - u.start
        ax1.bar(u.start, u.delta_db, width=w, align="edge", color=LABEL_COLORS[u.loudness],
                edgecolor="white", linewidth=0.5)
        yy = u.delta_db + (0.8 if u.delta_db >= 0 else -0.8)
        ax1.text(u.start + w / 2, yy, u.text.strip(".,?!"), rotation=90, fontsize=7, ha="center",
                 va="bottom" if u.delta_db >= 0 else "top")
        if u.pitch_st is not None:
            ax2.plot([u.start, u.end], [u.pitch_st] * 2, color="#9b51e0", lw=3)
    for lvl in (4, 8, 12):
        ax1.axhline(lvl, color="grey", lw=0.6, ls=":")
    ax1.axhline(0, color="black", lw=0.9)
    ax2.axhline(0, color="black", lw=0.9)
    ax1.set_ylabel("ses ΔL (dB)")
    ax2.set_ylabel("perde ΔP (st)")
    ax2.set_xlabel("zaman (s)")
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in LABEL_COLORS.values()]
    ax1.legend(handles, LABEL_TR.values(), loc="upper right", ncol=6, fontsize=8)
    ax1.set_title("1 · Ses Barkodu — kelime kelime ses ve perde", fontsize=13)
    fig.tight_layout()
    png = out_dir / f"{NAMES['barcode']}.png"
    fig.savefig(png, dpi=110)
    plt.close(fig)
    return {"files": [png]}


# ---------------------------------------------------------------- 2. trajectory

def trajectory(a: Analysis, out_dir: Path) -> dict:
    """R³ curve γ(t) = (t, ΔL, ΔP), one point per voiced word."""
    import plotly.graph_objects as go

    units = [u for u in a.units if u.pitch_st is not None]
    t = np.array([(u.start + u.end) / 2 for u in units])
    dl = np.array([u.delta_db for u in units])
    dp = np.array([u.pitch_st for u in units])
    words = [u.text.strip(".,?!") for u in units]
    cols = [LABEL_COLORS[u.loudness] for u in units]
    tmax, ymax = a.duration_s, dl.max() + 3
    zmin, zmax = min(dp.min(), -3) - 1, max(dp.max(), JOY_PITCH_ST + 1) + 2

    def box(x0, x1, y0, y1, z0, z1, color, name):
        X = [x0, x1, x1, x0, x0, x1, x1, x0]
        Y = [y0, y0, y1, y1, y0, y0, y1, y1]
        Z = [z0, z0, z0, z0, z1, z1, z1, z1]
        return go.Mesh3d(x=X, y=Y, z=Z, i=[0, 0, 4, 4, 0, 0, 3, 3, 0, 0, 1, 1],
                         j=[1, 2, 5, 6, 1, 5, 2, 6, 3, 7, 2, 6], k=[2, 3, 6, 7, 5, 4, 6, 7, 7, 4, 6, 5],
                         opacity=0.12, color=color, name=name, hoverinfo="name", showlegend=True)

    fig = go.Figure([
        go.Scatter3d(x=t, y=dl, z=dp, mode="lines", line=dict(color="#8a8a8a", width=3),
                     name="yörünge", hoverinfo="skip"),
        go.Scatter3d(x=t, y=dl, z=dp, mode="markers", name="kelimeler", text=words,
                     customdata=[LABEL_TR[u.loudness] for u in units],
                     marker=dict(size=[max(4, min(14, (u.end - u.start) * 22)) for u in units],
                                 color=cols, line=dict(color="white", width=1)),
                     hovertemplate="<b>%{text}</b><br>%{x:.2f} s<br>ΔL %{y:+.1f} dB · ΔP %{z:+.1f} st"
                                   "<br>%{customdata}<extra></extra>"),
        go.Scatter3d(x=t, y=dl, z=[zmin] * len(t), mode="lines", line=dict(color="#d0d0d0", width=2),
                     name="gölge (zaman × ses)", hoverinfo="skip"),
        box(0, tmax, -2, ymax, JOY_PITCH_ST, zmax, "#e2b100", f"sevinç bölgesi (ΔP ≥ +{JOY_PITCH_ST:.0f})"),
        box(0, tmax, ANGER_DB, ymax, zmin, ANGER_MAX_PITCH_ST, "#eb5757",
            f"sinir bölgesi (ΔL ≥ +{ANGER_DB:.0f}, ΔP ≤ +{ANGER_MAX_PITCH_ST:.0f})"),
    ])
    fig.update_layout(
        title=dict(text="2 · Ses Yörüngesi — γ(t) = (t, ΔL, ΔP) · sürükle: döndür", x=0.01),
        paper_bgcolor="white", margin=dict(l=0, r=0, t=40, b=0),
        legend=dict(orientation="h", y=0.02, x=0.01),
        scene=dict(xaxis_title="zaman t (s)", yaxis_title="ses ΔL (dB)", zaxis_title="perde ΔP (st)",
                   zaxis=dict(range=[zmin, zmax]), aspectmode="manual",
                   aspectratio=dict(x=2.2, y=1, z=1), camera=dict(eye=dict(x=-1.6, y=-1.9, z=1.0))),
    )
    html = _write_html(fig, out_dir / f"{NAMES['trajectory']}.html")

    plt = _mpl()
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    def draw_box(ax, x0, x1, y0, y1, z0, z1, color):
        v = np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
                      [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]])
        faces = [[v[i] for i in f] for f in
                 [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (0, 3, 7, 4)]]
        ax.add_collection3d(Poly3DCollection(faces, facecolor=color, alpha=0.07, edgecolor=color, lw=0.3))

    views = [("önden çapraz", 22, -60), ("yandan: ses × perde (duygu düzlemi)", 0, 0),
             ("üstten: zaman × ses", 90, -90), ("arkadan çapraz", 25, 135)]
    fig2 = plt.figure(figsize=(16, 12))
    for k, (name, elev, azim) in enumerate(views, 1):
        ax = fig2.add_subplot(2, 2, k, projection="3d")
        draw_box(ax, 0, tmax, -2, ymax, JOY_PITCH_ST, zmax, "#e2b100")
        draw_box(ax, 0, tmax, ANGER_DB, ymax, zmin, ANGER_MAX_PITCH_ST, "#eb5757")
        ax.plot(t, dl, [zmin] * len(t), color="#d0d0d0", lw=1)
        ax.plot(t, dl, dp, color="#8a8a8a", lw=1.2)
        ax.scatter(t, dl, dp, c=cols, s=40, depthshade=False, edgecolors="white", linewidths=0.5)
        for i in np.argsort(-np.abs(dl))[:6]:
            ax.text(t[i], dl[i], dp[i] + 0.8, words[i], fontsize=8)
        ax.set_xlabel("t (s)")
        ax.set_ylabel("ΔL (dB)")
        ax.set_zlabel("ΔP (st)")
        ax.set_zlim(zmin, zmax)
        ax.view_init(elev=elev, azim=azim)
        ax.set_title(name, fontsize=11)
    fig2.suptitle("2 · Ses Yörüngesi — γ(t) = (t, ΔL, ΔP)", fontsize=14)
    fig2.tight_layout(rect=(0, 0, 1, 0.96))
    png = out_dir / f"{NAMES['trajectory']}.png"
    fig2.savefig(png, dpi=100)
    plt.close(fig2)

    # Numbers behind the picture: the curve in the (ΔL, ΔP) plane.
    seg = np.hypot(np.diff(dl), np.diff(dp))
    dist = np.hypot(dl, dp)
    in_joy = float(np.mean(dp >= JOY_PITCH_ST))
    in_anger = float(np.mean((dl >= ANGER_DB) & (dp <= ANGER_MAX_PITCH_ST)))
    return {"files": [png, html], "stats": {
        "path_length_LP": round(float(seg.sum()), 1),
        "mean_distance_from_origin": round(float(dist.mean()), 1),
        "max_distance_word": words[int(np.argmax(dist))],
        "share_joy_region": round(in_joy, 2), "share_anger_region": round(in_anger, 2),
    }}


# ---------------------------------------------------------------- 3. mountains

def spectrogram_surface(y: np.ndarray, sr: int, fmax: float = 4000.0, n_fft: int = 1024,
                        hop_s: float = 0.010, floor_db: float = -60.0):
    """S(t, f) in dB relative to the loudest bin, clipped at floor_db.

    Returns (times, freqs, S) with S.shape == (len(freqs), len(times)).
    """
    import librosa

    hop = int(round(hop_s * sr))
    mag = np.abs(librosa.stft(y, n_fft=n_fft, hop_length=hop))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=n_fft)
    times = librosa.frames_to_time(np.arange(mag.shape[1]), sr=sr, hop_length=hop)
    keep = freqs <= fmax
    S = librosa.amplitude_to_db(mag[keep], ref=np.max)
    return times, freqs[keep], np.maximum(S, floor_db)


def mountains(a: Analysis, y: np.ndarray, sr: int, out_dir: Path) -> dict:
    import plotly.graph_objects as go

    times, freqs, S = spectrogram_surface(y, sr)
    # Downsample for drawing: ~400 time x ~128 frequency points.
    ts = max(1, len(times) // 400)
    fs = max(1, len(freqs) // 128)
    T, F, Z = times[::ts], freqs[::fs], S[::fs, ::ts]
    f0 = a.curves["f0"]
    pt = a.curves["pitch_times"]

    fig = go.Figure(go.Surface(
        x=T, y=F, z=Z, colorscale="Magma", cmin=-60, cmax=0,
        contours=dict(z=dict(show=True, start=-40, end=-10, size=10, color="white",
                             project=dict(z=True), usecolormap=False)),
        colorbar=dict(title="dB"),
        hovertemplate="t %{x:.2f} s<br>f %{y:.0f} Hz<br>%{z:.0f} dB<extra></extra>"))
    fig.update_layout(
        title=dict(text="3 · Ses Dağları — spektrogram yüzeyi z = S(t, f), "
                        "zemindeki çizgiler seviye eğrileri", x=0.01),
        paper_bgcolor="white", margin=dict(l=0, r=0, t=40, b=0),
        scene=dict(xaxis_title="zaman t (s)", yaxis_title="frekans f (Hz)", zaxis_title="enerji (dB)",
                   aspectmode="manual", aspectratio=dict(x=2.2, y=1.2, z=0.6),
                   camera=dict(eye=dict(x=-1.4, y=-1.8, z=1.2))))
    html = _write_html(fig, out_dir / f"{NAMES['mountains']}.html")

    plt = _mpl()
    from scipy.ndimage import gaussian_filter

    fig2 = plt.figure(figsize=(16, 12))
    ax = fig2.add_subplot(2, 1, 1, projection="3d")
    TT, FF = np.meshgrid(T, F)
    # Light smoothing for the 3D view only (a raw spectrogram looks like needles
    # at this size); the contour map below uses the raw values.
    Zs = gaussian_filter(Z, sigma=(1.0, 1.5))
    ax.plot_surface(TT, FF, Zs, cmap="magma", vmin=-60, vmax=0, linewidth=0, antialiased=False,
                    rcount=Z.shape[0], ccount=Z.shape[1])
    ax.set_xlabel("t (s)")
    ax.set_ylabel("f (Hz)")
    ax.set_zlabel("dB")
    ax.view_init(elev=35, azim=-60)
    ax.set_title("yüzey z = S(t, f)", fontsize=11)
    ax2 = fig2.add_subplot(2, 1, 2)
    cs = ax2.contourf(T, F, Z, levels=np.arange(-60, 1, 5), cmap="magma")
    ax2.contour(T, F, Z, levels=[-40, -30, -20, -10], colors="white", linewidths=0.5)
    ok = np.isfinite(f0)
    for k in (1, 2, 3, 4, 5):  # harmonics k·F0: the ridges of the mountains
        ax2.plot(pt[ok], k * f0[ok], ".", ms=1.2, color="#00e5ff" if k == 1 else "#7fdbff", alpha=0.8)
    ax2.set_ylim(0, freqs.max())
    ax2.set_xlabel("zaman t (s)")
    ax2.set_ylabel("frekans f (Hz)")
    ax2.set_title("seviye eğrileri S(t, f) = −10, −20, −30, −40 dB (beyaz) · mavi noktalar: "
                  "perde F0 ve harmonikleri 2F0 … 5F0", fontsize=10)
    fig2.colorbar(cs, ax=ax2, label="dB")
    fig2.suptitle("3 · Ses Dağları — spektrogram yüzeyi", fontsize=14)
    fig2.tight_layout(rect=(0, 0, 1, 0.96))
    png = out_dir / f"{NAMES['mountains']}.png"
    fig2.savefig(png, dpi=100)
    plt.close(fig2)

    # Numbers: where the energy sits.
    lin = 10 ** (S / 10)
    centroid = float((lin * freqs[:, None]).sum() / lin.sum())
    above_1k = float(lin[freqs > 1000].sum() / lin.sum())
    return {"files": [png, html], "stats": {
        "energy_centroid_hz": round(centroid), "energy_share_above_1khz": round(above_1k, 2),
        "f0_median_hz": round(float(np.nanmedian(f0)), 1) if ok.any() else None,
    }}


# ---------------------------------------------------------------- 4. fingerprint

def density_surface(x: np.ndarray, y: np.ndarray, n: int = 120, pad: float = 3.0):
    """Gaussian KDE of points (x, y) on an n x n grid.

    Returns (gx, gy, rho, levels) where rho integrates to ~1 and levels maps
    mass (0.5, 0.8, 0.95) to the density value whose upper level set
    {rho >= level} holds that share of the probability (highest-density regions).
    """
    from scipy.stats import gaussian_kde

    kde = gaussian_kde(np.vstack([x, y]))
    gx = np.linspace(x.min() - pad, x.max() + pad, n)
    gy = np.linspace(y.min() - pad, y.max() + pad, n)
    X, Y = np.meshgrid(gx, gy)
    rho = kde(np.vstack([X.ravel(), Y.ravel()])).reshape(X.shape)
    cell = (gx[1] - gx[0]) * (gy[1] - gy[0])
    flat = np.sort(rho.ravel())[::-1]
    mass = np.cumsum(flat) * cell
    levels = {m: float(flat[min(np.searchsorted(mass, m), flat.size - 1)]) for m in (0.5, 0.8, 0.95)}
    return gx, gy, rho, levels


def principal_axes(x: np.ndarray, y: np.ndarray) -> dict:
    """Mean, covariance, correlation and principal axes of a 2D point cloud."""
    P = np.vstack([x, y])
    mu = P.mean(axis=1)
    C = np.cov(P)
    vals, vecs = np.linalg.eigh(C)
    order = np.argsort(vals)[::-1]
    vals, vecs = vals[order], vecs[:, order]
    r = C[0, 1] / np.sqrt(C[0, 0] * C[1, 1])
    slope = C[0, 1] / C[0, 0]  # least-squares ΔP per dB of ΔL
    return {"mean": mu, "cov": C, "eigvals": vals, "eigvecs": vecs, "r": float(r),
            "slope_st_per_db": float(slope)}


def fingerprint(a: Analysis, out_dir: Path, frames: dict | None = None) -> dict:
    import plotly.graph_objects as go

    fr = frames or voiced_frames(a)
    x, yv = fr["dl"], fr["dp"]
    gx, gy, rho, levels = density_surface(x, yv)
    pa = principal_axes(x, yv)
    mu, vals, vecs = pa["mean"], pa["eigvals"], pa["eigvecs"]

    fig = go.Figure(go.Surface(
        x=gx, y=gy, z=rho, colorscale="Viridis", showscale=False,
        contours=dict(z=dict(show=True, color="white", width=2, project=dict(z=True),
                             start=levels[0.95], end=levels[0.5],
                             size=max((levels[0.5] - levels[0.95]) / 2, 1e-9))),
        hovertemplate="ΔL %{x:+.1f} dB<br>ΔP %{y:+.1f} st<br>ρ %{z:.4f}<extra></extra>"))
    fig.add_trace(go.Scatter3d(x=[0], y=[0], z=[float(rho.max()) * 1.05], mode="markers+text",
                               text=["normal sesin (0,0)"], marker=dict(size=5, color="red"),
                               name="orijin"))
    fig.update_layout(
        title=dict(text="4 · Ses Parmak İzi — yoğunluk yüzeyi z = ρ(ΔL, ΔP); "
                        "seviye eğrileri: zamanın %50 / %80 / %95'ini geçirdiğin bölgeler", x=0.01),
        paper_bgcolor="white", margin=dict(l=0, r=0, t=40, b=0),
        scene=dict(xaxis_title="ses ΔL (dB)", yaxis_title="perde ΔP (st)", zaxis_title="yoğunluk ρ",
                   camera=dict(eye=dict(x=-1.5, y=-1.6, z=1.1))))
    html = _write_html(fig, out_dir / f"{NAMES['fingerprint']}.html")

    plt = _mpl()
    fig2 = plt.figure(figsize=(16, 7.5))
    ax = fig2.add_subplot(1, 2, 1, projection="3d")
    X, Y = np.meshgrid(gx, gy)
    ax.plot_surface(X, Y, rho, cmap="viridis", linewidth=0, antialiased=True, alpha=0.95)
    ax.set_xlabel("ΔL (dB)")
    ax.set_ylabel("ΔP (st)")
    ax.set_zlabel("ρ")
    ax.view_init(elev=32, azim=-55)
    ax.set_title("yüzey z = ρ(ΔL, ΔP)", fontsize=11)

    ax2 = fig2.add_subplot(1, 2, 2)
    ax2.scatter(x, yv, s=2, color="#bbbbbb", alpha=0.35, label="10 ms kareler")
    cs = ax2.contour(gx, gy, rho, levels=sorted(levels.values()), colors=["#440154", "#21918c", "#fde725"])
    fmt = {v: f"%{int(m * 100)}" for m, v in levels.items()}
    ax2.clabel(cs, fmt=fmt, fontsize=9)
    ax2.axhline(0, color="black", lw=0.6)
    ax2.axvline(0, color="black", lw=0.6)
    ax2.plot(0, 0, "r*", ms=12, label="normal sesin (0, 0)")
    ax2.plot(*mu, "ko", ms=6, label=f"ağırlık merkezi ({mu[0]:+.1f} dB, {mu[1]:+.1f} st)")
    for k in range(2):  # principal axes, length = 2 standard deviations
        v = vecs[:, k] * 2 * np.sqrt(vals[k])
        ax2.annotate("", xy=mu + v, xytext=mu - v,
                     arrowprops=dict(arrowstyle="<->", color="#d62728" if k == 0 else "#ff7f0e", lw=1.8))
    ax2.axhspan(JOY_PITCH_ST, max(gy.max(), JOY_PITCH_ST + 1), color="#e2b100", alpha=0.1)
    ax2.fill_between([ANGER_DB, max(gx.max(), ANGER_DB + 1)], gy.min(), ANGER_MAX_PITCH_ST,
                     color="#eb5757", alpha=0.08)
    ax2.set_xlabel("ses ΔL (dB)")
    ax2.set_ylabel("perde ΔP (st)")
    ax2.set_title(f"seviye eğrileri · korelasyon r = {pa['r']:+.2f} · eğim {pa['slope_st_per_db']:+.2f} st/dB",
                  fontsize=11)
    ax2.legend(loc="lower right", fontsize=8)
    fig2.suptitle("4 · Ses Parmak İzi — sesinin (ses, perde) düzleminde nerede yaşadığı", fontsize=14)
    fig2.tight_layout(rect=(0, 0, 1, 0.95))
    png = out_dir / f"{NAMES['fingerprint']}.png"
    fig2.savefig(png, dpi=100)
    plt.close(fig2)

    cell = (gx[1] - gx[0]) * (gy[1] - gy[0])
    hdr_area = {f"area_{int(m * 100)}": round(float((rho >= v).sum() * cell), 1) for m, v in levels.items()}
    peak = np.unravel_index(np.argmax(rho), rho.shape)
    return {"files": [png, html], "stats": {
        "frames": int(x.size),
        "mean_dL": round(float(mu[0]), 1), "mean_dP": round(float(mu[1]), 1),
        "std_dL": round(float(np.sqrt(pa["cov"][0, 0])), 1),
        "std_dP": round(float(np.sqrt(pa["cov"][1, 1])), 1),
        "corr_r": round(pa["r"], 2), "slope_st_per_db": round(pa["slope_st_per_db"], 2),
        # An axis has no direction: fold the angle into (-90°, 90°].
        "major_axis_deg": round(float((np.degrees(np.arctan2(vecs[1, 0], vecs[0, 0])) + 90) % 180 - 90), 0),
        "axis_ratio": round(float(np.sqrt(vals[0] / vals[1])), 1),
        "mode": (round(float(gx[peak[1]]), 1), round(float(gy[peak[0]]), 1)),
        **hdr_area,
    }}


# ---------------------------------------------------------------- 5. flight (R⁴)

def flight(a: Analysis, y: np.ndarray, sr: int, out_dir: Path, frames: dict | None = None,
           n_anim: int = 80, trail_s: float = 1.5) -> dict:
    """Frames as points in R³ = (ΔL, ΔP, brightness), time as colour and animation."""
    import plotly.graph_objects as go

    fr = frames or voiced_frames(a, y, sr)
    t, x, yy, z, w = fr["t"], fr["dl"], fr["dp"], fr["bright"], fr["word"]
    rng = [(float(v.min()) - 1, float(v.max()) + 1) for v in (x, yy, z)]
    hover = "<b>%{text}</b><br>t %{customdata:.2f} s<br>ΔL %{x:+.1f} dB · ΔP %{y:+.1f} st" \
            "<br>parlaklık %{z:.2f} kHz<extra></extra>"

    # Break the line between words so each word is its own little curve.
    gap = np.r_[False, np.diff(t) > 0.05]
    lx, ly, lz = [], [], []
    for i in range(t.size):
        if gap[i]:
            lx.append(None), ly.append(None), lz.append(None)
        lx.append(x[i]), ly.append(yy[i]), lz.append(z[i])

    base = [
        go.Scatter3d(x=lx, y=ly, z=lz, mode="lines", line=dict(color="#d9d9d9", width=1.5),
                     name="kelime eğrileri", hoverinfo="skip"),
        go.Scatter3d(x=x, y=yy, z=z, mode="markers", name="10 ms kareler (renk = zaman)",
                     text=w, customdata=t, hovertemplate=hover,
                     marker=dict(size=2.5, color=t, colorscale="Turbo", opacity=0.55,
                                 colorbar=dict(title="zaman (s)", x=1.0))),
    ]
    stops = np.linspace(t.min(), t.max(), n_anim)

    def head(t1):
        m = (t >= t1 - trail_s) & (t <= t1)
        return [go.Scatter3d(x=x[m], y=yy[m], z=z[m], mode="lines+markers", name="şu an",
                             line=dict(color="black", width=5), marker=dict(size=3, color="black"),
                             text=w[m], customdata=t[m], hovertemplate=hover)]

    frames_ = [go.Frame(data=head(s), name=f"{s:.1f}", traces=[2]) for s in stops]
    fig = go.Figure(data=base + head(stops[0]), frames=frames_)
    fig.update_layout(
        title=dict(text="5 · Ses Uçuşu (R⁴) — (ΔL, ΔP, parlaklık) uzayında zamanla hareket; "
                        "▶ ile oynat", x=0.01),
        paper_bgcolor="white", margin=dict(l=0, r=0, t=40, b=0), showlegend=True,
        legend=dict(orientation="h", y=0.02, x=0.01),
        scene=dict(xaxis=dict(title="ses ΔL (dB)", range=rng[0]),
                   yaxis=dict(title="perde ΔP (st)", range=rng[1]),
                   zaxis=dict(title="parlaklık (kHz)", range=rng[2]),
                   camera=dict(eye=dict(x=-1.6, y=-1.6, z=1.0))),
        updatemenus=[dict(type="buttons", x=0.01, y=0.95, buttons=[
            dict(label="▶ oynat", method="animate",
                 args=[None, dict(frame=dict(duration=a.duration_s * 1000 / n_anim, redraw=True),
                                  fromcurrent=True, transition=dict(duration=0))]),
            dict(label="❚❚", method="animate",
                 args=[[None], dict(mode="immediate", frame=dict(duration=0, redraw=False))])])],
        sliders=[dict(x=0.1, len=0.85, y=0.0, currentvalue=dict(prefix="t = ", suffix=" s"),
                      steps=[dict(method="animate", label=f.name,
                                  args=[[f.name], dict(mode="immediate", frame=dict(duration=0, redraw=True))])
                             for f in frames_])],
    )
    html = _write_html(fig, out_dir / f"{NAMES['flight']}.html")

    plt = _mpl()
    fig2 = plt.figure(figsize=(17, 12))
    fig2.subplots_adjust(left=0.05, right=0.88, wspace=0.3, hspace=0.3, top=0.92)
    ax = fig2.add_subplot(2, 2, 1, projection="3d")
    sc = ax.scatter(x, yy, z, c=t, cmap="turbo", s=3)
    ax.set_xlabel("ΔL (dB)")
    ax.set_ylabel("ΔP (st)")
    ax.set_zlabel("parlaklık (kHz)")
    ax.view_init(elev=22, azim=-55)
    ax.set_title("R³ uzayı, renk = zaman (4. boyut)", fontsize=11)
    pairs = [(x, yy, "ΔL (dB)", "ΔP (st)"), (x, z, "ΔL (dB)", "parlaklık (kHz)"),
             (yy, z, "ΔP (st)", "parlaklık (kHz)")]
    for k, (u, v, lu, lv) in enumerate(pairs, 2):
        axp = fig2.add_subplot(2, 2, k)
        axp.scatter(u, v, c=t, cmap="turbo", s=3)
        r = np.corrcoef(u, v)[0, 1]
        axp.set_xlabel(lu)
        axp.set_ylabel(lv)
        axp.set_title(f"izdüşüm {lu.split()[0]} × {lv.split()[0]} · r = {r:+.2f}", fontsize=10)
    cax = fig2.add_axes([0.91, 0.25, 0.015, 0.5])
    fig2.colorbar(sc, cax=cax, label="zaman (s)")
    fig2.suptitle("5 · Ses Uçuşu (R⁴) — üç akustik eksen + zaman", fontsize=14)
    png = out_dir / f"{NAMES['flight']}.png"
    fig2.savefig(png, dpi=100)
    plt.close(fig2)

    # Speed through standardised R³ space (each axis in units of its own std).
    Zs = np.vstack([(v - v.mean()) / (v.std() + 1e-9) for v in (x, yy, z)])
    dt = np.diff(t)
    ok = (dt > 0) & (dt <= 0.05)
    speed = np.linalg.norm(np.diff(Zs, axis=1), axis=0)[ok] / dt[ok]
    C = np.corrcoef(np.vstack([x, yy, z]))
    return {"files": [png, html], "stats": {
        "frames": int(t.size),
        "brightness_median_khz": round(float(np.median(z)), 2),
        "corr_L_P": round(float(C[0, 1]), 2), "corr_L_bright": round(float(C[0, 2]), 2),
        "corr_P_bright": round(float(C[1, 2]), 2),
        "speed_median_std_per_s": round(float(np.median(speed)), 1) if speed.size else None,
        # speed[i] is the step from frame i to i+1, so it belongs to frame i+1's word.
        "fastest_word": str(w[1:][ok][int(np.argmax(speed))]) if speed.size else None,
    }}


# ---------------------------------------------------------------- all

def render_all(a: Analysis, out_dir: str | Path, y: np.ndarray | None = None,
               sr: int | None = None) -> dict:
    """Build every graph the data allows. Without audio: barcode and trajectory only."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    results = {"barcode": barcode(a, out_dir), "trajectory": trajectory(a, out_dir)}
    if y is not None:
        fr = voiced_frames(a, y, sr)
        results["mountains"] = mountains(a, y, sr, out_dir)
        results["fingerprint"] = fingerprint(a, out_dir, frames=fr)
        results["flight"] = flight(a, y, sr, out_dir, frames=fr)
    return results
