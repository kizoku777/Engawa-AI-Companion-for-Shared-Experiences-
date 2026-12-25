#!/usr/bin/env python3
"""Student architectures for SenseNova-Decision distillation research (RAM-banded 3-head models)."""
from __future__ import annotations
import torch
from torch import nn
import torch.nn.functional as F

SCENES = ["gameplay_combat", "gameplay_menu", "video_dialogue", "sns_feed", "web_article", "blackout_drm", "unknown"]
FEATURE_KEYS = [
    "first_frame", "raw_diff", "mc_residual", "hsv_dist", "dhash_hamming", "ocr_chars_norm",
    "ocr_conf", "luma_mean_norm", "luma_std_norm", "blackout_flag", "high_freq_energy",
    "shift_x_norm", "shift_y_norm",
]


class Heads(nn.Module):
    def __init__(self, in_dim: int, hidden: int = 128):
        super().__init__()
        self.trunk = nn.Sequential(nn.LayerNorm(in_dim), nn.Linear(in_dim, hidden), nn.GELU(), nn.Dropout(0.1))
        self.speak = nn.Linear(hidden, 1)
        self.scene = nn.Linear(hidden, len(SCENES))
        self.bbox = nn.Linear(hidden, 4)
        # initialize bbox bias to full-frame-ish center; fused logits will learn quickly
        nn.init.constant_(self.bbox.bias, 0.0)

    def forward(self, x):
        h = self.trunk(x)
        return self.speak(h).squeeze(-1), self.scene(h), self.bbox(h)


class SmallStudent(nn.Module):
    """S-Img / S-Hybrid: timm MobileNetV4 (or compatible) + task heads, optional numerical feature branch."""
    def __init__(self, backbone_name: str, numeric_dim: int = 0, hidden: int = 128, pretrained: bool = True):
        super().__init__()
        import timm
        # Resolve requested MobileNetV4 variant with deterministic fallbacks available in this timm build.
        # NOTE: timm.list_models(..., pretrained=False) filters to differently-tagged entries in some builds;
        # always query the pretrained catalog for name resolution, independent of whether weights are loaded.
        avail = set(timm.list_models("*mobilenetv4*", pretrained=True)) if str(backbone_name).startswith("mobilenetv4") else set()
        chosen = backbone_name
        if str(backbone_name).startswith("mobilenetv4") and chosen not in avail:
            for cand in ["mobilenetv4_conv_medium.e500_r224_in1k", "mobilenetv4_conv_small.e2400_r224_in1k", "mobilenetv4_conv_small.e1200_r224_in1k"]:
                if cand in avail:
                    chosen = cand; break
            else:
                if avail: chosen = sorted(avail)[0]
        self.backbone_name = chosen
        self.numeric_dim = numeric_dim
        self.backbone = timm.create_model(chosen, pretrained=pretrained, num_classes=0, global_pool="avg")
        # Some timm MobileNetV4 variants report num_features different from the actual pooled output width.
        self.backbone.eval()
        with torch.no_grad():
            self.feat_dim = int(self.backbone(torch.zeros(1, 3, 160, 256)).shape[-1])
        self.num_mlp = None
        if numeric_dim > 0:
            self.num_mlp = nn.Sequential(nn.LayerNorm(numeric_dim), nn.Linear(numeric_dim, 64), nn.GELU(),
                                         nn.Linear(64, 32), nn.GELU())
            in_dim = self.feat_dim + 32
        else:
            in_dim = self.feat_dim
        self.heads = Heads(in_dim, hidden)

    def forward(self, image, numeric=None):
        x = self.backbone(image)
        if self.numeric_dim > 0:
            if numeric is None:
                raise ValueError("numeric features required for S-Hybrid")
            x = torch.cat([x, self.num_mlp(numeric)], dim=-1)
        return self.heads(x)


class SiglipStudent(nn.Module):
    """M-1GB: frozen/lightweight SigLIP base patch16-224 vision tower + distilled heads."""
    def __init__(self, model_id: str = "google/siglip-base-patch16-224", hidden: int = 512, pretrained: bool = True):
        super().__init__()
        from transformers import SiglipVisionModel
        self.model_id = model_id
        self.backbone = SiglipVisionModel.from_pretrained(model_id) if pretrained else None
        if self.backbone is None:
            raise ValueError("pretrained SigLIP weights are required for M-1GB")
        self.feat_dim = int(self.backbone.config.hidden_size)
        self.heads = Heads(self.feat_dim, hidden)
        self.register_buffer("feature_mean", torch.zeros(self.feat_dim))
        self.register_buffer("feature_std", torch.ones(self.feat_dim))
        for p in self.backbone.parameters():
            p.requires_grad = False

    def forward(self, image):
        out = self.backbone(pixel_values=image, return_dict=True)
        pooled = out.pooler_output if getattr(out, "pooler_output", None) is not None else out.last_hidden_state.mean(dim=1)
        pooled = (pooled - self.feature_mean) / self.feature_std
        return self.heads(pooled)

    def train(self, mode=True):
        super().train(mode)
        # keep frozen backbone in eval (LayerNorm/dropout stable)
        if getattr(self, "backbone", None) is not None:
            self.backbone.eval()
        return self


class ConvNextStudent(nn.Module):
    """M-1GB: frozen ConvNeXt-Base (timm, ImageNet-22k pretrained) + distilled 3-task heads."""
    def __init__(self, backbone_name: str = "convnext_base.fb_in22k_ft_in1k", hidden: int = 512, pretrained: bool = True):
        super().__init__()
        import timm
        self.backbone_name = backbone_name
        self.backbone = timm.create_model(backbone_name, pretrained=pretrained, num_classes=0, global_pool="avg")
        self.backbone.eval()
        with torch.no_grad():
            self.feat_dim = int(self.backbone(torch.zeros(1, 3, 224, 224)).shape[-1])
        self.heads = Heads(self.feat_dim, hidden)
        self.register_buffer("feature_mean", torch.zeros(self.feat_dim))
        self.register_buffer("feature_std", torch.ones(self.feat_dim))
        for p in self.backbone.parameters():
            p.requires_grad = False

    def forward(self, image):
        pooled = self.backbone(image)
        pooled = (pooled - self.feature_mean) / self.feature_std
        return self.heads(pooled)

    def train(self, mode=True):
        super().train(mode)
        if getattr(self, "backbone", None) is not None:
            self.backbone.eval()
        return self


class HeadsOnlyStudent(nn.Module):
    """Saved-feature version of M-1GB head (used for fast head training without reloading SigLIP)."""
    def __init__(self, in_dim: int, hidden: int = 512):
        super().__init__()
        self.heads = Heads(in_dim, hidden)
    def forward(self, features):
        return self.heads(features)


class ExportWrapper(nn.Module):
    """Probability outputs for ONNX/LiteRT."""
    def __init__(self, core, numeric: bool = False):
        super().__init__(); self.core = core; self.numeric = numeric
    def forward(self, image, nums=None):
        if self.numeric:
            sp, sc, bb = self.core(image, nums)
        else:
            sp, sc, bb = self.core(image)
        return torch.sigmoid(sp), torch.softmax(sc, dim=-1), torch.sigmoid(bb)


def export_probabilities(core, image, numeric=None):
    sp, sc, bb = core(image, numeric) if numeric is not None else core(image)
    return torch.sigmoid(sp), torch.softmax(sc, dim=-1), torch.sigmoid(bb)
