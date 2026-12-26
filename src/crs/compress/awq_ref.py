"""AWQ exactly as the AutoAWQ library (0.2.9) does it with its default options, as simulated quantization.

Why this exists: ``awq.py`` is our own, simpler version. On 2026-12-26 a comparison with the library showed that it
differs in more than the simplifications it lists:
- **scales:** the library's default is "duo scaling", s = mean|x| ** a / mean_rel|w| ** (1 - a). ``awq.py`` uses
  mean|x| ** a only, which the library does with ``duo_scaling=False``;
- **calibration text:** the library's tokenizer call puts a begin-of-text token before every document
  (``bos: true`` in ``apply.pile_batches``);
- **scale search:** the library scores the output of the whole attention or MLP block, on all calibration tokens.
Settings that use this file say ``impl: autoawq``. ``awq.py`` is unchanged, so earlier results keep their meaning.

Checked against the library itself on real layers of R1-1.5B (W3, 16 blocks, 2026-12-26): the calibration text is
identical; q/k weights differ by about 7% of the library's own rounding error (our older version: about 100%); layers
with clipping differ by 25-34%, because the library searches clips in float16. Run in float32, its clip search picks
the same clip as ours for every group tested, and the rounding is bit-identical.

Layers are handled in order. Each one's inputs come from the full-precision layers before it, as in the library.
"""

from __future__ import annotations

from collections.abc import Iterator

import torch
from torch import nn

NO_CLIP = {"q_proj", "k_proj"}


def pseudo_quantize(w: torch.Tensor, bits: int, group: int) -> torch.Tensor:
    """The library's rounding. Unlike ``quant.fake_quant_rtn`` it keeps the zero point inside [0, 2**bits - 1]."""
    x = w.reshape(-1, group)
    hi, lo, top = x.amax(1, keepdim=True), x.amin(1, keepdim=True), 2**bits - 1
    s = (hi - lo).clamp(min=1e-5) / top
    z = (-torch.round(lo / s)).clamp_(0, top)
    return ((torch.clamp(torch.round(x / s) + z, 0, top) - z) * s).reshape(w.shape)


class _Stop(Exception):
    pass


def _first(out):  # noqa: ANN001, ANN202
    return out[0] if isinstance(out, tuple) else out


def _layer_inputs(model: nn.Module, layer0: nn.Module, batches: list[torch.Tensor]) -> tuple[list[torch.Tensor], dict]:
    """What the first decoder layer receives for every batch, and the keyword arguments it is called with."""
    xs, kws = [], {}

    def hook(_m, args, kwargs):  # noqa: ANN001, ANN202
        kwargs = dict(kwargs)
        xs.append(args[0] if args else kwargs.pop("hidden_states"))
        kws.update(kwargs)
        raise _Stop

    h = layer0.register_forward_pre_hook(hook, with_kwargs=True)
    try:
        for b in batches:
            try:
                model(input_ids=b.to(next(model.parameters()).device), use_cache=False)
            except _Stop:
                pass
    finally:
        h.remove()
    return xs, kws


def _scales(x_mean: torch.Tensor, w_mean: torch.Tensor, ratio: float) -> torch.Tensor:
    s = (x_mean.pow(ratio) / (w_mean.pow(1 - ratio) + 1e-4)).clamp(min=1e-4)
    s = s / (s.max() * s.min()).sqrt()
    s[~torch.isfinite(s)] = 1
    return s


def _best_scale(lins: list[nn.Linear], xs: list[torch.Tensor], block, bits: int, group: int,  # noqa: ANN001
                n_grid: int = 20) -> tuple[torch.Tensor, float]:
    """Scale for linears that share the inputs ``xs``, scored on the output of ``block`` (a function of one input)."""
    w = torch.cat([m.weight.data for m in lins]).float()
    g = w.abs().reshape(-1, group)
    w_mean = (g / (g.amax(1, keepdim=True) + 1e-6)).reshape(w.shape).mean(0)
    x_mean = sum(x.float().abs().reshape(-1, x.shape[-1]).sum(0) for x in xs) / sum(x[..., 0].numel() for x in xs)
    ref = [block(x) for x in xs]
    org = [m.weight.data for m in lins]
    best = (float("inf"), None, 0.0)
    try:
        for i in range(n_grid):
            s = _scales(x_mean, w_mean, i / n_grid)
            for m, o in zip(lins, org):
                m.weight.data = (pseudo_quantize(o.float() * s, bits, group) / s).to(o.dtype)
            err = sum(float((block(x) - r).float().pow(2).sum()) for x, r in zip(xs, ref))
            if err < best[0]:
                best = (err, s, i / n_grid)
    finally:
        for m, o in zip(lins, org):
            m.weight.data = o
    if best[1] is None:
        raise ValueError("no AWQ scale gave a finite error")
    return best[1], best[2]


