import torch

from crs.compress.apply import compress_model, target_linears
from crs.compress.kvcache import FakeQuantKVCache, fake_quant_lastdim, fake_quant_tokens
from crs.compress.lowrank import asvd_truncate, svd_truncate
from crs.compress.prune import magnitude_prune, wanda_prune
from crs.compress.quant import fake_quant_rtn


def test_rtn_group_levels():
    w = torch.randn(16, 256)
    for bits in (3, 4):
        q = fake_quant_rtn(w, bits, 128)
        for g in q.reshape(16, 2, 128).reshape(-1, 128):
            assert g.unique().numel() <= 2**bits
        assert (q - w).abs().max() < (w.max() - w.min())  # sane error
    pc = fake_quant_rtn(w, 3, -1)
    assert all(row.unique().numel() <= 8 for row in pc)


def test_rtn_sym():
    q = fake_quant_rtn(torch.randn(4, 64), 4, 64, sym=True)
    assert all(r.unique().numel() <= 16 for r in q)


def test_pruning_exact_fraction():
    w = torch.randn(32, 100)
    m = magnitude_prune(w, 0.3)
    assert (m == 0).sum().item() == 960
    wa = wanda_prune(w, torch.rand(100) + 0.1, 0.5)
    assert all((row == 0).sum().item() == 50 for row in wa)


def test_svd_rank():
    w = torch.randn(40, 30)
    t = svd_truncate(w, 0.5)
    assert torch.linalg.matrix_rank(t).item() == 15
    assert torch.equal(svd_truncate(w, 1.0), w)


def test_kv_fake_quant_levels():
    x = torch.randn(1, 2, 5, 128)
    q = fake_quant_lastdim(x, 4, 64)
    assert all(g.unique().numel() <= 16 for g in q.reshape(-1, 64))
    assert torch.equal(fake_quant_lastdim(x, 16, 64), x)


def test_compress_model_targets_decoder_linears(tiny):
    names = target_linears(tiny)
    assert names and all(".layers." in n for n in names) and "lm_head" not in names
    head = tiny.lm_head.weight.clone()
    calib = [torch.randint(0, 1000, (1, 32)) for _ in range(2)]
    stats = compress_model(tiny, {"method": "wanda", "sparsity": 0.5}, calib)
    assert abs(stats["zero_fraction"] - 0.5) < 0.01
    assert torch.equal(tiny.lm_head.weight, head)


def test_kv_cache_generate(tiny, tok):
    ids = torch.tensor([tok.encode("Hello there")])
    out = tiny.generate(ids, max_new_tokens=5, do_sample=False, past_key_values=FakeQuantKVCache(2, 16, key_group=4, residual=2),
                        pad_token_id=tok.eos_token_id)
    assert out.shape[1] == ids.shape[1] + 5


def test_kv_per_channel_handles_outlier_channels():
    """Keys with one huge channel (as in Qwen): per-channel int4 keeps the other channels,
    per-token int4 flattens them. This is why int4 output was gibberish."""
    torch.manual_seed(0)
    k = torch.randn(1, 2, 64, 128)
    k[..., 7] *= 100
    rest = [c for c in range(128) if c != 7]
    err_tok = (fake_quant_lastdim(k, 4, 64) - k)[..., rest].abs().mean()
    err_ch = (fake_quant_tokens(k, 4) - k)[..., rest].abs().mean()
    assert err_ch < err_tok / 5


def test_kv_cache_residual_window():
    """Only whole blocks older than the newest `residual` tokens are quantized."""
    c = FakeQuantKVCache(bits=2, group_size=16, key_group=8, residual=10)
    k, v = torch.randn(1, 2, 30, 32), torch.randn(1, 2, 30, 32)
    ko, vo = c.update(k.clone(), v.clone(), 0)
    assert c.n_quant[0] == 16  # 30 - 10 = 20 old tokens -> 2 whole blocks of 8
    assert torch.equal(ko[:, :, 16:], k[:, :, 16:]) and torch.equal(vo[:, :, 16:], v[:, :, 16:])
    assert not torch.equal(ko[:, :, :16], k[:, :, :16])
    assert all(ko[0, 0, :8, ch].unique().numel() <= 4 for ch in range(32))  # 2 bits per channel block
    ko, _ = c.update(torch.randn(1, 2, 6, 32), torch.randn(1, 2, 6, 32), 0)  # 36 tokens -> 3 blocks
    assert c.n_quant[0] == 24 and ko.shape[-2] == 36


