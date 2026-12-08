"""Exporta o kNN-VC (WavLM camadas 1-6, matcher e HiFi-GAN "prematched") para ONNX (1.81, voz clonada do Nexus).

Uso: python exportar_modelos.py <pasta_dos_pesos> <pasta_saida>
  pasta_dos_pesos: WavLM-Large.pt e prematch_g_02500000.pt (github.com/bshall/knn-vc, release v0.1, licença MIT)
Gera wavlm6.onnx (depois quantizado em int8 com onnxruntime.quantization.quantize_dynamic, só MatMul), hifigan.onnx e
matcher.onnx, conferindo cada um contra o PyTorch. O código do WavLM e do HiFi-GAN (wavlm/, hifigan/) é do kNN-VC.
"""
import json
import sys
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

weights = Path(sys.argv[1]).resolve()
out = Path(sys.argv[2]).resolve()
out.mkdir(parents=True, exist_ok=True)
src = Path(__file__).resolve().parent
sys.path.insert(0, str(src))

from wavlm.WavLM import WavLM, WavLMConfig  # noqa: E402
from hifigan.models import Generator  # noqa: E402
from hifigan.utils import AttrDict  # noqa: E402

torch.set_grad_enabled(False)

# ---------------- WavLM (só até a camada 6) ----------------
ck = torch.load(weights / "WavLM-Large.pt", map_location="cpu")
cfg = WavLMConfig(ck["cfg"])
wavlm = WavLM(cfg)
wavlm.load_state_dict(ck["model"])
wavlm.eval()
print("WavLM cfg normalize:", cfg.normalize, "layers:", cfg.encoder_layers)


class WavLM6(nn.Module):
    def __init__(self, m):
        super().__init__()
        self.m = m

    def forward(self, wav):  # (1, N) 16 kHz
        f = self.m.extract_features(wav, output_layer=6, ret_layer_results=False)[0]
        return f  # (1, T, 1024)


w6 = WavLM6(wavlm).eval()
# poda: as camadas acima da 6 nunca rodam; tira do grafo para o arquivo ficar menor
enc = wavlm.encoder
enc.layers = nn.ModuleList(list(enc.layers)[:6])

x = torch.randn(1, 16000 * 4) * 0.1
ref_t = w6(x)
print("wavlm6 torch ->", tuple(ref_t.shape))
torch.onnx.export(
    w6, (x,), str(out / "wavlm6.onnx"), input_names=["wav"], output_names=["feats"],
    dynamic_axes={"wav": {1: "n"}, "feats": {1: "t"}}, opset_version=17, dynamo=False,
)
print("wavlm6.onnx exportado")

# ---------------- HiFi-GAN ----------------
h = AttrDict(json.loads((src / "hifigan" / "config_v1_wavlm.json").read_text()))
gen = Generator(h)
sd = torch.load(weights / "prematch_g_02500000.pt", map_location="cpu")
gen.load_state_dict(sd["generator"])
gen.eval()
gen.remove_weight_norm()
c = torch.randn(1, 120, 1024)
ref_h = gen(c)
print("hifigan torch ->", tuple(ref_h.shape), "sr", h.sampling_rate)
torch.onnx.export(
    gen, (c,), str(out / "hifigan.onnx"), input_names=["feats"], output_names=["wav"],
    dynamic_axes={"feats": {1: "t"}, "wav": {2: "n"}}, opset_version=17, dynamo=False,
)
print("hifigan.onnx exportado")


# ---------------- matcher (kNN com distância cosseno, k=4) ----------------
class Matcher(nn.Module):
    def __init__(self, k=4):
        super().__init__()
        self.k = k

    def forward(self, query, pool):  # (Q,1024) (N,1024)
        q = query / query.norm(dim=-1, keepdim=True).clamp_min(1e-8)
        p = pool / pool.norm(dim=-1, keepdim=True).clamp_min(1e-8)
        sim = q @ p.T  # maior = mais perto
        idx = sim.topk(self.k, dim=-1).indices  # (Q,k)
        return pool[idx].mean(dim=1)  # (Q,1024)


m = Matcher().eval()
q = torch.randn(50, 1024)
p = torch.randn(2000, 1024)
torch.onnx.export(
    m, (q, p), str(out / "matcher.onnx"), input_names=["query", "pool"], output_names=["out"],
    dynamic_axes={"query": {0: "q"}, "pool": {0: "n"}, "out": {0: "q"}}, opset_version=17, dynamo=False,
)
print("matcher.onnx exportado")

# ---------------- conferência com onnxruntime ----------------
import onnxruntime as ort  # noqa: E402

so = ort.SessionOptions()
for name in ("wavlm6", "hifigan", "matcher"):
    pass

s = ort.InferenceSession(str(out / "wavlm6.onnx"), so, providers=["CPUExecutionProvider"])
for secs in (4, 7.3, 1.9):
    xx = torch.randn(1, int(16000 * secs)) * 0.1
    a = w6(xx).numpy()
    b = s.run(None, {"wav": xx.numpy()})[0]
    print("wavlm6", secs, "s", a.shape, b.shape, "max|dif|", float(np.abs(a - b).max()), "cos",
          float((a * b).sum() / (np.linalg.norm(a) * np.linalg.norm(b))))

s = ort.InferenceSession(str(out / "hifigan.onnx"), so, providers=["CPUExecutionProvider"])
for t in (120, 33, 250):
    cc = torch.randn(1, t, 1024)
    a = gen(cc).numpy()
    b = s.run(None, {"feats": cc.numpy()})[0]
    print("hifigan", t, a.shape, b.shape, "max|dif|", float(np.abs(a - b).max()))

s = ort.InferenceSession(str(out / "matcher.onnx"), so, providers=["CPUExecutionProvider"])
for qn, pn in ((50, 2000), (7, 31000)):
    qq, pp = torch.randn(qn, 1024), torch.randn(pn, 1024)
    a = m(qq, pp).numpy()
    b = s.run(None, {"query": qq.numpy(), "pool": pp.numpy()})[0]
    print("matcher", qn, pn, "max|dif|", float(np.abs(a - b).max()))
print("OK")
