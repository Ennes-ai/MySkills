# Third-Party Licenses

This repository's own code is released under the [MIT License](LICENSE).

The skills here depend on the third-party libraries and models listed below. **None of them is copied into this repository.** Users install them separately (via `pip` or on first run), and each one stays under its own license.

_Last checked: 2026-12-01_

## Libraries

| Project | License | Used for |
|---|---|---|
| [librosa](https://github.com/librosa/librosa) | ISC | Pitch (pYIN), audio features |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | MIT | Transcription, word timestamps |
| [WhisperX](https://github.com/m-bain/whisperX) | BSD-2-Clause | Word-level alignment (optional) |
| [pyloudnorm](https://github.com/csteinmetz1/pyloudnorm) | MIT | LUFS loudness measurement |
| [DeepFilterNet](https://github.com/Rikorose/DeepFilterNet) | MIT OR Apache-2.0 | Speech noise reduction |
| [Demucs](https://github.com/facebookresearch/demucs) | MIT | Voice / music separation |
| [FFmpeg](https://ffmpeg.org/legal.html) | LGPL-2.1+ / GPL (build-dependent) | Called as an external program, not linked |
| [NumPy](https://numpy.org) / [SciPy](https://scipy.org) | BSD-3-Clause | Numerics |
| [sounddevice](https://github.com/spatialaudio/python-sounddevice) | MIT | Microphone recording |
| [soundfile](https://github.com/bastibe/python-soundfile) | BSD-3-Clause | Audio file reading |
| [Matplotlib](https://matplotlib.org) | Matplotlib License (BSD-style) | Plots |
| [Plotly](https://github.com/plotly/plotly.py) (plotly.py, plotly.js) | MIT | Interactive 3D graphs; plotly.js is embedded in generated HTML files (on the user's machine, not in this repo) |
| [PyTorch](https://github.com/pytorch/pytorch) / torchaudio | BSD-3-Clause | Runtime for the emotion model (optional) |
| [FunASR](https://github.com/modelscope/FunASR) | MIT | Loads and runs emotion2vec+ (optional) |
| NVIDIA cuBLAS / cuDNN (`nvidia-*-cu12` wheels) | NVIDIA proprietary EULA | Optional GPU acceleration, installed by the user via the `gpu` extra |

## Models (downloaded at runtime, never committed)

| Model | License | Note |
|---|---|---|
| [emotion2vec+ large](https://huggingface.co/emotion2vec/emotion2vec_plus_large) (emotion2vec, Alibaba Group) | [FunASR Model Open Source License v1.1](https://github.com/modelscope/FunASR/blob/main/MODEL_LICENSE) | Optional emotion hints. Free to use, modify and share **with attribution** (source, authors, model name kept). Not an OSI license: it includes a non-disparagement clause and can be revised by the licensor. Downloaded at runtime via [FunASR](https://github.com/modelscope/FunASR) (MIT). |

## Reference projects

| Project | License | Note |
|---|---|---|
| [browser-use/video-use](https://github.com/browser-use/video-use) | MIT | Architecture reference. Any code we adapt keeps its original copyright notice. |
| [VectCutAPI](https://github.com/sun-guannan/VectCutAPI) | Apache-2.0 | CapCut draft export reference |

## Deliberately avoided

| Project | Reason |
|---|---|
| [Parselmouth](https://github.com/YannickJadoul/Parselmouth) | GPL-3.0 would conflict with this repo's MIT license; librosa is used instead. |
| [pyCapCut](https://github.com/GuanYixuan/pyCapCut) | No license stated, so no reuse rights. Will reconsider if a license is added. |
| [audeering w2v2 emotion model](https://github.com/audeering/w2v2-how-to) | CC BY-NC-SA 4.0 (non-commercial). |

- **Pillow** (HPND / MIT-CMU): overlay drawing in audiocore.edit.