def test_asvd_rank_and_activation_weighting():
    torch.manual_seed(0)
    w = torch.randn(48, 64)
    act = torch.ones(64)
    act[:4] = 50.0  # a few input channels carry most of the activation
    a = asvd_truncate(w, act, 0.5)
    p = svd_truncate(w, 0.5)
    assert torch.linalg.matrix_rank(a) == 24  # half of min(48, 64)
    # ASVD protects the heavily used channels: smaller error where it matters
    x = torch.randn(256, 64) * act
    assert ((x @ (a - w).T).norm()) < ((x @ (p - w).T).norm())


def test_awq_groups_no_worse_than_rtn(tiny):
    """AWQ groups q/k/v and gate/up, and each group's output error on the calibration inputs is
    no worse than plain RTN's (alpha 0 and no clipping are among the options searched)."""
    from crs.compress.awq import awq_quantize, collect_inputs, layer_groups

    torch.manual_seed(0)
    linears = target_linears(tiny)
    groups = layer_groups(linears)
    shorts = sorted(tuple(n.rsplit(".", 1)[-1] for n in g) for g in groups if ".layers.0." in g[0])
    assert shorts == [("down_proj",), ("gate_proj", "up_proj"), ("o_proj",), ("q_proj", "k_proj", "v_proj")]
    calib = [torch.randint(0, 1000, (1, 64)) for _ in range(4)]
    new, stats = awq_quantize(tiny, linears, calib, bits=3, group_size=32, n_tokens=256)
    assert set(new) == set(linears) and 0 <= stats["awq_mean_alpha"] < 1 and 0.5 <= stats["awq_mean_clip"] <= 1
    feats = collect_inputs(tiny, linears, groups, calib, 256)
    for g in groups:  # the scale is shared by a group, so the guarantee is on the group's total error
        x = feats[g[0]][1].float()
        e_awq = e_rtn = 0.0
        for name in g:
            w = linears[name].weight.data.float()
            e_awq += float((x @ (new[name] - w).T).pow(2).sum())
            e_rtn += float((x @ (fake_quant_rtn(w, 3, 32) - w).T).pow(2).sum())
        assert e_awq <= e_rtn * 1.001, g