def _best_clip(w: torch.Tensor, x: torch.Tensor, bits: int, group: int, n_grid: int = 20, max_shrink: float = 0.5,
               n_sample: int = 512) -> torch.Tensor:
    """Per (row, group) clip value, scored on about ``n_sample`` evenly spaced tokens of ``x`` (tokens, in)."""
    x = x[::max(1, x.shape[0] // n_sample)].float()
    x = x.reshape(x.shape[0], -1, group)
    cov = torch.einsum("tgi,tgj->gij", x, x) / x.shape[0]  # error of a weight change d is d' cov d
    out = []
    for wr in w.reshape(w.shape[0], -1, group).split(256):
        top = wr.abs().amax(-1, keepdim=True)
        best, err = top.clone(), torch.full_like(top, 1e9)
        for i in range(int(max_shrink * n_grid)):
            mx = top * (1 - i / n_grid)
            d = pseudo_quantize(torch.clamp(wr, -mx, mx), bits, group) - wr
            e = torch.einsum("rgi,gij,rgj->rg", d, cov, d)[..., None]
            best, err = torch.where(e < err, mx, best), torch.minimum(e, err)
        out.append(best)
    return torch.cat(out)


@torch.no_grad()
def iter_autoawq(model: nn.Module, batches: list[torch.Tensor], bits: int, group: int = 128,
                 stats: dict | None = None) -> Iterator[tuple[str, torch.Tensor]]:
    """Yield (name, new de-quantized weight) for every linear of every decoder layer (Llama / Qwen2 / Qwen3 naming)."""
    prefix, layers = next((n, m) for n, m in model.named_modules() if n.endswith("layers") and isinstance(m, nn.ModuleList))
    xs, kws = _layer_inputs(model, layers[0], batches)
    ratios, shrink = [], []
    for li, layer in enumerate(layers):
        att, mlp = layer.self_attn, layer.mlp
        lins = {n: m for n, m in layer.named_modules() if isinstance(m, nn.Linear)}
        feats: dict[str, list[torch.Tensor]] = {n: [] for n in lins}
        att_kw: dict = {}
        hooks = [m.register_forward_hook(lambda _m, i, _o, n=n: feats[n].append(i[0].detach())) for n, m in lins.items()]
        hooks.append(att.register_forward_pre_hook(lambda _m, _a, k: att_kw.update(k), with_kwargs=True))
        nxt = [_first(layer(x, **kws)) for x in xs]
        for h in hooks:
            h.remove()
        att_kw.pop("hidden_states", None)
        groups = [(["self_attn.q_proj", "self_attn.k_proj", "self_attn.v_proj"], lambda x: _first(att(hidden_states=x, **att_kw))),
                  (["mlp.gate_proj", "mlp.up_proj"], mlp), (["mlp.down_proj"], mlp.down_proj)]
        if att.v_proj.weight.shape == att.o_proj.weight.shape:
            groups.insert(1, (["self_attn.o_proj"], att.o_proj))
        scale = {}
        for names, block in groups:
            s, r = _best_scale([lins[n] for n in names], feats[names[0]], block, bits, group)
            ratios.append(r)
            scale.update(dict.fromkeys(names, s))
        new = []
        for n, m in lins.items():
            s = scale.get(n, torch.ones(m.weight.shape[1], device=m.weight.device))
            w = m.weight.data.float() * s
            if n.rsplit(".", 1)[-1] not in NO_CLIP:
                x = torch.cat([f.reshape(-1, f.shape[-1]) for f in feats[n]]).float() / s
                mx = _best_clip(w, x, bits, group)
                g = w.reshape(w.shape[0], -1, group)
                shrink.append(float((mx / g.abs().amax(-1, keepdim=True).clamp_min(1e-12)).mean()))
                w = torch.clamp(g, -mx, mx).reshape(w.shape)
            new.append((f"{prefix}.{li}.{n}", (pseudo_quantize(w, bits, group) / s).to(m.weight.dtype)))
        xs = nxt
        del feats
        yield from new
    if stats is not None:
        stats["awq_mean_alpha"] = sum(ratios) / max(len(ratios), 1)
        stats["awq_mean_clip"] = sum(shrink) / max(len(shrink), 1)