def test_awq_keeps_calibration_rows_in_sample_order():
    from crs.compress.awq import collect_inputs

    class CalibrationModel(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.first = torch.nn.Linear(2, 2)
            self.second = torch.nn.Linear(2, 2)

        def forward(self, input_ids, use_cache):
            x = torch.stack((input_ids, -input_ids), dim=-1).float()
            self.first(x)
            self.second(x * 2)

    model = CalibrationModel()
    linears = {"first": model.first, "second": model.second}
    batches = [torch.tensor([[1, 2, 3, 4]]), torch.tensor([[5, 6, 7]])]
    actual = collect_inputs(model, linears, [["first"], ["second"]], batches, n_tokens=4, seed=0)
    gen = torch.Generator().manual_seed(0)
    picked = torch.cat([b.flatten()[torch.randperm(b.numel(), generator=gen)[:2]] for b in batches])
    expected = torch.stack((picked, -picked), dim=-1).half()
    for name, scale in (("first", 1), ("second", 2)):
        mean, samples = actual[name]
        assert torch.equal(samples, expected * scale)
        assert torch.equal(mean, torch.full((2,), 4.0 * scale))


def test_awq_protects_large_channels():
    """With a few huge input channels, the scale search picks alpha > 0 and beats RTN, while
    still rounding to 2**bits levels per group."""
    from crs.compress.awq import _scales, search_scale

    torch.manual_seed(0)
    w = torch.randn(64, 128)
    x = torch.randn(512, 128)
    x[:, :4] *= 30
    absmean = x.abs().mean(0)
    s, a = search_scale(x, absmean, w, 3, 64)
    assert a > 0 and torch.allclose(s, _scales(absmean, a))
    wq = fake_quant_rtn(w * s, 3, 64) / s
    err = lambda q: (x @ (q - w).T).pow(2).mean()  # noqa: E731
    assert err(wq) < 0.9 * err(fake_quant_rtn(w, 3, 64))
    # in the scaled space each group of 64 still holds at most 2**3 values
    assert all(g.unique().numel() <= 8 for g in fake_quant_rtn(w * s, 3, 64).reshape(-1, 64))


def test_compress_model_awq(tiny):
    calib = [torch.randint(0, 1000, (1, 48)) for _ in range(2)]
    head = tiny.lm_head.weight.clone()
    stats = compress_model(tiny, {"method": "awq", "bits": 4, "group_size": 32, "n_tokens": 64}, calib)
    assert stats["n_linear"] == 14 and "awq_mean_alpha" in stats and stats["mean_rel_frob_error"] > 0
    assert torch.equal(tiny.lm_head.weight, head)


def test_pile_batches_follow_autoawq(tmp_path):
    """Pile calibration: first n documents that fit in seq_len tokens, joined, cut into blocks."""
    import json

    from transformers import AutoTokenizer

    from crs.compress.apply import PILE_POOL, pile_batches

    tok = AutoTokenizer.from_pretrained("deepseek-ai/DeepSeek-R1-Distill-Qwen-1.5B")
    pool = tmp_path / "pool.jsonl"
    docs = ["short text " * 5, "x " * 900, "another short one " * 10, "more words here " * 20]
    pool.write_text("".join(json.dumps({"text": d}) + "\n" for d in docs))
    blocks = pile_batches(tok, n_samples=3, seq_len=64, pool=pool)
    kept = [d for d in docs if len(tok(d, add_special_tokens=False).input_ids) <= 64][:3]
    total = sum(len(tok(d, add_special_tokens=False).input_ids) for d in kept)
    assert len(blocks) == total // 64 and all(b.shape == (1, 64) for b in blocks)
    # the committed pool gives a real AutoAWQ-sized calibration set
    real = pile_batches(tok, n_samples=128, seq_len=512)
    assert PILE_POOL.exists() and 20 <= len(real) <= 128


def test_awq_settings_name_their_calibration():
    from crs import config

    st = config.settings()
    assert st["awq-w3-g128"].weight["calib"] == "pile"
    assert st["awq-w4-g128"].weight["calib"] == "pile"
    assert st["awq-w3-g128-ind"].weight["calib"] == "baseline_chains"


def test_calibration_draws_do_not_overlap(tmp_path):
    """T19: other draws use other text, the same number of blocks, and draw 0 is the old calibration."""
    import json

    import pytest

    from crs.compress.apply import calibration_batches, pile_batches

    class Tok:  # one token per character
        def __call__(self, text, add_special_tokens=False, return_tensors=None):  # noqa: ANN001, ANN204
            ids = [ord(c) for c in text]
            return type("E", (), {"input_ids": torch.tensor([ids]) if return_tensors else ids})()

    pool = tmp_path / "pool.jsonl"
    pool.write_text("".join(json.dumps({"text": chr(200 + i) * 10}) + "\n" for i in range(40)))
    old = pile_batches(Tok(), 10, 20, pool=pool)
    d0, d1 = (pile_batches(Tok(), 10, 20, pool=pool, draw=k, blocks=5) for k in (0, 1))
    assert len(old) == len(d0) == len(d1) == 5 and all(torch.equal(a, b) for a, b in zip(old, d0))
    assert not {int(x) for b in d0 for x in b[0]} & {int(x) for b in d1 for x in b[0]}
    with pytest.raises(ValueError):
        pile_batches(Tok(), 10, 20, pool=pool, draw=4)

    run = tmp_path / "m" / "base" / "none"
    run.mkdir(parents=True)
    text = "".join(chr(300 + i) for i in range(400))
    (run / "records.jsonl").write_text(json.dumps({"rid": "a", "think_text": text, "answer_text": ""}) + "\n")
    draws = [calibration_batches(Tok(), "m", tmp_path, 128, 10, "baseline_chains", k, 8) for k in range(3)]
    sets = [{int(x) for b in bs for x in b[0]} for bs in draws]
    assert all(len(bs) == 8 for bs in draws) and not (sets[0] & sets[1] or sets[1] & sets[2] or sets[0] & sets[2])
    with pytest.raises(ValueError):
        calibration_batches(Tok(), "m", tmp_path, 128, 10, "baseline_chains", 1, 20)
    with pytest.raises(FileNotFoundError):
        calibration_batches(Tok(), "absent", tmp_path, 128, 10, "baseline_chains", 1, 8)


def test_calib_draws_verdicts():
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from calib_draws import text_gap, verdict_draws, verdict_text

    assert [verdict_draws(x) for x in ([.6, .7, .8], [.6, .4, .8], [.1, .2, .3])] == ["HOLDS", "MIXED", "FAILS"]
    ids = [str(i) for i in range(100)]
    runs = {"p": {i: (int(int(i) < 20), int(int(i) < 50)) for i in ids}, "o": {i: (int(int(i) < 45), int(int(i) < 53)) for i in ids}}
    free, forced = text_gap(runs, ids, ["p"], ["o"], iters=300)
    assert round(free[0], 2) == 0.25 and round(forced[0], 2) == 0.03 and verdict_text(free, forced) == "HOLDS"
    assert verdict_text(free, (0.2, 0.1, 0.3)) == "DOES NOT HOLD"


def test_t21_draws_share_no_text(tok):
    """T21: the three draws at 128 blocks come from different documents of the committed pool, and the settings
    calibrated on the pool before it grew still read the same text (hashes logged by the T19 session)."""
    import hashlib

    from crs import config
    from crs.compress.apply import pile_batches

    st = config.settings()
    blocks = {}
    for name in ("awq-w3-pile-128", "awq-w3-pile-128-d1", "awq-w3-pile-128-d2", "awq-w3-pile-d1", "awq-w3-pile-d2"):
        w = st[name].weight
        blocks[name] = pile_batches(tok, 128, 512, draw=w.get("calib_draw", 0), blocks=w["calib_blocks"])
        assert len(blocks[name]) == w["calib_blocks"]

    def grams(name):  # noqa: ANN001, ANN202
        ids = torch.cat([b[0] for b in blocks[name]]).tolist()
        return {tuple(ids[i:i + 50]) for i in range(len(ids) - 50)}

    big = [grams(n) for n in ("awq-w3-pile-128", "awq-w3-pile-128-d1", "awq-w3-pile-128-d2")]
    # a licence header appears in two different documents (0.1% of a draw); real overlap would be far more
    assert all(len(a & b) < 0.01 * len(a) for a, b in ((big[0], big[1]), (big[0], big[2]), (big[1], big[2])))
    sha = {n: hashlib.sha256(b"".join(b.numpy().tobytes() for b in bs)).hexdigest()[:12] for n, bs in blocks.items()}
    assert (sha["awq-w3-pile-128"], sha["awq-w3-pile-d1"], sha["awq-w3-pile-d2"]) == ("57c84ffa6614", "51555ec5b8ba", "f5967e25b19d")


def test_against_lotfi():
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from calib_draws import against_lotfi

    # 47% right and 52% of the errors had-it, as theirs
    same = {s: {str(i): (int(i < 94), int(94 <= i < 149)) for i in range(200)} for s in "ab"}
    out = against_lotfi(same, iters=300)
    assert abs(out["right"][0]) < 0.01 and out["right"][1] < 0 < out["right"][2] and out["had-it"][1] < 0 < out["had-it"][2]
    worse = {"a": {str(i): (int(i < 33), int(33 <= i < 141)) for i in range(200)}}  # our 61-block model at 32k
    out = against_lotfi(worse, iters=300)
    assert out["right"][2] < 0 < out["had-it"][1]


def test_stop_calibration_windows(tmp_path):
    """T22: `chain_ends` windows hold the end-of-thinking marker, `chain_middles` ones come from the same chains
    without touching them, and other draws use other chains."""
    import json

    import pytest

    from crs.compress.apply import STOP_AFTER, stop_batches

    end_id, n = 7, 200
    chains = []
    for c in range(6):
        think = [1000 * (c + 1) + i for i in range(500 + 10 * c)]
        answer = [500_000 + 1000 * c + i for i in range(40 if c == 0 else 300)]  # chain 0: a short answer
        chains.append({"problem_id": f"p{c}", "end": len(think), "ids": [*think, end_id, *answer]})
    pool = tmp_path / "pool.jsonl"
    pool.write_text("".join(json.dumps(c) + "\n" for c in chains))
    ends, mids, ends1 = (stop_batches("m", n, w, d, 3, pool) for w, d in
                         (("chain_ends", 0), ("chain_middles", 0), ("chain_ends", 1)))
    assert all(b.shape == (1, n) for b in [*ends, *mids, *ends1])
    for c, (e, m) in enumerate(zip(ends, mids)):
        e, m = e[0].tolist(), m[0].tolist()
        assert e.count(end_id) == 1 and end_id not in m and not set(e) & set(m)
        assert n - 1 - e.index(end_id) == (40 if c == 0 else STOP_AFTER)
        assert set(m) <= set(chains[c]["ids"][:chains[c]["end"]])
    assert [b.tolist() for b in mids] == [b.tolist() for b in stop_batches("m", n, "chain_middles", 0, 3, pool)]
    assert not {x for b in ends for x in b[0].tolist()} & {x for b in ends1 for x in b[0].tolist()} - {end_id}
    with pytest.raises(ValueError, match="too small"):
        stop_batches("m", n, "chain_ends", 2, 3, pool)
    with pytest.raises(ValueError, match="too short"):
        stop_batches("m", 400, "chain_ends", 0, 3, pool)
    with pytest.raises(FileNotFoundError):
        stop_batches("m", n, "chain_ends", 0, 3, tmp_path / "absent.jsonl")


def test_stop_calib_settings_and_verdicts():
    import sys
    from pathlib import Path

    from crs import config

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from stop_calib import MID, STOP, verdict

    st = config.settings()
    for m, s in zip(MID, STOP):  # the pair differs in the place in the chain and nothing else
        a, b = dict(st[m].weight), dict(st[s].weight)
        assert (a.pop("calib"), b.pop("calib")) == ("chain_middles", "chain_ends") and a == b
    assert verdict((.10, .02, .18), (.01, -.03, .05)) == ("HELPS", True)
    assert verdict((.10, .02, .18), (.08, .02, .12)) == ("HELPS", False)
    assert verdict((.04, -.02, .10), (.0, -.03, .03)) == ("NO CLEAR DIFFERENCE", False)
    assert verdict((-.10, -.2, -.01), (.0, -.03, .03)) == ("HURTS", False)


def test_autoawq_impl_and_bos(tiny, tmp_path):
    """The library-exact AWQ covers every linear, rounds to 2**bits levels and leaves the model as it was until the
    caller writes back; `bos` puts one begin-of-text token before every calibration document."""
    import json

    from crs.compress.apply import pile_batches
    from crs.compress.awq_ref import iter_autoawq

    calib = [torch.randint(0, 1000, (1, 48)) for _ in range(2)]
    before = {n: m.weight.clone() for n, m in target_linears(tiny).items()}
    new = dict(iter_autoawq(tiny, calib, 3, 32))
    assert set(new) == set(before)
    assert all(torch.equal(m.weight, before[n]) and not torch.equal(new[n], before[n]) for n, m in target_linears(tiny).items())
    stats = compress_model(tiny, {"method": "awq", "impl": "autoawq", "bits": 3, "group_size": 32}, calib)
    assert stats["n_linear"] == 14 and 0 <= stats["awq_mean_alpha"] < 1 and 0.5 <= stats["awq_mean_clip"] <= 1

    class Tok:
        bos_token_id = 7

        def __call__(self, text, add_special_tokens=False):
            return type("E", (), {"input_ids": [ord(c) for c in text]})()

    pool = tmp_path / "pool.jsonl"
    pool.write_text("".join(json.dumps({"text": "a" * 9}) + "\n" for _ in range(4)))
    plain, with_bos = (pile_batches(Tok(), 4, 10, pool, bos=b) for b in (False, True))
    assert len(plain) == 3 and len(with_bos) == 4 and all(b[0, 0] == 7 and (b == 7).sum() == 1 for b in with_bos)
